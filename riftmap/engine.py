"""Public scanning, baseline comparison and serialization API."""

import json
from dataclasses import asdict
from importlib.resources import files
from pathlib import Path

from .config import load_config
from .graph import cycles, impact, violations
from .history import coupling, history
from .model import Edge, Report
from .revision import snapshot
from .syntax import analyze


def scan(
    root: Path, limit: int = 300, baseline: Path | None = None, *, base: str | None = None
) -> Report:
    if base is not None and baseline:
        raise ValueError("Pick one comparison source")
    root = root.resolve()
    if not root.is_dir():
        raise ValueError(f"{root} is not a directory")
    if not 0 <= limit <= 5000:
        raise ValueError("history must be between 0 and 5000")
    config = load_config(root)
    warnings: list[str] = []
    modules, edges = analyze(root, config, warnings)
    if not modules:
        raise ValueError("No readable Python modules. " + " ".join(warnings[:2]))
    fileset = {m.path: m.digest for m in modules}
    commits = history(root, set(fileset), limit, warnings)
    components = cycles(edges)
    issues = violations(modules, edges, components, config)
    report = Report(
        root.name or "project",
        modules,
        edges,
        commits,
        components,
        coupling(commits),
        issues,
        sorted(warnings),
        new_issues=list(issues),
    )
    if base is not None:
        previous_warnings: list[str] = []
        sources = snapshot(root, base, config, previous_warnings)
        previous, old_edges = analyze(root, config, previous_warnings, sources)
        digests = {m.path: m.digest for m in previous}
        old_issues = violations(previous, old_edges, cycles(old_edges), config)
        report.warnings.extend("Base: " + s for s in previous_warnings)
    elif baseline:
        try:
            old = json.loads(baseline.read_text(encoding="utf-8"))
            if old["schema"] != 1 or not isinstance(old["violations"], list):
                raise ValueError
            digests = {m["path"]: m["digest"] for m in old["modules"]}
            if not all(
                isinstance(s, str) for s in [*digests, *digests.values(), *old["violations"]]
            ):
                raise ValueError
            old_issues = old["violations"]
            old_edges = [Edge(**e) for e in old["edges"]]
            if any(e.source not in digests or e.target not in digests for e in old_edges):
                raise ValueError
        except (KeyError, ValueError, TypeError) as err:
            raise ValueError("Expected a Riftmap schema 1 JSON baseline") from err
    else:
        return report
    report.changed = sorted(p for p, d in fileset.items() if digests.get(p) != d)
    report.removed = sorted(digests.keys() - fileset.keys())
    report.new_issues = sorted(set(issues) - set(old_issues))
    # Deleted dependencies no longer have incoming edges on the new graph.
    # Walk both graphs independently to avoid stitching impossible paths together.
    prior = impact(old_edges, report.changed + report.removed)
    current = impact(edges, report.changed)
    report.suggested_tests = sorted(
        m.path for m in modules if m.test and (m.path in prior or m.path in current)
    )
    return report


def serialize(report: Report) -> str:
    return json.dumps(asdict(report), ensure_ascii=True, allow_nan=False, separators=(",", ":"))


def html(payload: str) -> str:
    """Embed ASCII JSON in an inert data block. User strings never become markup."""
    web = files("riftmap").joinpath("web")
    template = web.joinpath("index.html").read_text(encoding="utf-8")
    safe = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return (
        template.replace("/*CSS*/", web.joinpath("style.css").read_text(encoding="utf-8"))
        .replace("/*SCRIPT*/", web.joinpath("app.js").read_text(encoding="utf-8"))
        .replace("/*DATA*/", safe)
    )
