"""Schedule one agent pipeline at different widths, then under two budgets."""

import json
from pathlib import Path

from dag_scheduler import DAG, Task, schedule

raw = json.loads(Path("data/graph.json").read_text(encoding="utf-8"))
dag = DAG([Task(item["id"], item["cost"], tuple(item["deps"])) for item in raw["tasks"]])
required = tuple(raw["required"])
critical, path = dag.critical_path()
mandatory = dag.ancestors(required)
print(
    "%d tasks, %.0f units of work, critical path %.0f (%s)"
    % (len(dag), sum(t.cost for t in dag), critical, " -> ".join(path))
)
print(
    "the deliverable %s needs %d tasks costing %.0f"
    % (", ".join(required), len(mandatory), sum(dag.by_id[t].cost for t in mandatory))
)

print("\nno budget, widening the pipeline:")
for width in (1, 2, 3, 5):
    result = schedule(dag, concurrency=width, required=required)
    peak = max((len(result.at(t)) for t in [0.5, 3.5, 7.5, 12.5, 20.5, 30.5]), default=0)
    print(
        "  concurrency %d: makespan %4.0f, floor %4.0f, gap %3.0f%%, peak parallel %d"
        % (width, result.makespan, result.lower_bound, 100 * result.gap, peak)
    )

print("\nconcurrency 3, budget 30:")
refused = schedule(dag, concurrency=3, budget=30, required=required)
print("  infeasible: %s" % refused.infeasible)
print("  %s" % refused.reason)

print("\nconcurrency 3, budget 40:")
result = schedule(dag, concurrency=3, budget=40, required=required)
print(result.describe())
print("\ndropped: %d task(s), spent %.0f of 40" % (len(result.dropped), result.spent))
print("the same plan twice is identical: %s" % (schedule(dag, 3, 40, required=required).order == result.order))
print(
    "nothing lost: %d scheduled + %d dropped = %d tasks"
    % (len(result.entries), len(result.dropped), len(dag))
)
