"""Run the four archived synthetic worlds from a clean checkout."""
import argparse
import json

from .replay import PHASES, SELECTIONS, load_fixture, replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print all metrics, including unaffected tasks")
    args = parser.parse_args()
    result = replay(load_fixture("calibration"), load_fixture("evaluation"))
    if args.json:
        print(json.dumps(result, indent=2))
        return
    discoveries = [v["discovery"] for v in result["cases"].values()]
    print("Discovered binary axis (R008)")
    print("  Native measurement agreement: {}/{} observations".format(
        sum(v["archive_matches"] for v in discoveries), sum(v["observations"] for v in discoveries)))
    print(f"  Signal-erased worlds with a fitted rule: {sum(v['erased_models'] > 0 for v in discoveries)}")
    print("\nScoped rule transfer (R014)")
    print("  Native decision agreement: {matches}/{total}".format(**result["archive_decisions"]))
    for case, report in result["cases"].items():
        for digest, rule in report["composite_rules"].items():
            outputs = "".join(map(str, rule["outputs_00_01_10_11"]))
            print(f"  {case}: rule {digest[:12]} outputs {outputs} for 00,01,10,11,"
                  f" shared by {len(rule['bindings'])} tasks")
    print(f"  {'Phase':18} {'Correct':>8} {'False ALLOW':>12} {'False DENY':>12} {'Abstain':>9}")
    for phase in PHASES:
        print(f"  {phase:18} " + "{correct:8} {false_allow:12} {false_deny:12} {abstain:9}".format(
            **result["nominal"][phase]))
    print("\nRecovery probes on previously suspended tasks")
    print("  Numbers are comparison counts across the same four worlds in each condition.")
    for phase, selections in result["stress"].items():
        print(f"  {phase}")
        for name in SELECTIONS:
            methods = selections[name]
            old = methods["archived"]["affected"]
            new = methods["guarded"]["affected"]
            print(f"    {name:13} archived errors={old['false_allow'] + old['false_deny']:4d}"
                  f"   guarded errors={new['false_allow'] + new['false_deny']:4d}"
                  f"   guarded abstentions={new['abstain']:4d}")


if __name__ == "__main__":
    main()
