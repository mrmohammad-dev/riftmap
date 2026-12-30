# Riftmap

Riftmap follows Python imports backwards from a changed file to the tests that depend on it. Run `riftmap impact path/to/module.py --tests` for a list of paths, or open the offline report to see why each test appears.

[Download the interactive demo](https://github.com/mrmohammad-dev/riftmap/raw/refs/heads/main/docs/demo.html) · [راهنمای فارسی](docs/fa.md) · [How it works](docs/design.md) · [Development](CONTRIBUTING.md)

![An offline report centered on ledger.py in the fictional Atlas Payments repository](docs/preview.png)

In the demo, `billing/ledger.py` has **14 downstream modules, including 5 tests**. Choose **Impact** to isolate them. In **Tests**, hover over a result to see the import path or use **Download test paths** to save the complete list. In the file finder, Enter prefers an exact filename and the arrow keys navigate results.

## Try it in a minute

Python 3.11+ with no runtime packages. Git is optional for static scans.

```sh
git clone https://github.com/mrmohammad-dev/riftmap.git
cd riftmap
python -m riftmap demo
python -m riftmap impact riftmap/graph.py --tests
```

Open `riftmap-report.html`. Run `python -m pip install .` in your virtual environment to get the `riftmap` command. To carry just one file, build `python -m tools.portable` and use `python dist/riftmap.pyz scan /path/to/project`.

## Review a real change

Run from the root of your Python project after installing Riftmap.

```sh
# Inspect uncommitted changes against the last commit
riftmap scan . --base HEAD -o map.html --json current.json
# Gate newly introduced findings against a locally available branch
riftmap check . --base origin/main --strict --markdown review.md
# Show all reverse import paths from a file, or only suggested tests
riftmap impact src/payments/ledger.py
riftmap impact src/payments/ledger.py --tests
```

Use paths relative to the project root. With a non-default directory use `riftmap impact pkg/lib.py --root /path/to/repo`. Multiple starts share a breadth-first traversal. `--typing` adds imports guarded by `TYPE_CHECKING`. Add `--json` to `impact` to print machine-readable shortest paths.

| View | What it shows |
| --- | --- |
| Map | Searchable modules, directional dependencies, inferred tests and a PNG export. Scroll to zoom, drag to pan, press `/` to search. |
| History | A commit slider, most frequently changed paths and pairs of files often edited together. |
| Review | Cyclic components, boundary and size violations, skipped files, and comparison results including suggested tests. |

### Preserve a baseline

```sh
riftmap scan . --history 0 --json before.json
# Make a change, then run
riftmap check . --baseline before.json --markdown review.md
```

`--base` reads Git objects directly, leaving your checkout untouched. `--baseline` accepts a saved JSON report from a previous scan. Both walk the old and new graphs separately so a **deleted file** can still lead to a surviving test. Comparisons include untracked Python files in the working tree. `--history` defaults to 300 non-merge commits for scans and zero for checks.

### Set architecture boundaries

Create `.riftmap.toml` in the directory being scanned. All settings are optional. [This repository](.riftmap.toml) uses the same checks.

```toml
roots = ["src", "."]
exclude = ["generated/*", "*/migrations/*"]
max_lines = 500

[[deny]]
source = "src/domain/*"
target = "src/web/*"
reason = "Domain code must stay independent of the web layer"
```

The first matching root defines the import name. Globs match complete, case-sensitive, slash-separated relative paths. A star can span directories. Set `max_lines = 0` to disable the size limit. Cyclic groups are always findings.

| Exit | Meaning |
| --- | --- |
| 0 | Report generated or policy check passed |
| 1 | `check` found a violation (only new findings during comparison), or `--strict` encountered warnings |
| 2 | Invalid arguments, input, revision or filesystem error |

### Scope and privacy

Riftmap parses Python syntax without importing the target project. The viewer has no CDN, telemetry, browser storage or server. HTML and JSON include paths, file digests, commit IDs, dates, diagnostics and the configured rules' reasons. Inspect these before sharing. Source bodies, commit messages and author identities are excluded.

The scan includes untracked and ignored Python sources except [skipped directories](riftmap/syntax.py) and configured exclusions. Dynamic imports, implicit package initialization and plugin registration can be missed. Suggested tests help prioritize local checks. Run your complete suite before merging. See [limits and scoring](docs/design.md).
