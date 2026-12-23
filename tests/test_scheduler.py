import unittest

from dag_scheduler.graph import DAG, Task
from dag_scheduler.scheduler import schedule

TASKS = [
    Task("plan", 3),
    Task("docs", 4, ("plan",)),
    Task("web", 4, ("plan",)),
    Task("a", 6, ("docs",)),
    Task("b", 5, ("docs",)),
    Task("c", 5, ("web",)),
    Task("merge", 3, ("a", "b", "c")),
    Task("write", 5, ("merge",)),
    Task("publish", 1, ("write",)),
    Task("optional", 12, ("merge",)),
]
DAG_ = DAG(TASKS)
TOTAL = sum(task.cost for task in TASKS)


class OrderingTest(unittest.TestCase):
    def test_every_dependency_finishes_before_its_task_starts(self):
        result = schedule(DAG_, concurrency=3)
        finish = {entry.id: entry.finish for entry in result.entries}
        for task in TASKS:
            for dep in task.deps:
                self.assertLessEqual(finish[dep], dict((e.id, e.start) for e in result.entries)[task.id])

    def test_every_task_is_either_scheduled_or_dropped(self):
        result = schedule(DAG_, concurrency=2, budget=25)
        self.assertEqual(len(result.entries) + len(result.dropped), len(TASKS))

    def test_the_same_input_gives_the_same_schedule(self):
        first = schedule(DAG_, concurrency=3)
        second = schedule(DAG_, concurrency=3)
        self.assertEqual(first.order, second.order)
        self.assertEqual(first.makespan, second.makespan)

    def test_an_empty_graph_finishes_at_once(self):
        result = schedule(DAG([]), concurrency=2)
        self.assertEqual((result.makespan, result.entries, result.dropped), (0.0, (), ()))

    def test_a_zero_concurrency_is_refused(self):
        with self.assertRaises(ValueError):
            schedule(DAG_, concurrency=0)


class ConcurrencyTest(unittest.TestCase):
    def test_no_more_than_the_cap_run_at_once(self):
        for width in (1, 2, 3, 4):
            result = schedule(DAG_, concurrency=width)
            for step in range(0, 40):
                self.assertLessEqual(len(result.at(step * 0.5)), width)

    def test_one_slot_means_one_task_at_a_time(self):
        result = schedule(DAG_, concurrency=1)
        self.assertEqual(result.makespan, TOTAL)

    def test_at_reports_a_task_only_while_it_runs(self):
        result = schedule(DAG_, concurrency=1)
        self.assertIn("plan", result.at(1.0))
        self.assertEqual(result.at(100.0), [])


class BudgetTest(unittest.TestCase):
    def test_the_budget_is_never_exceeded(self):
        result = schedule(DAG_, concurrency=3, budget=20)
        self.assertLessEqual(result.spent, 20 + 1e-9)

    def test_a_dropped_task_takes_its_dependents_with_it(self):
        result = schedule(DAG_, concurrency=3, budget=20, required=("publish",))
        dropped = {task_id for task_id, _reason in result.dropped}
        self.assertTrue({"publish", "write"} <= dropped or result.infeasible)

    def test_a_budget_that_cannot_cover_the_deliverable_is_refused(self):
        result = schedule(DAG_, concurrency=3, budget=10, required=("publish",))
        self.assertTrue(result.infeasible)
        self.assertIn("required work alone costs", result.reason)
        self.assertEqual(result.entries, ())

    def test_a_budget_that_covers_the_deliverable_drops_only_the_optional_work(self):
        result = schedule(DAG_, concurrency=3, budget=40, required=("publish",))
        self.assertFalse(result.infeasible)
        self.assertEqual([task_id for task_id, _r in result.dropped], ["optional"])
        self.assertIn("publish", result.order)

    def test_optional_work_is_kept_when_the_budget_allows(self):
        result = schedule(DAG_, concurrency=3, budget=TOTAL, required=("publish",))
        self.assertEqual(result.dropped, ())
        self.assertEqual(result.spent, TOTAL)

    def test_required_work_is_never_dropped_for_optional_work(self):
        result = schedule(DAG_, concurrency=3, budget=40, required=("publish",))
        self.assertNotIn("publish", {task_id for task_id, _r in result.dropped})


class FloorTest(unittest.TestCase):
    def test_the_makespan_is_never_below_the_floor(self):
        for width in (1, 2, 3):
            result = schedule(DAG_, concurrency=width)
            self.assertGreaterEqual(result.makespan + 1e-9, result.lower_bound)

    def test_the_floor_accounts_for_the_dropped_work(self):
        with_optional = schedule(DAG_, concurrency=3)
        without = schedule(DAG_, concurrency=3, budget=40, required=("publish",))
        self.assertLess(without.lower_bound, with_optional.lower_bound)

    def test_priority_changes_the_order_but_keeps_the_plan_valid(self):
        critical = schedule(DAG_, concurrency=2, priority="critical")
        cheapest = schedule(DAG_, concurrency=2, priority="cost")
        self.assertEqual(sorted(critical.order), sorted(cheapest.order))
        self.assertGreaterEqual(critical.makespan + 1e-9, critical.lower_bound)

    def test_an_unknown_priority_is_refused(self):
        with self.assertRaises(ValueError):
            schedule(DAG_, concurrency=2, priority="fastest")

    def test_describe_names_the_totals(self):
        text = schedule(DAG_, concurrency=2).describe()
        self.assertIn("makespan", text)
        self.assertIn("lower bound", text)


if __name__ == "__main__":
    unittest.main()
