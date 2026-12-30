"""Read source as bytes and inspect its syntax without importing the project."""

import ast
import hashlib
import os
from collections import defaultdict
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath
from typing import Literal

from .config import Config
from .model import Edge, Module

SKIP = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    ".tox",
    ".nox",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
    ".mypy_cache",
    ".ruff_cache",
    ".pytest_cache",
    "site-packages",
    ".eggs",
    ".riftmap",
}
LIMIT = 4 * 1024 * 1024
Kind = Literal["import", "typing", "local"]


def discover(root: Path, config: Config, warnings: list[str]) -> list[str]:
    collected = []

    def onerror(exc: OSError) -> None:
        warnings.append(f"Cannot read directory: {Path(exc.filename).relative_to(root)}")

    for base, dirs, files in os.walk(root, onerror=onerror):
        folder = Path(base)
        dirs[:] = sorted(
            d
            for d in dirs
            if d not in SKIP
            and not (folder / d).is_symlink()
            and not (folder / d / "pyvenv.cfg").exists()
        )
        for name in files:
            p = folder / name
            if not name.endswith(".py") or p.is_symlink() or not p.is_file():
                continue
            path = p.relative_to(root).as_posix()
            if not any(fnmatchcase(path, pat) for pat in config.exclude):
                collected.append(path)
    return sorted(collected)


def module_name(path: str, roots: tuple[str, ...]) -> str:
    file = PurePosixPath(path)
    for root in roots:
        if file.is_relative_to(root):
            file = file.relative_to(root)
            break
    parts = file.with_suffix("").parts
    if parts and parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts)


class Imports(ast.NodeVisitor):
    """Classify syntactic dependencies while keeping source line numbers."""

    def __init__(self, path: str, name: str, lookup: dict[str, str]):
        self.path = path
        self.package = name if path.endswith("/__init__.py") else name.rpartition(".")[0]
        self.lookup = lookup
        self.edges: set[Edge] = set()
        self.kind: Kind = "import"
        self.typing_modules = {"typing", "typing_extensions"}
        self.guards = {"TYPE_CHECKING"}

    def link(self, name: str, line: int) -> bool:
        if name not in self.lookup:
            return False
        target = self.lookup[name]
        if target != self.path:
            self.edges.add(Edge(self.path, target, line, self.kind))
        return True

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            if alias.name in {"typing", "typing_extensions"} and alias.asname:
                self.typing_modules.add(alias.asname)
            self.link(alias.name, node.lineno)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        base = node.module or ""
        if node.level:
            parts = self.package.split(".") if self.package else []
            if node.level > len(parts):
                return
            base = ".".join(parts[: len(parts) - node.level + 1] + ([base] if base else []))
        for alias in node.names:
            if (
                not node.level
                and base in {"typing", "typing_extensions"}
                and alias.name == "TYPE_CHECKING"
            ):
                self.guards.add(alias.asname or alias.name)
            if not self.link(f"{base}.{alias.name}", node.lineno):
                self.link(base, node.lineno)

    def visit_If(self, node: ast.If) -> None:
        guard = node.test
        inverted = False
        while isinstance(guard, ast.UnaryOp) and isinstance(guard.op, ast.Not):
            guard = guard.operand
            inverted = not inverted
        if not (
            (isinstance(guard, ast.Name) and guard.id in self.guards)
            or (
                isinstance(guard, ast.Attribute)
                and guard.attr == "TYPE_CHECKING"
                and isinstance(guard.value, ast.Name)
                and guard.value.id in self.typing_modules
            )
        ):
            self.generic_visit(node)
            return
        previous = self.kind
        for branch, only_types in ((node.body, not inverted), (node.orelse, inverted)):
            self.kind = "typing" if only_types else previous
            for child in branch:
                self.visit(child)
        self.kind = previous

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        previous = self.kind
        modules, guards = self.typing_modules.copy(), self.guards.copy()
        if previous != "typing":
            self.kind = "local"
        self.generic_visit(node)
        self.typing_modules, self.guards = modules, guards
        self.kind = previous

    visit_AsyncFunctionDef = visit_FunctionDef


def metrics(tree: ast.AST) -> tuple[int, int]:
    """Count functions and approximate branch points, including boolean chains."""
    functions = branches = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            functions += 1
        elif isinstance(
            node,
            ast.If
            | ast.IfExp
            | ast.For
            | ast.AsyncFor
            | ast.While
            | ast.ExceptHandler
            | ast.comprehension
            | ast.match_case
            | ast.Assert,
        ):
            branches += 1
        elif isinstance(node, ast.BoolOp):
            branches += len(node.values) - 1
    return functions, branches + 1


def analyze(
    root: Path, config: Config, warnings: list[str], sources: dict[str, bytes] | None = None
) -> tuple[list[Module], list[Edge]]:
    paths = discover(root, config, warnings) if sources is None else sorted(sources)
    names = {path: module_name(path, config.roots) for path in paths}
    by_name: dict[str, list[str]] = defaultdict(list)
    for path, name in names.items():
        if name:
            by_name[name].append(path)
    lookup = {name: items[0] for name, items in by_name.items() if len(items) == 1}
    for name in sorted(by_name.keys() - lookup.keys()):
        warnings.append(f"Ambiguous import {name}: {', '.join(by_name[name])}")
    modules: list[Module] = []
    edges: list[Edge] = []
    for path, name in names.items():
        file = root / path
        try:
            if sources is None:
                with file.open("rb") as stream:
                    raw = stream.read(LIMIT + 1)
            else:
                raw = sources[path]
            if len(raw) > LIMIT:
                warnings.append(f"{path}: skipped (>4 MiB)")
                continue
            tree = ast.parse(raw, filename=path)
            scanner = Imports(path, name, lookup)
            scanner.visit(tree)
            functions, complexity = metrics(tree)
        except (SyntaxError, ValueError, RecursionError, OSError, LookupError) as exc:
            message = (
                f"line {exc.lineno}: {exc.msg}"
                if isinstance(exc, SyntaxError)
                else type(exc).__name__
            )
            warnings.append(f"{path}: {message}")
            continue
        test = (
            file.name.startswith("test_")
            or file.name.endswith("_test.py")
            or bool(set(PurePosixPath(path).parts[:-1]) & {"tests", "test"})
        )
        group = "tests" if test else (name.rpartition(".")[0] or "(root)")
        modules.append(
            Module(
                path,
                name or path,
                group,
                len(raw.splitlines()),
                complexity,
                functions,
                test,
                hashlib.sha256(raw).hexdigest(),
            )
        )
        edges.extend(scanner.edges)
    valid = {m.path for m in modules}
    return modules, sorted(e for e in edges if e.target in valid)
