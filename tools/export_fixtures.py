"""Maintainer tool. Rebuild both portable projections using the two pinned research ZIPs.

Usage: python tools/export_fixtures.py PATH_TO_R008_ZIP PATH_TO_R014_ZIP OUTPUT_DIR
Only the pinned R014 Python modules are loaded, inside a temporary directory.
The portable learner and replay never import this exporter or the archived code.
"""
import argparse
from collections import defaultdict
from functools import partial
import gzip
import hashlib
import json
from pathlib import Path, PurePosixPath
import sys
from tempfile import TemporaryDirectory
import zipfile

PINS = ("1a80ed05d2fc81a46f50ea2b9557d875c2378f22166a4dcccef9dcc892d2bd6e",
        "66f5990405832f1bb941c45ca926bbbb0cd9b46fa445c4ef6a0e2b9fddc5e532")
PHASES = ("COMPOSITION", "TRANSFER", "LOCAL_COLLAPSE", "RECOVERY")
ENCODE = {"ALLOW": 1, "DENY": 0, "ABSTAIN": None}


def check(ok, message):
    if not ok:
        raise ValueError(message)


def get(archive, case, path):
    return json.loads(archive.read(f"WYNIK/{case}/{path}.json"))


def rows_for_r008(archive, case, read):
    world = get(archive, case, "WORLD_EVALUATOR_ONLY")
    pkt = get(archive, case, "NATIVE/DISCOVERY/INPUT_PUBLIC")
    negative = get(archive, case, "NEGATIVE_SIGNAL_REMOVED/INPUT_PUBLIC")
    check(pkt["outcomes"] == negative["outcomes"], "negative control terminals differ")
    check(get(archive, case, "NEGATIVE_SIGNAL_REMOVED/RESULT")["result"]["measurement"] is None,
          "archive qualified the negative control")
    channels = sorted(pkt["actions"])
    columns = sorted({(r["task"], r["context"]) for r in pkt["outcomes"]})
    profiles = defaultdict(dict)
    for r in pkt["outcomes"]:
        pair = (r["task"], r["context"])
        check(pair not in profiles[r["sample"]], "duplicate terminal")
        profiles[r["sample"]][pair] = r["outcome"]
    train = []
    for p in sorted(world["discover"]["panels"], key=lambda row: row["id"]):
        pid = p["id"]
        train.append({"id": pid, "values": [read(world, p, a) for a in channels],
                      "erased": [read(world, dict(p, hidden_control=True), a) for a in channels],
                      "profile": [profiles[pid][k] for k in columns]})
    predictions = get(archive, case, "NATIVE/PREDICTIONS")
    check(len(predictions) == len(world["tests"]), "R008 test length")
    test = []
    for r, pred in zip(world["tests"], predictions):
        p = r["panel"]
        check((p["id"], r["task"], r["context"]["id"]) ==
              (pred["sample"], pred["task"], pred["context"]), "R008 row alignment")
        test.append({"id": p["id"], "values": [read(world, p, a) for a in channels],
                     "native_axis": ENCODE[pred["latent_code"]]})
    return {"channels": channels, "profile_columns": columns, "rows": train}, test


class OriginalCalibration:
    def __init__(self, phase, read):
        self.phase = phase
        self.panels = {p["id"]: p for p in phase["panels"]}
        self.reader = read

    def read(self, sample, channel):
        return self.reader(self.panels[sample], channel)

    def outcome(self, sample, task, context):
        check(context == "terminal", "unexpected outcome request")
        return self.phase["outcome_table"][sample][task]


def sensor_terms(terms):
    check(all(t["field"].startswith("sensor.") for t in terms), "unexpected model input")
    return [[t["field"][7:], t["coefficient"]] for t in terms]


def threshold_models(family):
    models = []
    for m in family:
        check(m["g1"] == {"terms": [{"coefficient": 1, "field": "permit"}], "value": 1}
              and m["kind"] == "RELATIONAL_LINEAR", "unsupported archived model")
        models.append({"terms": sensor_terms(m["terms"]), "op": m["op"], "cut": m["threshold"]})
    return models


def classifier(record):
    return {"classes": record["classes"], "pairs": [
        {"positive": p["a"], "negative": p["b"], "models": threshold_models(p["models"])}
        for p in record["pairs"]]}


def scope_router(parent):
    state = parent["registry"]
    routes, membership = {}, {}
    for key, cl in state["classes"].items():
        guard = cl["guard"]
        if guard["kind"] == "R010_ROUTE":
            routes[key] = guard["route"]
        else:
            check(guard["kind"] == "P1_MEMBERSHIP", "unexpected scope guard")
            membership[key] = threshold_models(guard["models"])
    patches = {k: classifier(p["measurement"]) if p["status"] == "REFINED" else None
               for k, p in parent["revision"]["patches"].items()}
    return {"terms": sensor_terms(state["axis"]), "routes": routes, "membership": membership,
            "coarse": classifier(parent["frozen"]["measurement"]), "patches": patches}


