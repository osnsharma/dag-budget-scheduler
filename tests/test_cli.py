import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from dag_scheduler.cli import main

GRAPH = {
    "required": ["publish"],
    "tasks": [
        {"id": "plan", "cost": 3, "deps": []},
        {"id": "work", "cost": 5, "deps": ["plan"]},
        {"id": "publish", "cost": 1, "deps": ["work"]},
        {"id": "optional", "cost": 9, "deps": ["plan"]},
    ],
}


def run(argv):
    out = io.StringIO()
    with redirect_stdout(out):
        code = main(argv)
    return code, out.getvalue()


class CliTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.graph = Path(self.dir.name) / "graph.json"
        self.graph.write_text(json.dumps(GRAPH), encoding="utf-8")

    def test_plan_prints_the_schedule_and_the_floor(self):
        code, text = run(["plan", "--graph", str(self.graph), "--concurrency", "2"])
        self.assertEqual(code, 0)
        self.assertIn("plan", text)
        self.assertIn("makespan", text)
        self.assertIn("efficiency", text)

    def test_plan_exits_two_when_the_deliverable_cannot_be_afforded(self):
        code, text = run(["plan", "--graph", str(self.graph), "--concurrency", "2", "--budget", "8"])
        self.assertEqual(code, 2)
        self.assertIn("cannot plan", text)

    def test_plan_reports_a_dropped_optional_task(self):
        code, text = run(["plan", "--graph", str(self.graph), "--concurrency", "2", "--budget", "12"])
        self.assertEqual(code, 1)
        self.assertIn("optional work", text)

    def test_the_required_list_can_be_overridden(self):
        code, text = run(
            ["plan", "--graph", str(self.graph), "--concurrency", "1", "--required", "work"]
        )
        self.assertEqual(code, 0)
        self.assertIn("required work", text)

    def test_a_graph_without_tasks_is_refused(self):
        empty = Path(self.dir.name) / "empty.json"
        empty.write_text('{"tasks": []}', encoding="utf-8")
        with self.assertRaises(SystemExit):
            run(["plan", "--graph", str(empty)])


if __name__ == "__main__":
    unittest.main()
