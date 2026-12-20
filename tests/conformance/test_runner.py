"""Check the harness independently of a working YAML parser."""

import tempfile
import unittest
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

from yamlgreipr._decoder import events as ev
from yamlgreipr._decoder.positions import Mark, Span
from yamlgreipr._decoder.syntax import CollectionStyle, ScalarStyle
from yamlgreipr._model.tags import STR

from .__main__ import exit_code
from .fixtures import Case, load_cases
from .import_suite import collect
from .notation import render
from .runner import (
    Status,
    check_events,
    check_values,
    json_documents,
    run,
    same_value,
)

START = Mark(0, 1, 1)
SPAN = Span(START, START)


class FixtureTests(unittest.TestCase):
    def test_snapshot_inventory(self) -> None:
        cases = load_cases()
        self.assertEqual(len(cases), 402)
        self.assertEqual(sum(c.error for c in cases), 94)
        self.assertEqual(sum(c.expected_json is not None for c in cases), 282)
        self.assertIn("SM9W/00", {c.id for c in cases})
        for case in cases:
            with self.subTest(case=case.id):
                self.assertTrue(case.events.startswith("+STR\n"))
                if not case.error:
                    self.assertTrue(case.events.endswith("-STR\n"))
                if case.expected_json is not None:
                    docs = json_documents(case.expected_json)
                    self.assertEqual(len(docs), case.events.count("+DOC"))

    def test_corruption_is_fatal(self) -> None:
        with self.assertRaises(ValueError):
            collect(b"not the pinned source")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "cases.jsonl"
            with self.assertRaises(FileNotFoundError):
                load_cases(path)
            path.write_bytes(b"{}\n")
            with self.assertRaises(ValueError):
                load_cases(path)


class RunnerTests(unittest.TestCase):
    cases: dict[str, Case]

    @classmethod
    def setUpClass(cls) -> None:
        cls.cases = {case.id: case for case in load_cases()}

    def test_pending_is_never_a_pass(self) -> None:
        results = run(self.cases.values(), parse=None, load_all=None)
        self.assertEqual(
            Counter(r.status for r in results),
            {Status.PENDING: 681, Status.EXCLUDED: 123},
        )
        self.assertEqual(len({(r.id, r.stage) for r in results}), 804)
        self.assertTrue(all(r.detail for r in results))
        self.assertEqual(exit_code(results, strict=True), 1)
        self.assertEqual(exit_code(results, strict=False), 0)
        self.assertEqual(exit_code([], strict=False), 1)

    def test_real_sequence_expectations_with_injected_adapters(self) -> None:
        case = self.cases["65WH"]

        def parse(source: str) -> Iterator[ev.Event]:
            self.assertEqual(source, "- foo\n")
            yield ev.StreamStart(SPAN)
            yield ev.DocumentStart(SPAN)
            yield ev.SequenceStart(SPAN, CollectionStyle.BLOCK)
            yield ev.Scalar(SPAN, "foo", ScalarStyle.PLAIN)
            yield ev.SequenceEnd(SPAN)
            yield ev.DocumentEnd(SPAN)
            yield ev.StreamEnd(SPAN)

        results = run(
            [case], parse=parse, load_all=lambda _: [["foo"]], value_ids={case.id}
        )
        self.assertEqual([r.status for r in results], [Status.PASS, Status.PASS])
        self.assertEqual(exit_code(results, strict=True), 0)
        self.assertEqual(
            run([case], load_all=lambda _: [], value_ids=set())[1].status,
            Status.PENDING,
        )

    def test_only_selected_stages_are_run(self) -> None:
        case = self.cases["65WH"]

        def unexpected(source: str) -> Iterator[ev.Event]:
            raise AssertionError("Unexpected stage")

        values = run([case], parse=unexpected, stages=("values",))
        events = run([case], load_all=unexpected, stages=("events",))
        self.assertEqual([r.stage for r in events + values], ["events", "values"])
        self.assertEqual(exit_code(events + values, strict=True), 0)

    def test_event_diff_fails(self) -> None:
        result = check_events(self.cases["65WH"], lambda _: [])
        self.assertEqual(result.status, Status.FAIL)
        self.assertIn("-=VAL :foo", result.detail)
        self.assertEqual(exit_code([result], strict=False), 1)

    def test_known_differences_require_exact_outputs(self) -> None:
        for case_id in ("JEF9/02", "L24T/01"):
            with self.subTest(case=case_id):
                case = self.cases[case_id]
                results = run([case])
                for result in results:
                    self.assertEqual(result.status, Status.KNOWN_DIFFERENCE)
                    self.assertIn("issues/118", result.detail)
                self.assertEqual(exit_code(results, strict=True), 0)
                wrong = run([case], parse=lambda _: [], load_all=lambda _: [])
                self.assertEqual([r.status for r in wrong], [Status.FAIL, Status.FAIL])
                self.assertEqual(exit_code(wrong, strict=True), 1)

    def test_only_expected_syntax_errors_pass(self) -> None:
        def syntax(source: str) -> Iterator[ev.Event]:
            yield ev.StreamStart(SPAN)
            raise START.error("Invalid input", "syntax")

        def conversion(source: str) -> Iterator[ev.Event]:
            raise START.error("Bad key", "unsupported_key")

        case = self.cases["236B"]
        self.assertEqual(check_events(case, syntax).status, Status.PASS)
        self.assertEqual(check_events(case, conversion).status, Status.FAIL)
        self.assertEqual(check_events(case, lambda _: []).status, Status.FAIL)
        self.assertEqual(check_events(self.cases["65WH"], syntax).status, Status.FAIL)
        self.assertEqual(
            check_values(self.cases["65WH"], conversion).status, Status.FAIL
        )

    def test_json_streams_and_strict_types(self) -> None:
        self.assertEqual(json_documents(""), [])
        self.assertEqual(json_documents('null\n{"a": [true]}'), [None, {"a": [True]}])
        case = self.cases["6XDY"]
        self.assertEqual(check_values(case, lambda _: [None, None]).status, Status.PASS)
        self.assertEqual(check_values(case, lambda _: [None]).status, Status.FAIL)
        self.assertFalse(same_value({"x": [True]}, {"x": [1]}))
        self.assertFalse(same_value(1, 1.0))
        self.assertFalse(same_value(-0.0, 0.0))
        self.assertTrue(same_value({"x": [1]}, {"x": [1]}))

    def test_event_notation_preserves_styles_and_properties(self) -> None:
        flow = CollectionStyle.FLOW
        self.assertEqual(render(ev.DocumentStart(SPAN, True)), "+DOC ---")
        self.assertEqual(render(ev.MappingStart(SPAN, flow, anchor="a")), "+MAP {} &a")
        self.assertEqual(render(ev.SequenceStart(SPAN, flow)), "+SEQ []")
        self.assertEqual(render(ev.Alias(SPAN, "a")), "=ALI *a")
        scalar = ev.Scalar(SPAN, "\n\t\\n", ScalarStyle.LITERAL, tag=STR)
        self.assertEqual(render(scalar), r"=VAL <tag:yaml.org,2002:str> |\n\t\\n")
        self.assertEqual(render(ev.MappingEnd(SPAN)), "-MAP")
        self.assertEqual(render(ev.DocumentEnd(SPAN, True)), "-DOC ...")
        with self.assertRaises(TypeError):
            render(ev.Event(SPAN))
