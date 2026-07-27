import unittest
from edf_scheduler import processor_demand_criterion, calculate_edf_wcrt
from task_set_parser import Task

class TestEDFAnalysis(unittest.TestCase):
    def test_u_under_1_but_unschedulable_due_to_deadline(self) -> None:
        """
        Verification Requirement:
        Utilization = 0.7 (which is <= 1.0), but demand exceeds time at L=3.
        """
        tasks = [
            Task(task_id="T1", wcet=2.0, bcet=2.0, period=5.0, deadline=2.0),
            Task(task_id="T2", wcet=3.0, bcet=3.0, period=10.0, deadline=3.0),
        ]
        
        # Verify utilization is low
        utilization = sum(t.wcet / t.period for t in tasks)
        self.assertLessEqual(utilization, 1.0)
        self.assertEqual(utilization, 0.7)

        # PDC should correctly identify this as NOT SCHEDULABLE
        is_schedulable, info = processor_demand_criterion(tasks)
        
        self.assertFalse(is_schedulable)
        self.assertEqual(info["critical_L"], 3.0)

    def test_edf_optimally_utilizes_100_percent(self) -> None:
        """EDF should pass even at 100% utilization if D=T."""
        tasks = [
            Task(task_id="0", wcet=5.0, bcet=5.0, period=10.0, deadline=10.0),
            Task(task_id="1", wcet=5.0, bcet=5.0, period=10.0, deadline=10.0),
        ]
        is_schedulable, _ = processor_demand_criterion(tasks)
        self.assertTrue(is_schedulable)

    def test_utilization_over_one_fails_immediately(self) -> None:
        tasks = [
            Task(task_id="0", wcet=6.0, bcet=6.0, period=10.0, deadline=10.0),
            Task(task_id="1", wcet=6.0, bcet=6.0, period=10.0, deadline=10.0),
        ]
        # U = 1.2
        is_sched, info = processor_demand_criterion(tasks)
        self.assertFalse(is_sched)
        self.assertIn("Utilization exceeds 1.0", info["reason"])

    def test_l_star_optimization_efficiency(self) -> None:
        """Hyperperiod is huge (99*100*101), but L* is small."""
        tasks = [
            Task(task_id="0", wcet=1, bcet=1, period=99, deadline=99),
            Task(task_id="1", wcet=1, bcet=1, period=100, deadline=100),
            Task(task_id="2", wcet=1, bcet=1, period=101, deadline=101),
        ]
        is_sched, info = processor_demand_criterion(tasks)
        self.assertTrue(is_sched)
        # If the tool checked up to the Hyperperiod, 'points_checked' would be thousands.
        # With L*, it should be very small.
        self.assertLess(info["points_checked"], 50)

class TestCalculateEDFWCRT(unittest.TestCase):
    """
    Tests for calculate_edf_wcrt, which constructs the deterministic synchronous EDF schedule over one hyperperiod
    """

    def test_single_task(self):
        # One task: WCRT == WCET, no interference possible.
        tasks = [Task(task_id="T1", wcet=2.0, bcet=2.0, period=5.0, deadline=5.0)]
        result = calculate_edf_wcrt(tasks)
        self.assertAlmostEqual(result["T1"], 2.0)

    def test_edf_orders_by_deadline(self):
        # Both released at t=0.  T1 has deadline=2 (earlier), T2 has deadline=4.
        # EDF runs T1 first: T1 finishes at t=1 (RT=1), T2 finishes at t=2 (RT=2).
        tasks = [
            Task(task_id="T1", wcet=1.0, bcet=1.0, period=4.0, deadline=2.0),
            Task(task_id="T2", wcet=1.0, bcet=1.0, period=4.0, deadline=4.0),
        ]
        result = calculate_edf_wcrt(tasks)
        self.assertAlmostEqual(result["T1"], 1.0)
        self.assertAlmostEqual(result["T2"], 2.0)

    def test_preemption(self):
        # T2 is running (released at t=0, C=3) when T1 arrives at t=3 with an earlier
        # absolute deadline (T1 dl=6 < T2 dl=8).  Hand trace:
        #   t=0:  T1(dl=3,C=1) and T2(dl=8,C=3) released; T1 runs first.
        #   t=1:  T1 done (RT=1).  T2 starts.
        #   t=3:  T1(rel=3,dl=6) released; dl=6 < T2 dl=8 → preempt T2 (1 unit remaining).
        #   t=4:  T1 done (RT=1).  T2 resumes.
        #   t=5:  T2 done (RT=5).
        tasks = [
            Task(task_id="T1", wcet=1.0, bcet=1.0, period=3.0, deadline=3.0),
            Task(task_id="T2", wcet=3.0, bcet=3.0, period=8.0, deadline=8.0),
        ]
        result = calculate_edf_wcrt(tasks)
        self.assertAlmostEqual(result["T1"], 1.0)
        self.assertAlmostEqual(result["T2"], 5.0)

    def test_deadline_tie_breaking_by_task_id(self):
        # Both tasks have identical periods, deadlines, and WCETs, so every pair of
        # jobs released together shares the same absolute deadline.  Tie-breaking must
        # be deterministic: lexicographically smaller task_id ("A") always runs first.
        # Hand trace over hyperperiod=4:
        #   t=0: A(dl=4,C=1) and B(dl=4,C=1) released.  "A" < "B" → A active.
        #   t=1: A done (RT=1).  B active.
        #   t=2: B done (RT=2).
        #   t=4: A(dl=8) and B(dl=8) released.  A active.
        #   t=5: A done (RT=1).  B active.
        #   t=6: B done (RT=2).
        tasks = [
            Task(task_id="A", wcet=1.0, bcet=1.0, period=4.0, deadline=4.0),
            Task(task_id="B", wcet=1.0, bcet=1.0, period=4.0, deadline=4.0),
        ]
        result = calculate_edf_wcrt(tasks)
        self.assertAlmostEqual(result["A"], 1.0)
        self.assertAlmostEqual(result["B"], 2.0)

    def test_wcrt_bounded_by_deadline_when_schedulable(self):
        # For any schedulable task set the WCRT of every task must not exceed its deadline.
        tasks = [
            Task(task_id="T1", wcet=1.0, bcet=1.0, period=4.0, deadline=4.0),
            Task(task_id="T2", wcet=2.0, bcet=2.0, period=6.0, deadline=6.0),
            Task(task_id="T3", wcet=1.0, bcet=1.0, period=12.0, deadline=12.0),
        ]
        is_schedulable, _ = processor_demand_criterion(tasks)
        self.assertTrue(is_schedulable)

        result = calculate_edf_wcrt(tasks)
        task_map = {t.task_id: t for t in tasks}
        for tid, wcrt in result.items():
            self.assertLessEqual(wcrt, task_map[tid].deadline + 1e-9)


if __name__ == "__main__":
    unittest.main()
