import os
import shutil
import subprocess
from unittest import skipUnless

from riftmap.engine import scan, serialize
from riftmap.history import history

from .test_scanner import Project


@skipUnless(shutil.which("git"), "requires Git")
class GitTests(Project):
    def setUp(self):
        super().setUp()
        self.git("init", "-q")
        self.git("config", "user.name", "Test Author")
        self.git("config", "user.email", "example@invalid.test")
        self.git("config", "commit.gpgsign", "false")
        self.git("config", "core.autocrlf", "false")

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.root), *args])

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "test message not exported")

    def test_limit_paths_and_privacy(self):
        self.write("sub/نام فایل.py", "print(1)")
        self.write("secret.py", "print(1)")
        self.commit()
        self.write("sub/a b.py", "print(1)")
        self.commit()
        result = scan(self.root / "sub", 2)
        self.assertEqual([c.files for c in result.commits], [["a b.py"], ["نام فایل.py"]])
        self.assertEqual(len(scan(self.root / "sub", 1).commits), 1)
        self.assertNotIn("Test Author", serialize(result))
        self.assertNotIn("test message", serialize(result))
        self.assertFalse(result.warnings)

    @skipUnless(os.name == "posix", "newline in filename")
    def test_unusual_path(self):
        self.write("a\nb.py")
        self.write("c.py")
        self.commit()
        self.assertEqual(scan(self.root).commits[0].files, ["a\nb.py", "c.py"])

    def test_deleted_dependency(self):
        self.write("proj/test_run.py", "import run")
        self.write("proj/run.py", "import old")
        old = self.write("proj/old.py", "x=1")
        self.commit()
        previous = serialize(scan(self.root / "proj", 0))
        old.unlink()
        self.write("proj/empty.py")
        changes = self.git("status", "--porcelain")
        a = scan(self.root / "proj", 0, base="HEAD")
        b = scan(self.root / "proj", 0, self.write("proj/last.json", previous))
        self.assertEqual(a.removed, ["old.py"])
        self.assertEqual(a.changed, ["empty.py"])
        self.assertEqual(a.suggested_tests, ["test_run.py"])
        self.assertEqual(a, b)
        self.assertIn(
            changes, self.git("status", "--porcelain").replace(b"?? proj/last.json\n", b"")
        )

    def test_cycle_gate(self):
        self.write("lib.py", "import other")
        self.write("other.py")
        self.commit()
        self.write("other.py", "import lib")
        self.assertEqual(len(scan(self.root, 0, base="HEAD").new_issues), 1)
        self.commit()
        self.assertEqual(len(scan(self.root, 0, base="HEAD").new_issues), 0)

    def test_new_python_project(self):
        self.write("readme.txt")
        self.commit()
        self.write("new.py")
        self.assertEqual(scan(self.root, 0, base="HEAD").changed, ["new.py"])

    def test_bad_revision(self):
        self.write("a.py")
        with self.assertRaises(ValueError):
            scan(self.root, 0, base="--not-a-ref")

    def test_empty_history(self):
        warnings = []
        self.assertEqual(history(self.root, {"a.py"}, 4, warnings), [])
        self.assertEqual(len(warnings), 1)

    def test_non_python_commits(self):
        self.write("ok.py")
        self.commit()
        self.write("docs.md")
        self.commit()
        self.assertEqual(len(scan(self.root).commits), 1)

    def test_repeatable(self):
        self.write("pkg/a.py")
        self.write("pkg/b.py")
        self.write("pkg/c.py")
        self.commit()
        self.assertEqual(scan(self.root, 0, base="HEAD").changed, [])
        report = scan(self.root, 0, base="HEAD")
        self.assertEqual(serialize(report), serialize(scan(self.root, 0, base="HEAD")))
