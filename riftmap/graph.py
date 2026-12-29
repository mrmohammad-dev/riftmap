"""Deterministic graph algorithms. All traversals use explicit queues or stacks."""

from collections import defaultdict, deque
from collections.abc import Iterable, Iterator
from fnmatch import fnmatchcase

from .config import Config
from .model import Edge, Module

Graph = dict[str, set[str]]


def adjacency(edges: Iterable[Edge], include_typing: bool = False) -> tuple[Graph, Graph]:
    forward: Graph = defaultdict(set)
    reverse: Graph = defaultdict(set)
    for edge in edges:
        if include_typing or edge.kind != "typing":
            forward[edge.source].add(edge.target)
            reverse[edge.target].add(edge.source)
    return dict(forward), dict(reverse)


def cycles(edges: Iterable[Edge]) -> list[list[str]]:
    """Kosaraju SCCs. Report each cyclic component once, in stable order."""
    fwd, rev = adjacency(edges)
    seen: set[str] = set()
    order = []
    for start in sorted(fwd):
        if start in seen:
            continue
        seen.add(start)
        stack: list[tuple[str, Iterator[str]]] = [(start, iter(fwd[start]))]
        while stack:
            node, children = stack[-1]
            child = next(children, None)
            if child is None:
                order.append(node)
                stack.pop()
            elif child not in seen:
                seen.add(child)
                stack.append((child, iter(fwd.get(child, ()))))
    seen.clear()
    result = []
    for start in reversed(order):
        if start in seen:
            continue
        component = []
        todo = [start]
        seen.add(start)
        while todo:
            node = todo.pop()
            component.append(node)
            for parent in rev.get(node, ()):
                if parent not in seen:
                    todo.append(parent)
                    seen.add(parent)
        if len(component) > 1:
            result.append(sorted(component))
    return sorted(result)


def impact(
    edges: Iterable[Edge], paths: Iterable[str], include_typing: bool = False
) -> dict[str, str | None]:
    """Shortest reverse paths stored as a parent map. Keys include the starting files."""
    _, reverse = adjacency(edges, include_typing)
    queue = deque(sorted(set(paths)))
    parents: dict[str, str | None] = dict.fromkeys(queue)
    while queue:
        path = queue.popleft()
        for neighbor in sorted(reverse.get(path, ())):
            if neighbor not in parents:
                parents[neighbor] = path
                queue.append(neighbor)
    return parents


def route(parents: dict[str, str | None], target: str) -> list[str]:
    path = []
    node: str | None = target
    while node is not None:
        path.append(node)
        node = parents[node]
    return path[::-1]


def violations(
    modules: list[Module], edges: list[Edge], components: list[list[str]], config: Config
) -> list[str]:
    issues = {"cycle: " + ", ".join(group) for group in components}
    if config.max_lines:
        for module in modules:
            if module.lines > config.max_lines:
                issues.add(f"size: {module.path} exceeds {config.max_lines} lines")
    for e in edges:
        for rule in config.deny:
            if (
                e.kind != "typing"
                and fnmatchcase(e.source, rule.source)
                and fnmatchcase(e.target, rule.target)
            ):
                issues.add(f"boundary: {e.source} -> {e.target} ({rule.reason})")
    return sorted(issues)
