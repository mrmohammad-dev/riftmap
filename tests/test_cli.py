import io
import json
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from riftmap.cli import main, write

from .test_scanner import Project


class CommandTests(Project):
    def setUp(self):
        super().setUp()
        self.write("pkg/a.py", "x=1")
        self.write("pkg/b.py", "import pkg.a")
        self.write("test_pkg.py", "import pkg.b")
        self.page = self.root / "output" / "report.html"
        self.snap = self.root / "snap.json"

    def run_cmd(self, *args, expected=0):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = main([str(a) for a in args])
        self.assertEqual(code, expected, err.getvalue())
        return out.getvalue(), err.getvalue()

    def test_demo(self):
        self.run_cmd("demo", "-o", self.page)
        self.assertIn("atlas-payments", self.page.read_text(encoding="utf-8"))

    def test_json_and_html(self):
        self.run_cmd("scan", self.root, "--json", self.snap, "-o", self.page, "--history", 0)
        self.assertIn("test_pkg.py", self.page.read_text(encoding="utf-8"))
        self.assertEqual(len(json.loads(self.snap.read_text(encoding="utf-8"))["modules"]), 3)
        self.write("pkg/a.py", "value=2")
        out, _ = self.run_cmd("check", self.root, "--baseline", self.snap)
        self.assertIn("test: test_pkg.py", out)

    def test_new_cycle_only(self):
        self.write("pkg/a.py", "from . import b")
        out, _ = self.run_cmd("check", self.root, "--json", self.snap, expected=1)
        self.assertIn("cycle:", out)
        self.run_cmd("check", self.root, "--baseline", self.snap)

    def test_tests_only(self):
        out, _ = self.run_cmd("impact", "pkg/a.py", "--tests", "--root", self.root)
        self.assertEqual(out, "test_pkg.py\n")

    def test_paths_json(self):
        out, _ = self.run_cmd("impact", "pkg/a.py", "--json", "--root", self.root)
        self.assertEqual(json.loads(out)["test_pkg.py"], ["pkg/a.py", "pkg/b.py", "test_pkg.py"])

    def test_partial(self):
        self.write("bad.py", "(")
        _, err = self.run_cmd("check", self.root, "--strict", expected=1)
        self.assertIn("bad.py", err)
        out, err = self.run_cmd("impact", "pkg/a.py", "--root", self.root)
        self.assertIn("bad.py", err)
        self.assertIn("pkg/a.py -> pkg/b.py", out)

    def test_errors(self):
        self.run_cmd("impact", "unknown.py", "--root", self.root, expected=2)
        self.run_cmd("demo", "-o", self.root / "wrong.py", expected=2)
        self.run_cmd("check", self.root, "--json", "bad.txt", expected=2)
        self.run_cmd("scan", self.root, "--baseline", self.snap, "--json", self.snap, expected=2)

    def test_atomic_save(self):
        self.write("snap.json", "untouched")
        with patch("riftmap.cli.os.replace", side_effect=OSError()), self.assertRaises(OSError):
            write(self.snap, "updated")
        self.assertEqual(self.snap.read_text(), "untouched")

    def test_summary(self):
        md = self.root / "summary.md"
        self.run_cmd("check", self.root, "--json", self.snap)
        self.write("pkg/a.py", "import pkg.b")
        self.run_cmd("check", self.root, "--baseline", self.snap, "--markdown", md, expected=1)
        body = md.read_text(encoding="utf-8")
        self.assertIn("Suggested tests (1)", body)
        self.assertIn("New policy findings (1)", body)
        self.run_cmd("check", self.root, "--markdown", "bad.txt", expected=2)

    def test_markdown_input_is_escaped(self):
        md = self.root / "summary.md"
        self.write(".riftmap.toml", '[[deny]]\nsource="*"\ntarget="*"\nreason="<img src=x>"')
        self.run_cmd("check", self.root, "--markdown", md, expected=1)
        body = md.read_text(encoding="utf-8")
        self.assertNotIn("<img", body)
        self.assertIn("&lt;img", body)
