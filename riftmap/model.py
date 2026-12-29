"""Stable JSON wire format shared by the CLI and the offline viewer."""

from dataclasses import dataclass, field
from typing import Literal


@dataclass(frozen=True, slots=True)
class Module:
    path: str
    name: str
    group: str
    lines: int
    complexity: int
    functions: int
    test: bool
    digest: str


@dataclass(frozen=True, order=True, slots=True)
class Edge:
    source: str
    target: str
    line: int
    kind: Literal["import", "local", "typing"]


@dataclass(frozen=True, slots=True)
class Commit:
    oid: str
    day: str
    files: list[str]


@dataclass(frozen=True, slots=True)
class Pair:
    a: str
    b: str
    count: int
    strength: float


@dataclass(frozen=True, slots=True)
class Rule:
    source: str
    target: str
    reason: str


@dataclass
class Report:
    project: str
    modules: list[Module]
    edges: list[Edge]
    commits: list[Commit]
    cycles: list[list[str]]
    pairs: list[Pair]
    violations: list[str]
    warnings: list[str]
    changed: list[str] = field(default_factory=list)
    removed: list[str] = field(default_factory=list)
    new_issues: list[str] = field(default_factory=list)
    suggested_tests: list[str] = field(default_factory=list)
    schema: int = 1
