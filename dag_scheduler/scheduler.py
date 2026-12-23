"""Fitting a task graph into a concurrency cap and a budget.

Two things must be true of any schedule this produces, and both are checked by
the tests: no more than the allowed number of tasks run at once, and the total
spend never goes past the budget. A task that would break the budget is not run
at all, and neither is anything that depended on it: half a pipeline is a
pipeline that never finishes, and pretending otherwise hides the problem.
"""

from dataclasses import dataclass, field as dc_field

EPSILON = 1e-9


@dataclass(frozen=True)
class Entry:
    id: str
    start: float
    finish: float

    @property
    def duration(self):
        return self.finish - self.start


@dataclass
class Schedule:
    entries: tuple = ()
    dropped: tuple = ()
    spent: float = 0.0
    makespan: float = 0.0
    lower_bound: float = 0.0
    infeasible: bool = False
    reason: str = ""

    @property
    def order(self):
        return tuple(entry.id for entry in self.entries)

    @property
    def gap(self):
        """How much of the schedule is above the floor, as a fraction."""
        if self.lower_bound <= 0:
            return 0.0
        return self.makespan / self.lower_bound - 1

    def at(self, time):
        """The tasks running at a moment. Used to check the concurrency cap."""
        return [
            entry.id
            for entry in self.entries
            if entry.start <= time + EPSILON and time < entry.finish - EPSILON
        ]

    def describe(self):
        lines = ["%-12s %6s %6s %6s" % ("task", "start", "finish", "cost")]
        for entry in sorted(self.entries, key=lambda e: (e.start, e.id)):
            lines.append("%-12s %6.1f %6.1f" % (entry.id, entry.start, entry.finish))
        for task_id, reason in self.dropped:
            lines.append("%-12s dropped: %s" % (task_id, reason))
        lines.append(
            "makespan %.1f, lower bound %.1f, spent %.1f"
            % (self.makespan, self.lower_bound, self.spent)
        )
        return "\n".join(lines)


def _priority(dag, name):
    if name == "id":
        return lambda task_id: task_id
    if name == "cost":
        return lambda task_id: (-dag.by_id[task_id].cost, task_id)
    if name == "critical":
        # Longest remaining chain first: the work that will hold everything up.
        remaining = {}
        for tid in reversed(dag.order):
            task = dag.by_id[tid]
            children = [other for other in dag.tasks if tid in other.deps]
            remaining[tid] = task.cost + max((remaining[c.id] for c in children), default=0.0)
        return lambda task_id: (-remaining[task_id], task_id)
    raise ValueError("unknown priority %r" % name)


def _critical_of(dag, kept):
    """The longest dependent chain among the tasks actually being run."""
    best = {}
    for tid in dag.order:
        if tid not in kept:
            continue
        task = dag.by_id[tid]
        best[tid] = task.cost + max((best[dep] for dep in task.deps if dep in best), default=0.0)
    return max(best.values(), default=0.0)


def _select(dag, budget, required, rank):
    """Decide what to run before deciding when.

    The deliverable and everything it needs come first: if the budget cannot
    cover them, the plan is refused rather than half-run. Optional work is then
    admitted in priority order while money is left.
    """
    mandatory = dag.ancestors(required) if required else set()
    mandatory_cost = sum(dag.by_id[tid].cost for tid in mandatory)
    if budget is not None and mandatory_cost > budget + EPSILON:
        reason = "the required work alone costs %.1f, over the budget of %.1f" % (mandatory_cost, budget)
        return set(mandatory), [], reason
    kept = set(mandatory)
    dropped = []
    remaining = budget - mandatory_cost if budget is not None else None
    for tid in sorted(dag.order, key=rank):
        if tid in kept:
            continue
        if remaining is not None and dag.by_id[tid].cost > remaining + EPSILON:
            dropped.append(
                (
                    tid,
                    "optional work, and the budget only has %.1f left" % max(remaining, 0.0),
                )
            )
            continue
        kept.add(tid)
        if remaining is not None:
            remaining -= dag.by_id[tid].cost
    return kept, dropped, ""


def schedule(dag, concurrency=2, budget=None, priority="critical", required=()):
    """Place every task in time, or say why it was not placed.

    Every task ends up either scheduled or listed as dropped: nothing may
    disappear quietly, because a task that vanishes from the report looks the
    same as a task that finished.
    """
    if concurrency < 1:
        raise ValueError("concurrency must be at least 1")
    rank = _priority(dag, priority)
    kept, dropped, refusal = _select(dag, budget, tuple(required), rank)
    if refusal:
        return Schedule(
            (),
            tuple((task.id, refusal) for task in dag),
            0.0,
            0.0,
            dag.critical_path()[0],
            True,
            refusal,
        )
    dropped_ids = {tid for tid, _reason in dropped}
    entries = []
    placed = set()
    finished = {}
    running = []
    spent = 0.0
    now = 0.0

    while len(placed) + len(dropped_ids) < len(dag):
        dropped_before = len(dropped_ids)
        # 1. Anything that depended on a dropped task is dropped too.
        changed = True
        while changed:
            changed = False
            for tid in dag.order:
                if tid in placed or tid in dropped_ids:
                    continue
                if any(dep in dropped_ids for dep in dag.by_id[tid].deps):
                    dropped.append((tid, "depends on a task that was not run"))
                    dropped_ids.add(tid)
                    changed = True
            for tid in list(dag.order):
                if tid in placed or tid in dropped_ids or tid in kept:
                    continue

        # 2. What can start now: every dependency has finished.
        ready = [
            tid
            for tid in dag.order
            if tid not in placed
            and tid not in dropped_ids
            and all(dep in finished for dep in dag.by_id[tid].deps)
        ]

        # 3. Start what fits, in priority order, while the budget allows.
        started = 0
        for tid in sorted(ready, key=rank):
            if len(running) >= concurrency:
                break
            cost = dag.by_id[tid].cost
            if budget is not None and spent + cost > budget + EPSILON:
                dropped.append(
                    (
                        tid,
                        "cost %.1f would take the total to %.1f, past the budget of %.1f"
                        % (cost, spent + cost, budget),
                    )
                )
                dropped_ids.add(tid)
                continue
            entries.append(Entry(tid, now, now + cost))
            running.append((now + cost, tid))
            placed.add(tid)
            spent += cost
            started += 1

        # 4. Move to the next event: the earliest finish among what is running.
        if running:
            now = min(finish for finish, _tid in running)
            for finish, tid in [pair for pair in running if pair[0] <= now + EPSILON]:
                finished[tid] = finish
            running = [pair for pair in running if pair[0] > now + EPSILON]
        elif started == 0 and len(dropped_ids) == dropped_before:
            break

    makespan = max((entry.finish for entry in entries), default=0.0)
    floor = max(_critical_of(dag, kept), spent / concurrency if concurrency else spent)
    return Schedule(tuple(entries), tuple(dropped), spent, makespan, floor)
