import json
import subprocess
import sys
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from riftmap.engine import scan, serialize
from riftmap.model import Commit
from riftmap.review import summary
from tools.demo import build as demo
from tools.portable import build


class DeliverableTests(TestCase):
    def test_demo_matches_generator(self):
        path = Path(__file__).resolve().parents[1] / "riftmap" / "demo.json"
        self.assertEqual(demo(), path.read_text(encoding="utf-8"))

    def test_portable_app(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "riftmap.pyz"
            build(path)
            with zipfile.ZipFile(path) as archive:
                self.assertIn("riftmap/web/app.js", archive.namelist())
                self.assertNotIn("tests/test_cli.py", archive.namelist())
                self.assertIsNone(archive.testzip())
            subprocess.run(
                [sys.executable, "-I", str(path), "demo"], cwd=temp, check=True, capture_output=True
            )
            self.assertIn(
                "atlas-payments", (path.parent / "riftmap-report.html").read_text(encoding="utf-8")
            )

    def test_bounded_summary(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            (root / "app.py").touch()
            report = scan(root, 0)
            report.warnings = ["a"] * 35
            report.removed = ["old.py"]
            report.commits = [Commit("a", "2026-03-01", ["app.py"])]
            md = summary(report, True)
            for s in ["10 more", "Removed", "app.py", "None detected", "old.py"]:
                self.assertIn(s, md)

    def test_inconsistent_baseline(self):
        with TemporaryDirectory() as d:
            root = Path(d)
            (root / "app.py").touch()
            baseline = root / "base.json"
            payload = json.loads(serialize(scan(root, 0)))
            payload["edges"] = [dict(source="app.py", target="missing", kind="import", line=1)]
            baseline.write_text(json.dumps(payload), encoding="utf-8")
            with self.assertRaises(ValueError):
                scan(root, 0, baseline)
            with self.assertRaises(ValueError):
                scan(root, 0, baseline, base="HEAD")
