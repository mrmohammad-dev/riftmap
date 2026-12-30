# Design notes

## From files to a graph

```mermaid
flowchart LR
  A[Working tree] --> P[AST and module index]
  B[Git revision] --> P
  P --> G[Import graph]
  G --> S[Strongly connected components]
  G --> R[Reverse reachability]
  L[Git log] --> H[Change coupling]
  S --> J[Snapshot]
  R --> J
  H --> J
  J --> O[HTML / JSON / Markdown]
```

`syntax.py` reads source bytes so Python encoding declarations work. It resolves explicit imports against an index of discovered modules. Duplicate module names produce warnings and are omitted from lookup. `from p import x` prefers a module named `p.x` and otherwise resolves `p`. Function-local imports count conservatively. Guards using `TYPE_CHECKING` from `typing` or `typing_extensions` support direct imports, aliases and `not`. In a negated guard, the else branch is type-only. The analysis ignores self-imports.

Each recorded edge has a path, target, line number and kind. Multiple sites may link the same pair. The map collapses repeated pairs. An arrow travels from importer to imported module. Reverse traversal finds the consumers of a change.

## Algorithms and output

- Iterative Kosaraju passes find strongly connected components without recursion, including long chains. Cyclic groups contain at least two modules. The alphabetized list is membership, not a walk.
- A multi-source breadth-first search records a single shortest explanation for each affected file. Test candidates are files under `test/` or `tests/` or matching `test_*.py` or `*_test.py`. Sorted neighbors break ties. Traversal uses linear space and linear work apart from sorting. Printing all paths can be quadratic for a chain.
- `--base` resolves a local commit and reads blobs via `git cat-file --batch`. It applies the current settings to both source trees. For JSON baselines, the earlier policy decisions are preserved. Keep rules and Python versions consistent to avoid comparison noise. Findings use an exact string comparison, so expanding a cyclic group counts as a new finding.
- `--base` and `--baseline` compare SHA-256 digests of raw file bytes. Renames appear as removal plus addition. Both graphs contribute tests. A removed test itself is omitted. Working-tree changes include untracked files. A clean checkout is best in CI.
- The branch score is one plus the number of branches, boolean continuations, assertions, comprehension generators, handlers, loops and match cases. The heuristic hotspot rank is `(1 + commits) × (branch score + direct importers)`. Scores are relative to the selected history window.
- Change coupling uses unordered file pairs per commit. Commits affecting over 40 current Python paths are excluded from both the pair count and the denominator. The displayed fraction is shared commits divided by the union of commits touching either file. Two shared commits are required. JSON keeps the top 500 pairs by count then Jaccard overlap.
- The history slider shows files touched by a commit on the current graph. The histogram buckets commits in Git log order, not equal calendar intervals. Paths removed or renamed out of the current tree have no history under their old name.

## Boundaries

A scan excludes symlinks, common generated and virtual-environment directories, configured patterns and individual sources over 4 MiB. Git comparison limits distinct Python blobs to 128 MiB. The history limit is 5,000 commits. The canvas draws at most 160 modules at once, giving the focused neighborhood priority. Reachability uses the complete graph. Use the CLI or JSON for exhaustive results.

Namespace packages are supported. Implicit imports in package initialization, dynamic import strings, runtime path manipulation, alias reassignment, compound boolean guards and framework test discovery are outside this model. Cycles can be benign, especially with deferred imports. Use the Python version that understands your source syntax. Parse failures are warnings unless no readable source remains. Use `--strict` in CI.

## Embedding

```python
from pathlib import Path
from riftmap.engine import scan
from riftmap.graph import impact, route

report = scan(Path("."), limit=0)
parents = impact(report.edges, ["riftmap/graph.py"])
for file in report.modules:
    if file.test and file.path in parents:
        print(route(parents, file.path))
```

Reports require no server. HTML escapes the JSON data block and uses DOM text nodes. The browser does not request external resources. Treat snapshots and source repositories as potentially sensitive. Use ordinary build isolation for untrusted inputs. Riftmap is a review tool, not a code sandbox.
