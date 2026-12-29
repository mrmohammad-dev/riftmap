"""Git metadata only. Excludes messages, author identities, diffs and file contents."""

import os
import subprocess
from collections import Counter
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path

from .model import Commit, Pair

PAIR_LIMIT = 40


def history(root: Path, paths: set[str], limit: int, warnings: list[str]) -> list[Commit]:
    if not limit:
        return []
    # An empty NUL field before a commit ID is unambiguous even for multiline filenames.
    cmd = [
        "git",
        "-C",
        str(root),
        "--no-pager",
        "log",
        "--no-show-signature",
        "--no-renames",
        "--no-merges",
        "--no-color",
        "--relative",
        "-z",
        f"-n{limit}",
        "--format=%x00%H%x00%ct",
        "--name-only",
        "--",
        ".",
    ]
    try:
        log = subprocess.run(
            cmd,
            capture_output=True,
            check=True,
            timeout=30,
            env={**os.environ, "GIT_OPTIONAL_LOCKS": "0", "GIT_NO_LAZY_FETCH": "1"},
        )
    except (OSError, subprocess.SubprocessError):
        warnings.append("Git history unavailable. Showing static analysis only.")
        return []
    commits = []
    for block in log.stdout.lstrip(b"\0").split(b"\0\0"):
        if not block:
            continue
        try:
            oid, timestamp, names = block.split(b"\0", 2)
            files = sorted({os.fsdecode(p) for p in names.removeprefix(b"\n").split(b"\0")} & paths)
            if files:
                day = datetime.fromtimestamp(int(timestamp), UTC).date().isoformat()
                commits.append(Commit(oid.decode("ascii")[:12], day, files))
        except (ValueError, OverflowError, OSError):
            warnings.append("Skipped malformed Git log record")
    return commits


def coupling(commits: list[Commit]) -> list[Pair]:
    """Jaccard overlap across commits, excluding broad sweeps and one-off coincidences."""
    touches: Counter[str] = Counter()
    overlaps: Counter[tuple[str, str]] = Counter()
    for commit in commits:
        if len(commit.files) <= PAIR_LIMIT:
            touches.update(commit.files)
            overlaps.update(combinations(sorted(commit.files), 2))
    pairs = [
        Pair(a, b, n, round(n / (touches[a] + touches[b] - n), 4))
        for (a, b), n in overlaps.items()
        if n >= 2
    ]
    return sorted(pairs, key=lambda p: (-p.count, -p.strength, p.a, p.b))[:500]
