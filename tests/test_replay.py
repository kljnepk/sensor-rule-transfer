from pathlib import Path
from tempfile import TemporaryDirectory
import gzip
import unittest

from sensor_rules.replay import PHASES, load_fixture, replay
from sensor_rules.sensors import SensorFrontEnd


class ArchivedWorldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.train = load_fixture("calibration")
        cls.reference = load_fixture("evaluation")
        cls.result = replay(cls.train, cls.reference)

    def test_separate_splits_and_no_evaluator_input(self):
        for case, packet in self.train.items():
            ref = self.reference[case]
            discovery = packet["discovery"]
            self.assertTrue(all(len(pair) == 2 for pair in discovery["profile_columns"]))
            signatures = {tuple(p) for p in discovery["profile_columns"]}
            self.assertEqual(len(signatures), len(discovery["profile_columns"]))
            self.assertTrue(all(len(row["profile"]) == len(signatures) for row in discovery["rows"]))
            self.assertTrue({r["id"] for r in discovery["rows"]}.isdisjoint(
                r["id"] for r in ref["discovery"]))
            train_ids, test_ids = set(), set()
            for phase in PHASES:
                rows = packet["transfer"]["phases"][phase]["calibration"]
                self.assertTrue(all(set(r) == {"id", "values", "labels"} for r in rows))
                train_ids.update(r["id"] for r in rows)
                test_ids.update(r["id"] for r in ref["transfer"]["phases"][phase]["evaluation"])
            self.assertTrue(train_ids.isdisjoint(test_ids))

    def test_discovery_and_erased_signal_controls(self):
        for case in self.result["cases"].values():
            d = case["discovery"]
            self.assertEqual(d["archive_matches"], d["observations"])
            self.assertEqual(d["observations"], 384)
            self.assertGreater(d["models"], 0)
            self.assertEqual(d["erased_models"], 0)

    def test_routing_and_both_axes_reconstructed_from_raw_channels(self):
        self.assertEqual(self.result["sensor_readouts"], {
            "calibration_matches": 1296, "calibration_total": 1296,
            "test_matches": 3456, "test_total": 3456})
        for packet in self.train.values():
            front = SensorFrontEnd(packet["transfer"])
            self.assertEqual(front.measure({}), (None, (None, None)))
            self.assertIsNone(front.route({k: 10**6 * (i+1) for i, k in enumerate(front.channels)}))

    def test_each_nominal_decision_matches_both_historical_backends(self):
        self.assertEqual(self.result["archive_decisions"], {"matches": 9504, "total": 9504})
        for phase, correct, abstain in zip(PHASES, (1728, 2592, 1568, 2592), (0, 0, 1024, 0)):
            self.assertEqual(self.result["nominal"][phase], {
                "correct": correct, "false_allow": 0, "false_deny": 0, "abstain": abstain})

    def test_one_shared_composition_per_world(self):
        for case in self.result["cases"].values():
            line = case["timeline"]
            self.assertEqual([line[p]["compositions"] for p in PHASES], [1, 1, 1, 1])
            self.assertEqual([line[p]["suspended_bindings"] for p in PHASES], [0, 0, 2, 0])
            self.assertEqual(line["TRANSFER"]["inverted_new_composite_bindings"], 1)
            rule, = case["composite_rules"].values()
            self.assertEqual({b["inverted"] for b in rule["bindings"]}, {False, True})
            self.assertEqual(len({b["scope"] for b in rule["bindings"]}), 1)

    def test_full_and_partial_requalification_against_archived_native_code(self):
        wrong = dict(correct=512, false_allow=256, false_deny=256, abstain=0)
        deferred = dict(correct=0, false_allow=0, false_deny=0, abstain=1024)
        ok = dict(correct=1024, false_allow=0, false_deny=0, abstain=0)
        other = dict(correct=1568, false_allow=0, false_deny=0, abstain=0)
        for phase, selections in self.result["stress"].items():
            for name, methods in selections.items():
                with self.subTest(phase=phase, selection=name):
                    fault, complete = phase == "LOCAL_COLLAPSE", name == "full"
                    legacy = (deferred if complete else wrong) if fault else ok
                    guarded = deferred if fault or not complete else ok
                    self.assertEqual(methods["guarded"], {"affected": guarded, "other": other})
                    self.assertEqual(methods["archived"], {"affected": legacy, "other": other})

    def test_changed_fixture_is_rejected(self):
        with TemporaryDirectory() as folder:
            with gzip.open(Path(folder) / "calibration.json.gz", "wb") as stream:
                stream.write(b"{}")
            with self.assertRaisesRegex(ValueError, "digest"):
                load_fixture("calibration", folder)
