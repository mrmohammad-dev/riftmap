"""Command-line entrypoint. Exit 1 for policy failures and 2 for usage or I/O errors."""

import argparse
import json
import os
import sys
import tempfile
from importlib.resources import files
from pathlib import Path

from . import __version__
from .engine import html, scan, serialize
from .graph import impact, route
from .model import Report
from .review import summary


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as f:
        temp = Path(f.name)
        try:
            f.write(text)
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="riftmap", description="Map the impact of Python changes, locally."
    )
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)
    for command, help_text in [
        ("scan", "Build an interactive HTML report"),
        ("check", "Gate changes against architecture rules"),
        ("impact", "Trace reverse imports and suggest affected tests"),
        ("demo", "Build a self-contained example report"),
    ]:
        s = sub.add_parser(command, help=help_text)
        if command in {"demo", "scan"}:
            s.add_argument("-o", "--output", type=Path, default=Path("riftmap-report.html"))
        if command == "demo":
            continue
        if command == "impact":
            s.add_argument("paths", nargs="+", help="Python files relative to the project root")
            s.add_argument("--root", type=Path, default=Path("."))
            s.add_argument("--typing", action="store_true", help="Include TYPE_CHECKING edges")
            s.add_argument("--tests", action="store_true", help="Only list impacted test paths")
            s.add_argument("--json", action="store_true")
        else:
            s.add_argument("root", nargs="?", type=Path, default=Path("."))
            comparison = s.add_mutually_exclusive_group()
            comparison.add_argument("--baseline", type=Path, help="Previous scan JSON")
            comparison.add_argument("--base", help="Compare against a Git commit without checkout")
            s.add_argument("--json", metavar="FILE", type=Path, help="Write a reusable snapshot")
            s.add_argument(
                "--markdown", metavar="FILE", type=Path, help="Write a pull-request summary"
            )
            s.add_argument(
                "--history",
                type=int,
                default=300 if command == "scan" else 0,
                help="Max non-merge commits to inspect (0 disables Git)",
            )
            s.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    return p


def show_impact(report: Report, args: argparse.Namespace) -> int:
    modules = {m.path: m for m in report.modules}
    paths = {Path(p).as_posix() for p in args.paths}
    unknown = paths - modules.keys()
    if unknown:
        raise ValueError("Unknown paths: " + ", ".join(sorted(unknown)))
    parents = impact(report.edges, paths, args.typing)
    for warning in report.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    visible = sorted(p for p in parents if not args.tests or modules[p].test)
    if args.json:
        print(json.dumps({p: route(parents, p) for p in visible}))
    else:
        for p in visible:
            print(p if args.tests else " -> ".join(route(parents, p)))
    return 0


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.cmd in {"demo", "scan"} and args.output.suffix.lower() not in {".htm", ".html"}:
            raise ValueError("Use an .html path for reports")
        if args.cmd == "demo":
            payload = files("riftmap").joinpath("demo.json").read_text(encoding="utf-8")
            write(args.output, html(payload))
            print(f"Demo: {args.output}")
            return 0
        if args.cmd == "impact":
            return show_impact(scan(args.root, 0), args)
        if args.json and args.json.suffix.lower() != ".json":
            raise ValueError("Snapshot requires a .json filename")
        if args.markdown and args.markdown.suffix.lower() != ".md":
            raise ValueError("Markdown requires a .md filename")
        if args.json and args.baseline and args.json.resolve() == args.baseline.resolve():
            raise ValueError("Use different paths for the baseline and snapshot")
        report = scan(args.root, args.history, args.baseline, base=args.base)
        payload = serialize(report)
        if args.markdown:
            write(
                args.markdown, summary(report, args.base is not None or args.baseline is not None)
            )
        if args.json:
            write(args.json, payload + "\n")
        if args.cmd == "scan":
            write(args.output, html(payload))
            print(f"Report: {args.output}")
        print(
            f"{len(report.modules)} files | {len(report.edges)} imports | "
            f"{len(report.cycles)} cyclic groups | {len(report.new_issues)} policy findings"
        )
        if args.base is not None or args.baseline:
            print(
                f"{len(report.changed)} added or modified | {len(report.removed)} removed | {len(report.suggested_tests)} suggested tests"
            )
            for path in report.suggested_tests:
                print(f"test: {path}")
        for warning in report.warnings:
            print(f"warning: {warning}", file=sys.stderr)
        if args.cmd == "check":
            for issue in report.new_issues:
                print(issue)
        return int(
            (args.cmd == "check" and bool(report.new_issues))
            or (args.strict and bool(report.warnings))
        )
    except (OSError, ValueError) as err:
        print(f"riftmap: {err}", file=sys.stderr)
        return 2
