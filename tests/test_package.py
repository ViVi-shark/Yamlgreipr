"""Smoke tests for the installed distribution."""

import ast
import re
import sys
import unittest
from importlib.metadata import metadata, requires
from importlib.resources import files
from importlib.util import resolve_name
from pathlib import Path

import yamlgreipr


class PackageTests(unittest.TestCase):
    def test_distribution_metadata(self) -> None:
        info = metadata("yamlgreipr")
        self.assertEqual(info["Name"], "yamlgreipr")
        self.assertEqual(info["Requires-Python"], ">=3.10")
        self.assertEqual(info["Author"], "ViVi")
        self.assertEqual(info["License-Expression"], "ISC")
        self.assertEqual(info["License-File"], "LICENSE")
        self.assertEqual(info["Description-Content-Type"], "text/markdown")

    def test_readme_examples(self) -> None:
        readme = Path(__file__).resolve().parents[1] / "README.md"
        text = readme.read_text(encoding="utf-8")
        examples = re.findall(r"^```python\n(.*?)^```$", text, re.M | re.S)
        self.assertTrue(examples, "Missing Python examples in README.md")
        for number, example in enumerate(examples, 1):
            with self.subTest(example=number):
                exec(compile(example, f"README.md example {number}", "exec"), {})

    def test_no_runtime_dependencies(self) -> None:
        self.assertFalse(requires("yamlgreipr"))

    def test_typing_marker_is_available(self) -> None:
        self.assertTrue(files(yamlgreipr).joinpath("py.typed").is_file())

    def test_dependency_boundaries(self) -> None:
        # Resolve static imports without importing the modules under test again.
        allowed = {
            "__init__": {"_decoder", "_highlight", "errors"},
            "_highlight": {"_decoder", "_model", "_schema", "errors"},
            "_decoder": {"_decoder", "_model", "_schema", "errors"},
            "_schema": {"_schema", "_model"},
            "_model": {"_model"},
            "errors": set(),
        }
        root = Path(yamlgreipr.__file__).parent
        for path in root.rglob("*.py"):
            relative = path.relative_to(root)
            layer = relative.with_suffix("").parts[0]
            package = ".".join(("yamlgreipr", *relative.parent.parts))
            for node in ast.walk(ast.parse(path.read_bytes())):
                if isinstance(node, ast.Import):
                    targets = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    name = "." * node.level + (node.module or "")
                    targets = [resolve_name(name, package)]
                else:
                    continue
                for target in targets:
                    with self.subTest(file=relative, line=node.lineno, target=target):
                        top, _, module = target.partition(".")
                        if top == "yamlgreipr":
                            self.assertIn(module.partition(".")[0], allowed[layer])
                        else:
                            self.assertIn(top, sys.stdlib_module_names)
