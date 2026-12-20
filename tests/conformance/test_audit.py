"""Keep the offline traceability index in sync with the pinned fixtures."""

import re
import unittest

from .audit import INDEX, examples, production_index, spec_index
from .fixtures import load_cases


class AuditTests(unittest.TestCase):
    def test_every_production_is_listed_once_in_order(self) -> None:
        self.assertEqual([n for n, _ in production_index()], list(range(1, 212)))

    def test_referenced_cases_exist(self) -> None:
        ids = {case.id for case in load_cases()}
        for row in INDEX.read_text(encoding="utf-8").splitlines():
            if re.match(r"^\| \[[5-9]\.", row):
                for group in re.findall(r"（([A-Z0-9,/ ]+)）", row):
                    for name in group.split(", "):
                        self.assertIn(name, ids)

    def test_html_extracts_input_only_and_preserves_literal_markup(self) -> None:
        page = (
            '<h2 id="example">5.1. Example</h2><pre class="rule">\n[1] x</pre>'
            '<div id="example-test" class="example"><strong>Example 5.1 Test</strong>'
            "<pre>\n<mark>⇔</mark>·&lt;x&gt;→°↓\n</pre><pre>ignored</pre></div>"
        )
        self.assertEqual(spec_index(page), [(1, "5.1")])
        self.assertEqual(list(examples(page)), [("5.1", "\ufeff <x>\t\n")])
