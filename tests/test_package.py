"""Smoke tests for the installed distribution."""

import ast
import json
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

    def test_documentation_examples(self) -> None:
        root = Path(__file__).resolve().parents[1]
        for path in ("README.md", "docs/highlight.md"):
            text = (root / path).read_text(encoding="utf-8")
            examples = re.findall(r"^```python\n(.*?)^```$", text, re.M | re.S)
            self.assertTrue(examples, f"Missing Python examples in {path}")
            for number, example in enumerate(examples, 1):
                with self.subTest(file=path, example=number):
                    exec(compile(example, f"{path} example {number}", "exec"), {})

    def test_highlight_json_contract(self) -> None:
        docs = Path(__file__).resolve().parents[1] / "docs"
        schema = json.loads(
            (docs / "highlight_schema.json").read_text(encoding="utf-8")
        )
        guide = (docs / "highlight.md").read_text(encoding="utf-8")
        (example,) = re.findall(r"^```json\n(.*?)^```$", guide, re.M | re.S)
        payload = json.loads(yamlgreipr.highlight_json("port: 8080"))
        self.assertEqual(payload, json.loads(example))
        self.assertEqual(set(payload), set(schema["required"]))
        properties = schema["properties"]
        for field in ("version", "offset_unit"):
            self.assertEqual(payload[field], properties[field]["const"])
        self.assertEqual(set(properties["spec"]["enum"]), {"core", "json", "failsafe"})
        fields = properties["spans"]["items"]["required"]
        for span in payload["spans"]:
            self.assertEqual(set(span), set(fields))

    def test_no_runtime_dependencies(self) -> None:
        self.assertFalse(requires("yamlgreipr"))

    def test_typing_marker_is_available(self) -> None:
        self.assertTrue(files(yamlgreipr).joinpath("py.typed").is_file())

    def test_dependency_boundaries(self) -> None:
        # Resolve static imports without importing the modules under test again.
        allowed = {
            "__init__": {
                "_decoder",
                "_highlight",
                "_highlight_json",
                "_session",
                "errors",
            },
            "_highlight_json": {"_highlight", "_schema"},
            "_session": {"_decoder", "_highlight", "_schema", "errors"},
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
