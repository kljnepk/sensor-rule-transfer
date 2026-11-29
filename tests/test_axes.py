import unittest

from sensor_rules.axes import Axis, Threshold, learn_axis
from sensor_rules.sensors import PairwiseClassifier, SensorFrontEnd


class DiscoveryTests(unittest.TestCase):
    def test_proxy_is_derived_from_terminal_profiles(self):
        raw = [{"left": 0, "right": 1}, {"left": 2, "right": 0}]
        profiles = [("ALLOW", "DENY"), ("DENY", "ALLOW")]
        axis = learn_axis(raw, profiles)
        self.assertEqual([axis.predict(x) for x in raw], [0, 1])
        reverse = learn_axis(raw, profiles[::-1])
        self.assertEqual([reverse.predict(x) for x in raw], [1, 0])

    def test_same_readings_with_conflicting_profiles_abstain(self):
        axis = learn_axis([{"x": 9}, {"x": 9}], [["ALLOW"], ["DENY"]])
        self.assertFalse(axis.models)
        self.assertIsNone(axis.predict({"x": 9}))

    def test_multiple_separators_need_consensus_outside_training(self):
        axis = learn_axis([{"x": 0}, {"x": 10**10}], [["ALLOW"], ["DENY"]])
        self.assertEqual(len(axis.models), 2)
        self.assertIsNone(axis.predict({"x": 400}))
        self.assertEqual(axis.predict({"x": -1}), 0)
        self.assertEqual(axis.predict({"x": 10**11}), 1)

    def test_multiple_separating_channels_can_disagree(self):
        raw = [{"x": 0, "y": 0}, {"x": 1, "y": 1}]
        axis = learn_axis(raw, [["ALLOW"], ["DENY"]])
        self.assertIsNone(axis.predict({"x": 0, "y": 1}))
        self.assertIsNone(axis.predict({"x": 0}))

    def test_unsupported_number_of_profiles_abstains(self):
        profiles = [["ALLOW", "ALLOW"], ["ALLOW", "DENY"], ["DENY", "ALLOW"]]
        for n in (1, 3):
            self.assertFalse(learn_axis([{"x": i} for i in range(n)], profiles[:n]).models)

    def test_profile_and_channel_schema_validation(self):
        for rows, labels in [
            ([], []), ([{"x": 1}], []), ([{"x": 1}], [[]]), ([{}], [["ALLOW"]]),
            ([{"x": 1}], [["unknown"]]), ([{"x": True}], [["ALLOW"]]),
            ([{"x": 1}, {"y": 2}], [["ALLOW"], ["DENY"]]),
            ([{"x": 1}, {"x": 2}], [["ALLOW"], ["DENY", "ALLOW"]])]:
            with self.subTest(rows=rows, labels=labels), self.assertRaises(ValueError):
                learn_axis(rows, labels)

    def test_threshold_comparisons_and_missing_channels(self):
        terms = (("x", 1), ("y", -2))
        le, ge = Threshold(terms, "<=", 2), Threshold(terms, ">=", 2)
        self.assertEqual((le.predict({"x": 4, "y": 1}), ge.predict({"x": 4, "y": 1})), (1, 1))
        self.assertEqual((le.predict({"x": 5, "y": 1}), ge.predict({"x": 5, "y": 1})), (0, 1))
        self.assertIsNone(le.predict({"x": 4}))
        self.assertIsNone(ge.predict({"x": True, "y": 1}))
        with self.assertRaises(ValueError):
            Threshold(terms, ">", 2)

    def test_pairwise_ambiguity_and_unknown_membership_abstain(self):
        test = Axis((Threshold((("x", 1),), ">=", 1),))
        pair = ("A", "B", test)
        classifier = PairwiseClassifier(("A", "B"), (pair,))
        self.assertEqual(classifier.predict({"x": 0}), "B")
        self.assertEqual(classifier.predict({"x": 1}), "A")
        self.assertIsNone(classifier.predict({}))
        self.assertIsNone(PairwiseClassifier(("A", "B", "C"), (pair,)).predict({"x": 1}))

    def test_router_requires_learned_membership_or_matching_refined_route(self):
        def models(channel):
            return [{"terms": [[channel, 1]], "op": ">=", "cut": 1}]

        def classifier(a, b, channel):
            return {"classes": [a, b], "pairs": [{"positive": a, "negative": b,
                                                  "models": models(channel)}]}

        router = {"terms": [["score", 1]], "routes": {"0": "old/fine"},
                  "membership": {"1": models("member")}, "coarse": classifier("old", "new", "x"),
                  "patches": {"old": classifier("fine", "other", "y")}}
        packet = {"channels": ["score", "x", "y", "member"], "router": router,
                  "axes": [{"pin": name, "models": models(name)} for name in ("x", "y")]}
        front = SensorFrontEnd(packet)
        self.assertEqual(front.from_values([0, 1, 1, 0]), ("0", (1, 1)))
        self.assertIsNone(front.route({"score": 0, "x": 1, "y": 0}))
        self.assertIsNone(front.route({"score": 0, "x": 0, "y": 1}))
        self.assertIsNone(front.route({"score": 0, "x": 1}))
        self.assertIsNone(front.route({"score": 1, "member": 0}))
        self.assertEqual(front.route({"score": 1, "member": 1}), "1")