def rows_for_r014(archive, case, native, module, raw_read):
    world = get(archive, case, "WORLD_EVALUATOR_ONLY")
    collapsed = get(archive, case, "NATIVE/LOCAL_COLLAPSE/STATE")
    roles = world["task_roles_evaluator_only"]
    joint = {roles["joint"], roles["transfer"]}
    train, test = {"phases": {}}, {"phases": {}}
    for phase_name in PHASES:
        phase = world["phases"][phase_name]
        pkt = get(archive, case, f"NATIVE/{phase_name}/INPUT_PUBLIC")
        axes = sorted(pkt["state13"]["axes"])
        channels = sorted(pkt["parent"]["actions"])
        models = []
        for axis in axes:
            src = pkt["state13"]["axes"][axis]
            models.append({"id": axis, "pin": src["sha256"], "models": threshold_models(src["models"])})
        schema = {"axes": models, "channels": channels, "router": scope_router(pkt["parent"])}
        check(all(train.get(k, v) == v for k, v in schema.items()), "frozen input schema changed")
        train.update(schema)
        tasks = phase["tasks"]

        def read(panel, channel):
            return raw_read(world, panel, channel, phase["collapse"])

        def observable(p):
            values = {a: read(p, a) for a in channels}
            scope = module.admit(native, pkt, values.__getitem__)
            expected = [ENCODE[v] for v in module.axes_values(native, pkt, values.__getitem__, axes)]
            return {"id": p["id"], "values": list(values.values())}, scope, expected

        calibration, calibration_readouts = [], {}
        for p in phase["panels"]:
            row, scope, expected_axes = observable(p)
            calibration_readouts[p["id"]] = [scope, expected_axes]
            row["labels"] = [ENCODE[phase["outcome_table"][p["id"]][t]] for t in tasks]
            calibration.append(row)
        train["phases"][phase_name] = {"tasks": tasks, "calibration": calibration}
        old = get(archive, case, f"NATIVE/{phase_name}/PREDICTIONS")
        eq = get(archive, case, f"OWN_EQUIVALENT/{phase_name}/PREDICTIONS")
        check([(r["sample"], r["task"], r["pred"]) for r in old] ==
              [(r["sample"], r["task"], r["pred"]) for r in eq], "historical methods disagree")
        indexed = {(r["sample"], r["task"]): r for r in old}
        check(len(indexed) == len(old) == len(phase["tests"]) * len(tasks), "invalid archived decision count")
        evaluation = []
        for p in phase["tests"]:
            row, scope, expected_axes = observable(p)
            results = [indexed[p["id"], t] for t in tasks]
            check(all(r["score"] == scope for r in results), "archive scope mismatch")
            row.update(native_scope=scope, native_axes=expected_axes, truth=[ENCODE[r["true"]] for r in results],
                       native=[ENCODE[r["pred"]] for r in results],
                       affected=[p["h"] == world["target_evaluator_only"] and t in joint for t in tasks])
            evaluation.append(row)
        entry = {"evaluation": evaluation, "calibration_readouts": calibration_readouts}
        if phase_name in ("LOCAL_COLLAPSE", "RECOVERY"):
            client = OriginalCalibration(phase, read)
            target = world["target_evaluator_only"]
            selections = {
                "full": phase["panels"],
                "scope_absent": [p for p in phase["panels"] if p["h"] != target],
                "one_side": [p for p in phase["panels"] if p["h"] != target or p["v"] == 0]}
            entry["stress"] = {}
            for name, panels in selections.items():
                ids = sorted(p["id"] for p in panels)
                packet = dict(pkt, previous=collapsed, samples=ids)
                state = module.qualify(native, packet, client)["state"]
                module.verify(packet, state)
                baseline = []
                for p in phase["tests"]:
                    prediction = partial(module.prediction, native, packet, state)
                    baseline.append([ENCODE[prediction(t, partial(read, p), check=False)[0]] for t in tasks])
                entry["stress"][name] = {"calibration_ids": ids, "legacy": baseline}
        test["phases"][phase_name] = entry
    return train, test


def store(path, obj):
    payload = (json.dumps(obj, separators=(",", ":"), sort_keys=True) + "\n").encode()
    # Using GzipFile gives a fixed operating-system byte, as well as a fixed timestamp.
    with path.open("wb") as out, gzip.GzipFile(fileobj=out, filename="", mode="wb",
                                              compresslevel=9, mtime=0) as gz:
        gz.write(payload)
    return hashlib.sha256(payload).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("r008", type=Path)
    parser.add_argument("r014", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    for path, pin in zip((args.r008, args.r014), PINS):
        with path.open("rb") as source:
            check(hashlib.file_digest(source, "sha256").hexdigest() == pin, f"wrong source: {path.name}")
    args.output.mkdir(parents=True, exist_ok=True)
    with (TemporaryDirectory() as directory, zipfile.ZipFile(args.r014) as b,
          zipfile.ZipFile(args.r008) as a):
        folder = Path(directory)
        for info in b.infolist():
            path = PurePosixPath(info.filename)
            if path.parent == PurePosixPath("KOD") and path.suffix == ".py":
                (folder / path.name).write_bytes(b.read(info))
        kernel = folder / "RELATIONS_C6Z.py"
        kernel.write_bytes(b.read("ZRODLO_P1/RELATIONS_C6Z.py"))
        check(a.read("KOD/run006.py") == b.read("KOD/run006.py"), "R008 reader drift")
        sys.path.insert(0, directory)
        import graph004
        import learner014
        import run006
        import run014
        native = graph004.load_native(kernel)
        train, test = {}, {}
        for i in range(1, 5):
            case = f"CASE_{i:02}"
            a_train, a_test = rows_for_r008(a, case, run006.read)
            b_train, b_test = rows_for_r014(b, case, native, learner014, run014.read)
            train[case] = {"discovery": a_train, "transfer": b_train}
            test[case] = {"discovery": a_test, "transfer": b_test}
            print(case, flush=True)
        for name, data in (("calibration", train), ("evaluation", test)):
            digest = store(args.output / f"{name}.json.gz", data)
            print(f"{name} uncompressed SHA-256 {digest}")


if __name__ == "__main__":
    main()
