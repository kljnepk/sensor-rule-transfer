"""Offline experiment driver. Ground truth is consumed only after calibration."""
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
import gzip
import hashlib
import json
from pathlib import Path

from .axes import learn_axis
from .registry import Observation, Registry
from .sensors import SensorFrontEnd

ROOT = Path(__file__).resolve().parents[1]
PHASES = ("COMPOSITION", "TRANSFER", "LOCAL_COLLAPSE", "RECOVERY")
SELECTIONS = ("full", "scope_absent", "one_side")
DIGESTS = {"calibration": "68c2b4d5ead1e6590ef56b9756a1a3688c6dec5a484195fa29f3e65a3e347d16",
           "evaluation": "d1985e9af5edcf72ccf0d299d4c837f5cdc8aebf45502217e66f44014572f8d4"}


def load_fixture(name, directory=None):
    directory = ROOT / "fixtures" if directory is None else Path(directory)
    with gzip.open(directory / f"{name}.json.gz", "rb") as stream:
        payload = stream.read()
    if hashlib.sha256(payload).hexdigest() != DIGESTS[name]:
        raise ValueError(f"unexpected {name} fixture digest")
    return json.loads(payload)


def readings(channels, values):
    return dict(zip(channels, values, strict=True))


def calibration_rows(packet, phase, sensors):
    batch = packet["phases"][phase]
    rows = {}
    for row in batch["calibration"]:
        scope, values = sensors.from_values(row["values"])
        labels = dict(zip(batch["tasks"], row["labels"], strict=True))
        rows[row["id"]] = Observation(scope, values, labels)
    return rows


@dataclass
class Score:
    correct: int = 0
    false_allow: int = 0
    false_deny: int = 0
    abstain: int = 0

    def add(self, prediction, truth):
        if prediction is None:
            self.abstain += 1
        elif prediction == truth:
            self.correct += 1
        elif prediction == 1:
            self.false_allow += 1
        else:
            self.false_deny += 1


def new_stress():
    return {phase: {name: {method: {area: Score() for area in ("affected", "other")}
                                   for method in ("archived", "guarded")}
                    for name in SELECTIONS} for phase in ("LOCAL_COLLAPSE", "RECOVERY")}


def discovery(train, test):
    channels = train["channels"]
    profiles = [r["profile"] for r in train["rows"]]
    axis = learn_axis([readings(channels, r["values"]) for r in train["rows"]], profiles)
    erased = learn_axis([readings(channels, r["erased"]) for r in train["rows"]], profiles)
    matches = sum(axis.predict(readings(channels, r["values"])) == r["native_axis"] for r in test)
    return {"archive_matches": matches, "observations": len(test), "models": len(axis.models),
            "erased_models": len(erased.models)}


def compare_decisions(evaluation, state, tasks, historical, tallies):
    for (row, scope, values), old in zip(evaluation, historical, strict=True):
        for task, native, truth, affected in zip(tasks, old, row["truth"], row["affected"], strict=True):
            where = "affected" if affected else "other"
            tallies["archived"][where].add(native, truth)
            tallies["guarded"][where].add(state.predict(scope, task, values), truth)


def replay(train, test):
    phase_scores = {p: Score() for p in PHASES}
    stress = new_stress()
    cases = {}
    archive_matches, readout_matches = Counter(), Counter()
    for case, inputs in sorted(train.items()):
        reference = test[case]
        case_result = {"discovery": discovery(inputs["discovery"], reference["discovery"])}
        packet = inputs["transfer"]
        sensors = SensorFrontEnd(packet)
        commissioned = calibration_rows(packet, PHASES[0], sensors)
        domains = defaultdict(set)
        for row in commissioned.values():
            if row.scope is not None:
                domains[row.scope].add(row.axes)
        state = Registry(sensors.pins, domains=domains)
        timeline = {}
        for phase in PHASES:
            tasks = packet["phases"][phase]["tasks"]
            batch = commissioned if phase == PHASES[0] else calibration_rows(packet, phase, sensors)
            before = state
            state = state.qualify(batch.values())
            added = set(state.bindings) - set(before.bindings)
            timeline[phase] = {
                "compositions": len(state.tables),
                "new_composite_bindings": sum(state.bindings[k].kind == "composite" for k in added),
                "inverted_new_composite_bindings": sum(state.bindings[k].kind == "composite"
                                                       and state.bindings[k].invert for k in added),
                "suspended_bindings": len(state.suspended)}
            ref = reference["transfer"]["phases"][phase]
            for sample, observation in batch.items():
                readout_matches["calibration_matches"] += (
                    [observation.scope, list(observation.axes)] == ref["calibration_readouts"][sample])
                readout_matches["calibration_total"] += 1
            evaluation = [(r, *sensors.from_values(r["values"])) for r in ref["evaluation"]]
            for row, scope, values in evaluation:
                readout_matches["test_matches"] += int(scope == row["native_scope"] and
                                                        list(values) == row["native_axes"])
                readout_matches["test_total"] += 1
                for task, native, truth in zip(tasks, row["native"], row["truth"], strict=True):
                    pred = state.predict(scope, task, values)
                    archive_matches["matches"] += int(pred == native)
                    archive_matches["total"] += 1
                    phase_scores[phase].add(pred, truth)
            if phase == "LOCAL_COLLAPSE":
                collapsed = state
            if phase in stress:
                for selection, scenario in ref["stress"].items():
                    subset = (batch[k] for k in scenario["calibration_ids"])
                    guarded = collapsed.qualify(subset)
                    compare_decisions(evaluation, guarded, tasks, scenario["legacy"], stress[phase][selection])
        case_result["timeline"] = timeline
        case_result["composite_rules"] = {
            digest: {"outputs_00_01_10_11": list(table),
                     "bindings": [{"scope": k[0], "task": k[1], "inverted": b.invert}
                                  for k, b in sorted(state.bindings.items()) if b.source == digest]}
            for digest, table in state.tables.items()}
        cases[case] = case_result
    return {
        "cases": cases, "nominal": {k: asdict(v) for k, v in phase_scores.items()},
        "archive_decisions": dict(archive_matches), "sensor_readouts": dict(readout_matches),
        "stress": {phase: {sel: {method: {area: asdict(score) for area, score in areas.items()}
                                 for method, areas in methods.items()}
                           for sel, methods in selections.items()}
                   for phase, selections in stress.items()}}
