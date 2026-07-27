import unittest

from dm_experiments import estimate_ceiling_excess
from dm_scheduler import analyze_dm_schedulability, calculate_liu_layland_bound, assign_dm_priorities
from task_set_parser import Task


class TestDMRTA(unittest.TestCase):
    def test_priority_assignment_by_deadline(self) -> None:
        tasks = [
            Task(task_id="A", wcet=1.0, bcet=1.0, period=10.0, deadline=7.0),
            Task(task_id="B", wcet=1.0, bcet=1.0, period=10.0, deadline=3.0),
            Task(task_id="C", wcet=1.0, bcet=1.0, period=10.0, deadline=5.0),
        ]
        sorted_tasks = assign_dm_priorities(tasks)
        deadlines = [t.deadline for t in sorted_tasks]
        self.assertEqual(deadlines, sorted(deadlines))
        priorities = [t.priority for t in sorted_tasks]
        self.assertEqual(priorities, [1, 2, 3])

    def test_liu_layland_bound_schedulable(self) -> None:
        tasks = [
            Task(task_id="0", wcet=1.0, bcet=1.0, period=4.0, deadline=4.0),
            Task(task_id="1", wcet=1.0, bcet=1.0, period=5.0, deadline=5.0),
            Task(task_id="2", wcet=2.0, bcet=2.0, period=10.0, deadline=10.0),
        ]
        utilization = sum(t.wcet / t.period for t in tasks)
        ll_bound = calculate_liu_layland_bound(len(tasks))
        self.assertLessEqual(utilization, ll_bound)

        schedulable, results, _ = analyze_dm_schedulability(tasks, use_jitter=False)
        self.assertTrue(schedulable)
        self.assertTrue(all(is_sched for _, is_sched in results.values()))

    def test_exact_rta_unschedulable(self) -> None:
        tasks = [
            Task(task_id="0", wcet=2.0, bcet=2.0, period=5.0, deadline=5.0),
            Task(task_id="1", wcet=4.0, bcet=4.0, period=7.0, deadline=7.0),
        ]
        schedulable, results, _ = analyze_dm_schedulability(tasks, use_jitter=False)
        self.assertFalse(schedulable)
        self.assertFalse(results["1"][1])

    def test_jitter_can_break_schedulability(self) -> None:
        tasks = [
            Task(task_id="0", wcet=1.0, bcet=1.0, period=4.0, deadline=4.0, jitter=4.0),
            Task(task_id="1", wcet=2.5, bcet=2.5, period=5.0, deadline=5.0, jitter=0.0),
        ]

        schedulable_no_jitter, _, _ = analyze_dm_schedulability(tasks, use_jitter=False)
        self.assertTrue(schedulable_no_jitter)

        schedulable_with_jitter, results, _ = analyze_dm_schedulability(tasks, use_jitter=True)
        self.assertFalse(schedulable_with_jitter)
        self.assertFalse(results["1"][1])

    def test_ceiling_excess_estimate_matches_fractional_difference(self) -> None:
        hp_tasks = [
            Task(task_id="0", wcet=2.0, bcet=2.0, period=5.0, deadline=5.0),
            Task(task_id="1", wcet=1.0, bcet=1.0, period=7.0, deadline=7.0),
        ]

        analytical_wcrt = 12.0
        expected = (3.0 - (12.0 / 5.0)) * 2.0 + (2.0 - (12.0 / 7.0)) * 1.0

        self.assertAlmostEqual(
            estimate_ceiling_excess(analytical_wcrt, hp_tasks),
            expected,
        )


if __name__ == "__main__":
    unittest.main()
