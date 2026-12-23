"""A task graph: what has to happen, what it costs, what must come first."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Task:
    id: str
    cost: float
    deps: tuple = ()

    def __post_init__(self):
        if self.cost < 0:
            raise ValueError("task %r has a negative cost" % self.id)
        object.__setattr__(self, "deps", tuple(self.deps))


class DAG:
    """Validated tasks. An invalid graph fails here, not halfway through a run."""

    def __init__(self, tasks):
        self.tasks = tuple(tasks)
        self.by_id = {}
        for task in self.tasks:
            if task.id in self.by_id:
                raise ValueError("duplicate task id %r" % task.id)
            self.by_id[task.id] = task
        for task in self.tasks:
            for dep in task.deps:
                if dep not in self.by_id:
                    raise ValueError("task %r depends on unknown task %r" % (task.id, dep))
        self.order = self._topological()

    def _topological(self):
        remaining = {task.id: set(task.deps) for task in self.tasks}
        order = []
        while remaining:
            ready = sorted(tid for tid, deps in remaining.items() if not deps)
            if not ready:
                raise ValueError("the graph has a cycle among %s" % ", ".join(sorted(remaining)))
            for tid in ready:
                order.append(tid)
                del remaining[tid]
            for deps in remaining.values():
                deps.difference_update(ready)
        return order

    def __len__(self):
        return len(self.tasks)

    def __iter__(self):
        return iter(self.tasks)

    def descendants(self, task_id):
        """Every task that has this one, directly or not, as a dependency."""
        out = set()
        changed = True
        while changed:
            changed = False
            for task in self.tasks:
                if task.id in out:
                    continue
                if any(dep in out or dep == task_id for dep in task.deps):
                    out.add(task.id)
                    changed = True
        return out

    def ancestors(self, task_ids):
        """Every task those tasks depend on, plus the tasks themselves."""
        keep = set(task_ids)
        for tid in list(keep):
            if tid not in self.by_id:
                raise ValueError("unknown task %r" % tid)
        changed = True
        while changed:
            changed = False
            for task in self.tasks:
                if task.id in keep and any(dep not in keep for dep in task.deps):
                    keep.update(task.deps)
                    changed = True
        return keep

    def critical_path(self):
        """The longest chain of dependent work, and the tasks on it.

        No amount of concurrency can finish the graph faster than its longest
        chain, so this is the floor a schedule is measured against.
        """
        best = {}
        for tid in self.order:
            task = self.by_id[tid]
            prior = max((best[dep] for dep in task.deps), default=(0.0, ()))
            best[tid] = (prior[0] + task.cost, prior[1] + (tid,))
        if not best:
            return 0.0, ()
        return max(best.values(), key=lambda pair: pair[0])
