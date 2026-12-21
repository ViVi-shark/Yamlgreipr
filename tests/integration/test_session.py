"""Editor sessions must agree with fresh highlighting after each edit."""

import unittest
from unittest.mock import patch

from yamlgreipr import HighlightSession, YAMLDecodeError, highlight
from yamlgreipr._decoder.scanner import Scanner
from yamlgreipr._schema import Schema


class SessionTests(unittest.TestCase):
    def check_edits(self, *sources: str) -> None:
        schemas: tuple[Schema, ...] = ("core", "json", "failsafe")
        for schema in schemas:
            session = HighlightSession(schema=schema)
            for source in sources:
                with self.subTest(schema=schema, source=source):
                    start, end = len(source) // 3, len(source) * 2 // 3
                    self.assertEqual(
                        session.highlight(source, start=start, end=end),
                        highlight(source, schema=schema, start=start, end=end),
                    )
                    self.assertEqual(
                        session.highlight(source), highlight(source, schema=schema)
                    )

    def test_local_edit_skips_unchanged_siblings(self) -> None:
        for pattern in ("k{}: true\n", "- {}\n", "--- [{}]\n"):
            lines = [pattern.format(i) for i in range(100)]
            source = "".join(lines)
            lines[50] = pattern.format("猫🐈123")
            updated = "".join(lines)
            session = HighlightSession()
            session.highlight(source, end=1)
            expected = highlight(updated)
            with (
                self.subTest(pattern=pattern),
                patch.object(
                    Scanner, "scalar", autospec=True, side_effect=Scanner.scalar
                ) as scalar,
            ):
                self.assertEqual(session.highlight(updated), expected)
                self.assertGreater(scalar.call_count, 0)
                self.assertLessEqual(scalar.call_count, 4)
                scalar.reset_mock()
                self.assertEqual(
                    session.highlight(updated, end=expected[0].end), expected[:1]
                )
                scalar.assert_not_called()

    def test_view_changes_and_clear(self) -> None:
        source = 'title: "猫🐈abc"\r\nok: true'
        session = HighlightSession()
        session.highlight(source, start=2, end=3)
        for start, end in ((1, 4), (6, 7), (3, 11), (10, 12), (15, len(source))):
            expected = highlight(source, start=start, end=end)
            with patch.object(Scanner, "scalar") as scalar:
                self.assertEqual(
                    session.highlight(source, start=start, end=end), expected
                )
                scalar.assert_not_called()
        for empty in (False, True):
            if empty:
                self.assertEqual(session.highlight(source, start=2, end=2), ())
            else:
                session.clear()
                session.clear()
            with patch.object(
                Scanner, "scalar", autospec=True, side_effect=Scanner.scalar
            ) as scalar:
                session.highlight(source)
                scalar.assert_called()

    def test_indentation_keys_and_scalar_continuations(self) -> None:
        prefix = "a: 0\nb: &b\n"
        tail = "next: *b\nlast: null\n"
        self.check_edits(
            *(
                prefix + body + tail
                for body in (
                    "  enabled: true\n",
                    "enabled: true\n",
                    "- true\n- false\n",
                    "  - true\n- false\n",
                    "  - true\n  - false\n",
                    "  |\n    enabled: true\n",
                    "  >\n    enabled: true\n    ",
                    '  "hi\\n\n    enabled: true"\n',
                    "? [true, 2]\n: value\n",
                    "? [true, 2]\n",
                    "",
                )
            )
        )

    def test_documents_and_changed_offsets(self) -> None:
        tail = "---\r\nlast: 3\r\n"
        self.check_edits(
            "\ufeffa: 1\r\nb: 2\r\n" + tail,
            "\ufeffa: 1\r\nb: 2\r\nemoji: 猫🐈\r\n" + tail,
            "\ufeffa: 1\r\nb: 2\r\nemoji: 猫🐈\r\nlast: 3\r\n",
            "a: 1\rb: 2\r...\r" + tail,
            "a: 1\rb: 2\r...\r\ufeff" + tail,
            tail,
            "- true\n- false\n" + tail,
            "- true\n- false\n---\n- 3\n",
            "",
            "---\n",
        )

    def test_recovery_and_repair(self) -> None:
        self.check_edits(
            *(
                "a: true\nb: 2\nc: " + value + "\nok: true\n"
                for value in (
                    "[1, 2]",
                    "[1,",
                    "[1, 3]",
                    '"unfinished',
                    '"fixed"',
                    "!!int 4",
                )
            ),
            "key: yes\u2028end\nnext: true\n",
            "key: yes\u2028other\nnext: true\n",
            "key: yes\u2028other\nnext: true\nx: [",
            "key: yes\u2028other\nnext: true\nx: []",
        )

    def test_directives_and_warnings(self) -> None:
        body = "---\nx: !t!int 5\n"
        self.check_edits(
            "%TAG !t! tag:yaml.org,2002:\n" + body,
            "%TAG !t! tag:example.org,2025:\n" + body,
            body,
        )
        session = HighlightSession()
        for _ in range(2):
            with self.assertWarnsRegex(UserWarning, "Newer YAML version"):
                session.highlight("\ufeff%YAML 1.3\n---\na: true")

    def test_errors_outside_window_preserve_positions_and_last_success(self) -> None:
        before = "\ufeffa: 猫\r\nb: 1\r\nc: "
        source = before + "true"
        session = HighlightSession(max_depth=1)
        expected = session.highlight(source)
        for invalid in (before + "[1]", before + "\x00", "\x00"):
            with self.assertRaises(YAMLDecodeError) as fresh:
                highlight(invalid, max_depth=1, end=1)
            with self.assertRaises(YAMLDecodeError) as cached:
                session.highlight(invalid, end=1)
            self.assertEqual(cached.exception.args, fresh.exception.args)
            self.assertIs(session.highlight(source), expected)

    def test_argument_validation(self) -> None:
        with self.assertRaises(ValueError):
            HighlightSession(schema="unknown")  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            HighlightSession(max_depth=True)
        with self.assertRaises(ValueError):
            HighlightSession(max_depth=-1)
        session = HighlightSession(max_depth=None)
        source = "[[1]]"
        session.highlight(source)
        with self.assertRaises(TypeError):
            session.highlight(b"")  # type: ignore[arg-type]
        with self.assertRaises(TypeError):
            session.highlight(source, start=True)
        with self.assertRaises(ValueError):
            session.highlight(source, end=10)
        with self.assertRaises(ValueError):
            session.highlight(source, start=2, end=1)
