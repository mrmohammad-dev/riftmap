"""Read the Python files of a local Git commit without a checkout or extraction."""

import os
import subprocess
from fnmatch import fnmatchcase
from pathlib import Path, PurePosixPath

from .config import Config
from .syntax import LIMIT, SKIP


def _git(root: Path, args: list[str], payload: bytes = b"") -> bytes:
    try:
        return subprocess.run(
            ["git", "-C", str(root), "--no-pager", *args],
            input=payload,
            capture_output=True,
            timeout=60,
            check=True,
            env={
                **os.environ,
                "GIT_OPTIONAL_LOCKS": "0",
                "GIT_NO_LAZY_FETCH": "1",
                "GIT_NO_REPLACE_OBJECTS": "1",
            },
        ).stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(
            f"Git {args[0]} failed. Check the repository and fetch the base revision."
        ) from error


def snapshot(root: Path, ref: str, config: Config, warnings: list[str]) -> dict[str, bytes]:
    commit = (
        _git(root, ["rev-parse", "--verify", "--end-of-options", ref + "^{commit}"])
        .strip()
        .decode("ascii")
    )
    entries = _git(root, ["ls-tree", "-rlz", commit, "--", "."])
    objects: dict[bytes, list[str]] = {}
    total = 0
    for line in entries.split(b"\0"):
        if not line:
            continue
        meta, name = line.split(b"\t", 1)
        mode, _, oid, size = meta.split()
        if mode not in (b"100644", b"100755") or not name.endswith(b".py"):
            continue
        path = os.fsdecode(name)
        if SKIP.intersection(PurePosixPath(path).parts[:-1]) or any(
            fnmatchcase(path, g) for g in config.exclude
        ):
            continue
        if int(size) > LIMIT:
            warnings.append(f"{path}: skipped (>4 MiB)")
            continue
        if oid not in objects:
            total += int(size)
        if total > 128 * 1024 * 1024:
            raise ValueError("Base revision exceeds 128 MiB of Python. Limit paths using exclude.")
        objects.setdefault(oid, []).append(path)
    sources: dict[str, bytes] = {}
    if not objects:
        return sources
    raw = _git(root, ["cat-file", "--batch"], b"".join(oid + b"\n" for oid in objects))
    cursor = 0
    for oid, paths in objects.items():
        end = raw.index(b"\n", cursor)
        actual, kind, length = raw[cursor:end].split()
        if actual != oid or kind != b"blob":
            raise ValueError("Git returned an unexpected object")
        cursor = end + 1
        content = raw[cursor : cursor + int(length)]
        cursor += int(length) + 1
        for path in paths:
            sources[path] = content
    return sources
