import unittest

from opt.opt_data import plan_walk_forward


class RollingMembership(unittest.TestCase):
    def test_hand_worked_memberships_and_tail(self):
        ids = [10, 20, 45, 80, 81, 120, 190, 210]
        plan = plan_walk_forward(ids, 3, 2)
        self.assertEqual(plan["dropped_tail"], [210])
        self.assertEqual([(f["start_position"], f["train_steps_dataset_index"], f["eval_steps_dataset_index"])
                          for f in plan["folds"]],
                         [(1, [10, 20, 45], [80, 81]), (3, [45, 80, 81], [120, 190])])

    def test_generated_memberships(self):
        for n in range(1, 21):
            ids = [i * i + 10 for i in range(n)]
            for train in range(1, 9):
                for horizon in range(1, 7):
                    with self.subTest(n=n, train=train, horizon=horizon):
                        if n < train + horizon:
                            with self.assertRaisesRegex(ValueError, "No complete fold"):
                                plan_walk_forward(ids, train, horizon)
                            continue
                        plan = plan_walk_forward(ids, train, horizon)
                        seen = []
                        for k, fold in enumerate(plan["folds"]):
                            left = k * horizon
                            boundary = left + train
                            earlier = fold["train_steps_dataset_index"]
                            held_out = fold["eval_steps_dataset_index"]
                            self.assertEqual(fold["fold"], k + 1)
                            self.assertEqual(earlier, ids[left:boundary])
                            self.assertEqual(held_out, ids[boundary:boundary + horizon])
                            self.assertLess(max(earlier), min(held_out))
                            self.assertTrue(set(seen).isdisjoint(held_out))
                            seen.extend(held_out)
                        self.assertLess(len(plan["dropped_tail"]), horizon)
                        self.assertEqual(seen + plan["dropped_tail"], ids[train:])

    def test_invalid_inputs(self):
        for ids in ([1, 1], [3, 2], [1, 2.5], [True, 2], []):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                plan_walk_forward(ids, 1, 1)
        for size in (0, -1, 1.5, True):
            with self.subTest(size=size), self.assertRaisesRegex(ValueError, "train_size"):
                plan_walk_forward([1, 3], size, 1)
            with self.subTest(size=size), self.assertRaisesRegex(ValueError, "eval_size"):
                plan_walk_forward([1, 3], 1, size)
