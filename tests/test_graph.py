from random import Random
from unittest import TestCase

from riftmap.graph import adjacency, cycles, impact, route
from riftmap.history import coupling
from riftmap.model import Commit, Edge


def edge(a, b):
    return Edge(str(a), str(b), 1, "import")


class GraphTests(TestCase):
    def test_isolated(self):
        self.assertEqual(cycles([]), [])
        self.assertEqual(impact([], ["single"]), {"single": None})

    def test_multiple_sources(self):
        edges = [edge("test", "m"), edge("m", "util"), edge("test", "api")]
        self.assertEqual(route(impact(edges, ["util", "api"]), "test"), ["api", "test"])

    def test_typing_cycle(self):
        edges = [edge(1, 2), Edge("2", "1", 1, "typing")]
        self.assertEqual(cycles(edges), [])
        self.assertEqual(adjacency(edges, True)[0]["2"], {"1"})

    def test_duplicate_imports(self):
        self.assertEqual(adjacency([edge(1, 2), edge(1, 2)]), ({"1": {"2"}}, {"2": {"1"}}))

    def test_deep_graph(self):
        edges = [edge(i, i + 1) for i in range(10000)]
        self.assertEqual(len(route(impact(edges, ["10000"]), "0")), 10001)
        self.assertFalse(cycles(edges))
        self.assertEqual(len(cycles([*edges, edge(10000, 0)])[0]), 10001)

    def test_differential_against_transitive_closure(self):
        # Independent Warshall oracle. Includes diamonds, cycles, ties and disconnected nodes.
        rng = Random(1703)
        for _ in range(100):
            nodes = list(map(str, range(rng.randrange(2, 15))))
            edges = [edge(i, j) for i in nodes for j in nodes if i != j and rng.random() < 0.18]
            distances = {(i, j): (0 if i == j else 1000) for i in nodes for j in nodes}
            for e in edges:
                distances[e.source, e.target] = 1
            for k in nodes:
                for i in nodes:
                    for j in nodes:
                        distances[i, j] = min(distances[i, j], distances[i, k] + distances[k, j])
            groups = set()
            for i in nodes:
                group = tuple(
                    sorted(j for j in nodes if max(distances[i, j], distances[j, i]) < 1000)
                )
                if len(group) > 1:
                    groups.add(group)
                parents = impact(edges, [i])
                self.assertEqual(set(parents), {j for j in nodes if distances[j, i] < 1000})
                for reached in parents:
                    self.assertEqual(len(route(parents, reached)) - 1, distances[reached, i])
            self.assertEqual(cycles(edges), [list(group) for group in sorted(groups)])


class CouplingTests(TestCase):
    def test_exclude_sweeps_and_singletons(self):
        commits = [
            Commit("", "", files)
            for files in [
                ["a", "b"],
                ["a", "b", "c"],
                ["b"],
                ["a", "b"] + [str(i) for i in range(39)],
            ]
        ]
        pairs = coupling(commits)
        self.assertEqual(len(pairs), 1)
        self.assertEqual((pairs[0].count, pairs[0].strength), (2, 0.6667))

    def test_stable_pairs(self):
        self.assertEqual(
            [p.b for p in coupling([Commit("", "", ["c", "b", "a"])] * 2)], ["b", "c", "c"]
        )
