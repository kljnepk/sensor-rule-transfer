from itertools import product
import unittest

from sensor_rules.registry import BINARY_DOMAIN, Observation, Registry


def batch(scope="line", tasks=("joint", "transfer", "control")):
    rows = []
    for a, b in BINARY_DOMAIN:
        labels = {"joint": a ^ b, "transfer": 1 ^ a ^ b, "control": a}
        rows.append(Observation(scope, (a, b), {t: labels[t] for t in tasks}))
    return rows


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.base = Registry(("A", "B"))
        self.active = self.base.qualify(batch() + batch("other"))
        failed = [Observation("line", (row.axes[0], 0), row.labels) for row in batch()]
        self.down = self.active.qualify(failed)

    def test_all_sixteen_boolean_functions(self):
        for table in product((0, 1), repeat=4):
            with self.subTest(table=table):
                rows = [Observation("line", point, {"t": y}) for point, y in zip(BINARY_DOMAIN, table)]
                state = self.base.qualify(rows)
                self.assertEqual(table, tuple(state.predict("line", "t", v) for v in BINARY_DOMAIN))

    def test_transfer_reuses_same_object_with_opposite_orientation(self):
        first = self.base.qualify(batch(tasks=("joint",)))
        second = first.qualify(batch(tasks=("transfer",)))
        a, b = second.bindings["line", "joint"], second.bindings["line", "transfer"]
        self.assertEqual(a.source, b.source)
        self.assertNotEqual(a.invert, b.invert)
        self.assertEqual(first.tables, second.tables)
        self.assertEqual(len(second.tables), 1)
        self.assertNotIn(("line", "transfer"), first.bindings)

    def test_partial_training_and_ambiguous_rows_never_seed_a_rule(self):
        rows = batch()
        for rejected in (rows[:3], rows + [Observation("line", (1, 1), {"joint": 1})]):
            state = self.base.qualify(rejected)
            self.assertIsNone(state.predict("line", "joint", (0, 0)))

    def test_local_collapse_keeps_control_and_unrelated_scope_live(self):
        self.assertEqual(self.down.suspended, {("line", "joint"), ("line", "transfer")})
        for row in batch():
            self.assertEqual(self.down.predict("line", "control", row.axes), row.labels["control"])
            self.assertEqual(self.down.predict("other", "joint", row.axes), row.labels["joint"])
            self.assertIsNone(self.down.predict("line", "joint", row.axes))

    def test_missing_scope_task_or_batch_cannot_clear_a_suspension(self):
        for observations in ([], batch("other"), batch(tasks=("control",)),
                             [Observation(None, (0, 0), {"joint": 0})]):
            with self.subTest(observations=observations):
                self.assertEqual(self.down.qualify(observations).suspended, self.down.suspended)

    def test_disjoint_partial_batches_do_not_pool_across_time(self):
        first, second = batch()[:2], batch()[2:]
        state = self.down.qualify(first).qualify(second)
        self.assertEqual(state.suspended, self.down.suspended)
        self.assertFalse(state.qualify(first + second).suspended)

    def test_full_domain_with_one_disagreement_stays_suspended(self):
        rows = batch() + [Observation("line", (1, 1), {"joint": 1})]
        state = self.down.qualify(rows)
        self.assertIn(("line", "joint"), state.suspended)
        self.assertNotIn(("line", "transfer"), state.suspended)

    def test_full_recovery_is_idempotent_and_preserves_identity(self):
        restored = self.down.qualify(batch())
        self.assertEqual(restored, self.active)
        self.assertEqual(restored.qualify(reversed(batch())), restored)
        self.assertIs(restored.bindings["line", "joint"], self.active.bindings["line", "joint"])

    def test_unknown_and_missing_inputs(self):
        self.assertIsNone(self.active.predict(None, "joint", (0, 0)))
        self.assertIsNone(self.active.predict("line", "absent", (0, 0)))
        self.assertIsNone(self.active.predict("line", "joint", (0, None)))
        self.assertEqual(self.active.predict("line", "control", (1, None)), 1)

    def test_one_axis_binding_needs_both_values_for_readmission(self):
        failed = self.active.qualify([Observation("line", (0, 0), {"control": 1})])
        partial = failed.qualify([Observation("line", (0, None), {"control": 0})])
        self.assertIn(("line", "control"), partial.suspended)
        full = failed.qualify([Observation("line", (x, None), {"control": x}) for x in (0, 1)])
        self.assertNotIn(("line", "control"), full.suspended)

    def test_restricted_commissioned_domain_never_extrapolates(self):
        state = Registry(("A", "B"), domains={"park": {(0, 0)}}).qualify(
            [Observation("park", (0, 0), {"light": 1})])
        self.assertEqual(state.predict("park", "light", (0, 0)), 1)
        self.assertIsNone(state.predict("park", "light", (0, 1)))
        self.assertIsNone(state.qualify(batch("unknown")).predict("unknown", "control", (0, 0)))

    def test_wrong_labels_abort_the_batch_and_do_not_mutate_input_state(self):
        with self.assertRaises(ValueError):
            self.down.qualify(batch() + [Observation("line", (0, 0), {"joint": True})])
        with self.assertRaises(TypeError):
            self.down.bindings["line", "joint"] = None
        self.assertEqual(len(self.down.suspended), 2)
        with self.assertRaises(ValueError):
            self.active.predict("line", "joint", (2, 0))

    def test_changing_ordered_axis_ids_changes_rule_identity(self):
        alt = Registry(("B", "A")).qualify(batch())
        self.assertNotEqual(set(self.active.tables), set(alt.tables))
        with self.assertRaises(ValueError):
            Registry(("B", "B"))
