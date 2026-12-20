"""Smoke tests for the installed distribution."""

import unittest
from importlib.metadata import requires
from importlib.resources import files

import yamlgreipr


class PackageTests(unittest.TestCase):
    def test_no_runtime_dependencies(self) -> None:
        self.assertFalse(requires("yamlgreipr"))

    def test_typing_marker_is_available(self) -> None:
        self.assertTrue(files(yamlgreipr).joinpath("py.typed").is_file())
