"""Safe, bounded Markdown for GitHub pull-request summaries."""

import re
from collections import Counter
from collections.abc import Iterable
from html import escape

from .model import Report


def literal(value: str) -> str:
    # Treat Git paths and policy messages as opaque text, even when they contain markup.
    text = re.sub(r"[\x00-\x1f\x7f]", " ", value)
    return "<code>" + escape(text[:300]).replace("|", "&#124;") + "</code>"


def summary(report: Report, comparison: bool = False) -> str:
    rows = [
        "## Riftmap",
        "",
        f"{len(report.modules)} Python files, {len(report.edges)} internal imports, "
        f"{len(report.cycles)} cyclic groups and {len(report.warnings)} scan warnings.",
        "",
    ]

    def group(title: str, values: Iterable[str]) -> None:
        items = list(values)
        rows.extend([f"### {title} ({len(items)})", ""])
        rows.extend("- " + literal(item) for item in items[:25])
        if len(items) > 25:
            rows.append(f"- See the JSON snapshot for {len(items) - 25} more.")
        if not items:
            rows.append("None detected.")
        rows.append("")

    if comparison:
        group("Added or modified", report.changed)
        if report.removed:
            group("Removed", report.removed)
        group("Suggested tests", report.suggested_tests)
        rows.extend(
            [
                "Static import paths can miss runtime dependencies. Run your full suite before merging.",
                "",
            ]
        )
    group("New policy findings" if comparison else "Policy findings", report.new_issues)
    if report.warnings:
        group("Warnings", report.warnings)
    if report.commits:
        touches = Counter(p for c in report.commits for p in c.files)
        rows.extend(["### Most frequently changed", "", "| File | Commits |", "| --- | ---: |"])
        rows.extend(f"| {literal(p)} | {n} |" for p, n in touches.most_common(5))
    return "\n".join(rows).rstrip() + "\n"
