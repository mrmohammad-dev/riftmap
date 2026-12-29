"""Build a single-file Python application with only runtime files."""

import argparse
import shutil
import zipapp
from pathlib import Path
from tempfile import TemporaryDirectory


def build(path: Path) -> None:
    root = Path(__file__).resolve().parents[1]
    if path.suffix != ".pyz":
        raise ValueError("use a .pyz filename")
    with TemporaryDirectory() as work:
        source = Path(work) / "riftmap"
        source.mkdir()
        for pattern in ("*.py", "demo.json", "web/*.html", "web/*.css", "web/*.js"):
            for f in (root / "riftmap").glob(pattern):
                dest = Path(work) / f.relative_to(root)
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(f, dest)
        path.parent.mkdir(parents=True, exist_ok=True)
        zipapp.create_archive(work, target=path, main="riftmap.cli:main", compressed=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", nargs="?", type=Path, default=Path("dist/riftmap.pyz"))
    build(parser.parse_args().output)
