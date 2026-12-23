# dag-budget-scheduler

Lay out a task graph under a concurrency cap and a spending budget, refuse the plan when the deliverable cannot be afforded, and measure the schedule against the floor no amount of parallelism can beat.

```
$ python3 demo.py
11 tasks, 50 units of work, critical path 28 (plan -> retrieve-docs -> analyse-a -> merge -> deep-dive)
the deliverable publish needs 10 tasks costing 38

no budget, widening the pipeline:
  concurrency 1: makespan   50, floor   50, gap   0%, peak parallel 1
  concurrency 2: makespan   32, floor   28, gap  14%, peak parallel 2
  concurrency 3: makespan   28, floor   28, gap   0%, peak parallel 3
  concurrency 5: makespan   28, floor   28, gap   0%, peak parallel 3

concurrency 3, budget 30:
  infeasible: True
  the required work alone costs 38.0, over the budget of 30.0

concurrency 3, budget 40:
task          start finish   cost
plan            0.0    3.0
retrieve-docs    3.0    7.0
retrieve-web    3.0    7.0
analyse-a       7.0   13.0
analyse-b       7.0   12.0
analyse-c       7.0   12.0
merge          13.0   16.0
write          16.0   21.0
verify         21.0   23.0
publish        23.0   24.0
deep-dive    dropped: optional work, and the budget only has 2.0 left
makespan 24.0, lower bound 24.0, spent 38.0

dropped: 1 task(s), spent 38 of 40
the same plan twice is identical: True
nothing lost: 10 scheduled + 1 dropped = 11 tasks
```

No dependencies, no API key. Python 3.9 or newer, standard library only.

## The three things it guarantees

**Dependencies are respected.** No task starts before everything it depends on has finished, checked task by task in the tests rather than assumed.

**The cap holds.** At no instant do more tasks run than the concurrency allows. `Schedule.at(time)` exists so this is checkable instead of plausible.

**The budget is never exceeded, and a plan that cannot deliver is refused.** This is the part worth reading. A scheduler that just stops spending when the money runs out produces the worst outcome available: every analysis finished, no output written, and a report that looks successful. So the deliverable and everything it needs are selected first. If the budget cannot cover them, the plan comes back infeasible with the number it would take, and nothing runs. Only then does optional work fill whatever money is left.

In the demo the publishable pipeline costs 38 and the optional deep dive costs 12. At a budget of 30 the answer is "cannot plan: the required work alone costs 38.0, over the budget of 30.0" and nothing is scheduled. At 40 the pipeline runs, the deep dive is dropped with its reason, and the makespan is 24 against a floor of 24.

## What the floor is

`lower_bound` is the larger of the longest dependent chain among the tasks actually being run and total work divided by the concurrency. Neither can be beaten by any ordering, so `gap` says how much slack the schedule has rather than what the scheduler hopes it achieved. Widening the pipeline shows the shape of the problem: concurrency 1 takes 50, concurrency 2 takes 32 against a floor of 28, and concurrency 3 reaches the floor at 28. Concurrency 5 changes nothing, because the critical path is 28 and more slots cannot help.

## Command line

```
$ python3 -m dag_scheduler plan --graph data/graph.json --concurrency 3 --budget 40
11 tasks, concurrency 3, budget 40.0, priority critical, required publish
task          start finish   cost
plan            0.0    3.0
retrieve-docs    3.0    7.0
retrieve-web    3.0    7.0
analyse-a       7.0   13.0
analyse-b       7.0   12.0
analyse-c       7.0   12.0
merge          13.0   16.0
write          16.0   21.0
verify         21.0   23.0
publish        23.0   24.0
deep-dive    dropped: optional work, and the budget only has 2.0 left
makespan 24.0, lower bound 24.0, spent 38.0
efficiency: 100% of the floor (gap 0%)
```

`--priority` picks which ready task goes first: `critical` (longest remaining chain, the default), `cost` (most expensive first), or `id`. The ready list is re-sorted at every event and ties break on the task id, so the same graph and arguments always produce the same schedule. `--required` overrides the graph's own list of tasks that must complete.

Exit codes: 0 when everything ran, 1 when something was dropped, 2 when the plan is infeasible.

## Graph format

```
{"required": ["publish"], "tasks": [{"id": "plan", "cost": 3, "deps": []}, ...]}
```

A duplicate id, a dependency on a task that does not exist, a cycle or a negative cost is refused when the graph is loaded, not halfway through a run.

## Layout

```
dag_scheduler/graph.py      validation, topological order, ancestors, critical path
dag_scheduler/scheduler.py  budget selection, list scheduling, the floor
dag_scheduler/cli.py        plan
data/graph.json             an eleven task agent pipeline with an optional branch
demo.py                     the run printed above
```

## Tests

```
$ python3 -m unittest discover -s tests -p 'test_*.py'
.......................................
----------------------------------------------------------------------
Ran 39 tests in 0.007s

OK
```

39 tests: graph validation including cycles and unknown dependencies, an ordering check that walks every dependency edge, the concurrency cap sampled across the whole timeline, the budget never exceeded, dependents of a dropped task dropped with it, an infeasible plan returning nothing, optional work surviving when the money is there, the floor never beaten, determinism, and the CLI end to end.

## What it does not do

- Costs are numbers in whatever unit you supply; there is no pricing model inside.
- No retries, no mid-run failures, no re-planning when a task runs longer than estimated. A task is a fixed cost and a fixed duration.
- The scheduler is greedy. It is not optimal: where a shorter task should go first to unblock a chain, `--priority` has to be chosen by hand, and the gap to the floor is reported rather than closed.
