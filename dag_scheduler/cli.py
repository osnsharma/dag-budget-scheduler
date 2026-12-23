"""Command line: lay out a task graph under a concurrency cap and a budget."""

import argparse
import json
import sys

from .graph import DAG, Task
from .scheduler import schedule


def load(path):
    with open(path, encoding="utf-8") as handle:
        raw = json.load(handle)
    tasks = [
        Task(str(item["id"]), float(item["cost"]), tuple(item.get("deps", [])))
        for item in raw.get("tasks", [])
    ]
    if not tasks:
        raise SystemExit("%s has no tasks" % path)
    return DAG(tasks), tuple(raw.get("required", []))


def cmd_plan(args):
    dag, required = load(args.graph)
    if args.required is not None:
        required = tuple(name.strip() for name in args.required.split(",") if name.strip())
    result = schedule(dag, args.concurrency, args.budget, args.priority, required)
    if result.infeasible:
        print("cannot plan: %s" % result.reason)
        return 2
    print(
        "%d tasks, concurrency %d, budget %s, priority %s, required %s"
        % (
            len(dag),
            args.concurrency,
            "none" if args.budget is None else "%.1f" % args.budget,
            args.priority,
            ", ".join(required) or "none",
        )
    )
    print(result.describe())
    print(
        "efficiency: %.0f%% of the floor (gap %.0f%%)"
        % (100 * (1 - result.gap) if result.makespan else 0.0, 100 * result.gap)
    )
    return 0 if not result.dropped else 1


def build_parser():
    parser = argparse.ArgumentParser(
        prog="dag-budget-scheduler",
        description="Schedule a task graph under a concurrency cap and a spending budget.",
    )
    subs = parser.add_subparsers(dest="command", required=True)
    plan = subs.add_parser("plan", help="print the schedule")
    plan.add_argument("--graph", required=True)
    plan.add_argument("--concurrency", type=int, default=2)
    plan.add_argument("--budget", type=float)
    plan.add_argument("--priority", choices=["critical", "cost", "id"], default="critical")
    plan.add_argument("--required", help="comma separated tasks that must be completed; defaults to the graph's list")
    plan.set_defaults(func=cmd_plan)
    return parser


def main(argv=None):
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
