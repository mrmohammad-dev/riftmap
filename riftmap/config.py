"""Small, explicit configuration surface. No import hooks or executable config."""

import tomllib
from dataclasses import dataclass
from pathlib import Path

from .model import Rule


@dataclass(frozen=True)
class Config:
    roots: tuple[str, ...] = ("src", ".")
    exclude: tuple[str, ...] = ()
    deny: tuple[Rule, ...] = ()
    max_lines: int = 0


def load_config(root: Path) -> Config:
    file = root / ".riftmap.toml"
    if not file.exists():
        return Config()
    if file.is_symlink():
        raise ValueError("config must not be a symbolic link")
    with file.open("rb") as stream:
        raw = tomllib.load(stream)
    extra = set(raw) - {"roots", "exclude", "deny", "max_lines"}
    if extra:
        raise ValueError("unknown settings: " + ", ".join(sorted(extra)))

    def strings(key: str, default: tuple[str, ...] = ()) -> tuple[str, ...]:
        items = raw.get(key, list(default))
        if not isinstance(items, list) or not all(isinstance(s, str) and s for s in items):
            raise ValueError(f"{key} must be a list of non-empty strings")
        return tuple(items)

    roots = strings("roots", Config.roots)
    if not roots or any(Path(s).is_absolute() or ".." in Path(s).parts for s in roots):
        raise ValueError("roots must be relative directories inside the project")
    limit = raw.get("max_lines", 0)
    if type(limit) is not int or limit < 0:
        raise ValueError("max_lines must be a non-negative integer")
    deny = raw.get("deny", [])
    if not isinstance(deny, list):
        raise ValueError("use [[deny]] for each rule")
    rules = []
    for item in deny:
        if (
            not isinstance(item, dict)
            or not {"source", "target"} <= item.keys()
            or item.keys() - {"source", "target", "reason"}
            or any(not isinstance(s, str) or not s for s in item.values())
        ):
            raise ValueError("each deny rule needs source and target globs and optional reason")
        rules.append(Rule(item["source"], item["target"], item.get("reason", "forbidden import")))
    return Config(roots, strings("exclude"), tuple(rules), limit)
