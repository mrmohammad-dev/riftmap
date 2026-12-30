import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from riftmap.config import load_config
from riftmap.engine import html, scan, serialize
from riftmap.syntax import LIMIT, module_name


class Project(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def write(self, path, code=""):
        f = self.root / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(code.encode())
        return f

    def analyze(self):
        return scan(self.root, 0)


class ScannerTests(Project):
    def test_inverted_and_aliased_type_guards(self):
        self.write(
            "api.py",
            "import typing as t\nfrom typing import TYPE_CHECKING as TC\n"
            "if not t.TYPE_CHECKING:\n import runtime\nelse:\n import models\n"
            "def run():\n if TC:\n  import schema\n else:\n  import impl\n"
            "if TC:\n if not TC:\n  import nested",
        )
        for name in ("runtime", "models", "schema", "impl", "nested"):
            self.write(name + ".py")
        self.assertEqual(
            {e.target: e.kind for e in self.analyze().edges},
            {
                "runtime.py": "import",
                "models.py": "typing",
                "schema.py": "typing",
                "impl.py": "local",
                "nested.py": "typing",
            },
        )

    def test_unrelated_type_checking_attribute_is_runtime(self):
        self.write("config.py")
        self.write("api.py", "if settings.TYPE_CHECKING:\n import config")
        self.assertEqual(self.analyze().edges[0].kind, "import")

    def test_function_local_alias_does_not_change_other_scopes(self):
        self.write(
            "worker.py",
            "def f():\n from typing import TYPE_CHECKING as DEBUG\n"
            " if DEBUG:\n  import schema\nif DEBUG:\n import runtime",
        )
        self.write("runtime.py")
        self.write("schema.py")
        self.assertEqual(
            {e.target: e.kind for e in self.analyze().edges},
            {"schema.py": "typing", "runtime.py": "import"},
        )

    def test_module_names(self):
        self.assertEqual(module_name("src/p/__init__.py", ("src",)), "p")
        self.assertEqual(module_name("p/no_init.py", ("src",)), "p.no_init")
        self.assertEqual(module_name("__init__.py", (".",)), "")

    def test_import_kinds(self):
        self.write(
            "src/p/api/route.py",
            "from .. import data\nasync def f():\n import p.util as dep\nif TYPE_CHECKING:\n import p.models\nelse:\n from .helpers import f",
        )
        for p in ["data", "util", "models", "api/helpers"]:
            self.write("src/p/" + p + ".py")
        edges = self.analyze().edges
        self.assertEqual(
            {(e.target, e.line, e.kind) for e in edges},
            {
                ("src/p/data.py", 1, "import"),
                ("src/p/util.py", 3, "local"),
                ("src/p/models.py", 5, "typing"),
                ("src/p/api/helpers.py", 7, "import"),
            },
        )

    def test_initializer(self):
        self.write("app/__init__.py", "from . import api")
        self.write("app/api.py", "from ..unknown import deps\nimport app.api")
        self.write("main.py", "from app import api, exported")
        self.assertEqual(len(self.analyze().edges), 3)

    def test_no_execution(self):
        flag = self.root / "should-not-exist"
        self.write("bad.py", f"open({str(flag)!r},'w')\nraise RuntimeError")
        self.analyze()
        self.assertFalse(flag.exists())

    def test_ignore(self):
        self.write("ok.py")
        for p in [
            "build/bad.py",
            ".venv/mod.py",
            "node_modules/app.py",
            "env/stuff.py",
            "env/pyvenv.cfg",
            "generated/a.py",
        ]:
            self.write(p)
        self.write(".riftmap.toml", 'exclude=["generated/*.py"]')
        self.assertEqual([m.path for m in self.analyze().modules], ["ok.py"])

    def test_links(self):
        path = self.write("ok.py")
        try:
            (self.root / "link.py").symlink_to(path)
            (self.root / "recursive").symlink_to(self.root, target_is_directory=True)
        except OSError:
            self.skipTest("symlink permission not available")
        self.assertEqual(len(self.analyze().modules), 1)
        (self.root / ".riftmap.toml").symlink_to(path)
        with self.assertRaises(ValueError):
            self.analyze()

    def test_parse_error_and_size_limit(self):
        self.write("a.py", "import broken\nimport big")
        self.write("broken.py", "def f(")
        self.write("big.py", " " * (LIMIT + 1))
        report = self.analyze()
        self.assertEqual(len(report.warnings), 2)
        self.assertFalse(report.edges)

    def test_ambiguous_names(self):
        self.write("a.py", "import b")
        self.write("b.py")
        self.write("src/b.py")
        result = self.analyze()
        self.assertIn("Ambiguous", result.warnings[0])
        self.assertFalse(result.edges)

    def test_encodings_and_tests(self):
        self.write("tests/نمونه.py").write_bytes(b"# coding: latin-1\nmsg='caf\xe9'\n")
        self.assertTrue(self.analyze().modules[0].test)

    def test_rules(self):
        self.write("core.py", "import web\nif x and y: pass")
        self.write("web.py", "if typing.TYPE_CHECKING:\n import core")
        self.write(
            ".riftmap.toml",
            'max_lines=1\n[[deny]]\nsource="core*"\ntarget="web.py"\nreason="forbidden"',
        )
        report = self.analyze()
        self.assertEqual(len(report.violations), 3)
        self.assertEqual(report.modules[0].complexity, 3)
        self.assertFalse(report.cycles)

    def test_bad_configs(self):
        for text in [
            'roots=["../"]',
            "max_lines=-1",
            "max_lines=false",
            'exclude="x"',
            "unknown=1",
            'deny="*"',
            '[[deny]]\nsource="x"',
            "roots=[]",
            '[[deny]]\nsource="x"\ntarget=0',
        ]:
            self.write(".riftmap.toml", text)
            with self.subTest(text=text), self.assertRaises(ValueError):
                load_config(self.root)

    def test_bad_scan(self):
        for path, limit in [
            (self.root, 0),
            (self.root / "missing", 4),
            (self.root, -1),
            (self.root, 5001),
        ]:
            with self.assertRaises(ValueError):
                scan(path, limit)

    def test_escaped_report(self):
        self.write("one.py")
        report = self.analyze()
        report.project = "</script><img src=x onerror=alert(1)>"
        page = html(serialize(report))
        self.assertNotIn(report.project, page)
        self.assertIn(r"\u003c/script", page)
        self.assertNotIn("/*DATA*/", page)
        self.assertNotIn("/*SCRIPT*/", page)

    def test_snapshot(self):
        self.write("user.py", "import dep")
        self.write("dep.py", "import user")
        before = self.write("previous.json", serialize(self.analyze()))
        self.write("test_new.py", "import user")
        report = scan(self.root, 0, before)
        self.assertFalse(report.new_issues)
        self.assertEqual(report.suggested_tests, ["test_new.py"])
        self.assertEqual(report.changed, ["test_new.py"])
        self.assertEqual(json.loads(serialize(report))["schema"], 1)

    def test_invalid_snapshots(self):
        self.write("x.py")
        for text in [
            "{}",
            "no",
            "[]",
            '{"schema":2,"violations":[]}',
            '{"schema":1,"modules":[],"violations":[0]}',
            '{"schema":1,"modules":[],"violations":[],"edges":[{}]}',
        ]:
            with self.assertRaises(ValueError):
                scan(self.root, 0, self.write("old.json", text))

    def test_custom_source_root(self):
        self.write(".riftmap.toml", 'roots=["lib"]')
        self.write("lib/example.py")
        self.write("api.py", "from example import tool")
        self.assertEqual(self.analyze().edges[0].target, "lib/example.py")
