# Development

Start at the repository root with Python 3.11 or newer. The test suite uses real temporary Git repositories and skips the Git tests if the executable is absent.

```sh
python -m unittest discover -v
python -m riftmap check . --strict
python -m tools.portable
```

Optional development checks in a fresh virtual environment

```sh
python -m pip install ruff mypy coverage playwright
python -m playwright install chromium
ruff check .
ruff format --check .
python -m mypy
python -m coverage run -m unittest
python -m coverage report --fail-under=90
python -m tools.browser
```

Set `CHROMIUM_PATH` to use an installed Chromium. The browser suite renders the report from memory, checks mobile layouts, download buttons, keyboard controls, navigation, malicious project names and network isolation.

Regenerate the fictional fixture, offline demo and screenshot after changing the example or the interface.

```sh
python -m tools.demo
python -m riftmap demo -o docs/demo.html
python -m tools.browser --screen docs/preview.png
```

Keep the runtime dependency-free. For graph changes add a small fixture and a regression test. Avoid real private snapshots, paths or commit metadata in pull requests.
