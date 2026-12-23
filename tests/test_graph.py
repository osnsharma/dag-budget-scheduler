import unittest

from dag_scheduler.graph import DAG, Task


def dag(*pairs):
    return DAG([Task(tid, cost, deps) for tid, cost, deps in pairs])


CHAIN = [("a", 2, ()), ("b", 3, ("a",)), ("c", 4, ("a",)), ("d", 5, ("b", "c"))]


class ValidationTest(unittest.TestCase):
    def test_duplicate_ids_are_refused(self):
        with self.assertRaises(ValueError):
            dag(("a", 1, ()), ("a", 2, ()))

    def test_an_unknown_dependency_is_refused(self):
        with self.assertRaises(ValueError):
            dag(("a", 1, ("ghost",)))

    def test_a_cycle_is_refused(self):
        with self.assertRaises(ValueError):
            dag(("a", 1, ("b",)), ("b", 1, ("a",)))

    def test_a_negative_cost_is_refused(self):
        with self.assertRaises(ValueError):
            Task("a", -1)

    def test_dependencies_are_stored_as_a_tuple(self):
        self.assertEqual(Task("a", 1, ["b"]).deps, ("b",))


class OrderTest(unittest.TestCase):
    def test_a_task_comes_after_its_dependencies(self):
        graph = dag(*CHAIN)
        position = {tid: index for index, tid in enumerate(graph.order)}
        for task in graph:
            for dep in task.deps:
                self.assertLess(position[dep], position[task.id])

    def test_every_task_is_in_the_order(self):
        self.assertEqual(sorted(dag(*CHAIN).order), ["a", "b", "c", "d"])

    def test_the_length_is_the_task_count(self):
        self.assertEqual(len(dag(*CHAIN)), 4)


class PathTest(unittest.TestCase):
    def test_the_critical_path_follows_the_heaviest_chain(self):
        length, path = dag(*CHAIN).critical_path()
        self.assertEqual((length, path), (11.0, ("a", "c", "d")))

    def test_an_empty_graph_has_no_critical_path(self):
        self.assertEqual(DAG([]).critical_path(), (0.0, ()))

    def test_descendants_are_transitive(self):
        self.assertEqual(sorted(dag(*CHAIN).descendants("a")), ["b", "c", "d"])

    def test_a_leaf_has_no_descendants(self):
        self.assertEqual(dag(*CHAIN).descendants("d"), set())

    def test_ancestors_include_the_task_itself(self):
        self.assertEqual(sorted(dag(*CHAIN).ancestors(["d"])), ["a", "b", "c", "d"])

    def test_ancestors_of_a_root_are_just_the_root(self):
        self.assertEqual(dag(*CHAIN).ancestors(["a"]), {"a"})

    def test_an_unknown_task_has_no_ancestors(self):
        with self.assertRaises(ValueError):
            dag(*CHAIN).ancestors(["ghost"])


if __name__ == "__main__":
    unittest.main()
