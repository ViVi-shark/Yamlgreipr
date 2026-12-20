"""Recording syntax must preserve events, diagnostics and warning behavior."""

import unittest
import warnings

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder.captures import Detail, Recorder
from yamlgreipr._decoder.events import Event
from yamlgreipr._decoder.parser import parse

from .fixtures import load_cases


def observe(
    source: str, recorder: Recorder | None
) -> tuple[list[Event], tuple[object, ...] | None, list[tuple[type[Warning], str]]]:
    events: list[Event] = []
    error = None
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        try:
            events.extend(parse(source, recorder=recorder))
        except YAMLDecodeError as exc:
            error = exc.args
    return events, error, [(w.category, str(w.message)) for w in caught]


class CaptureConformanceTests(unittest.TestCase):
    def test_recording_is_transparent(self) -> None:
        for case in load_cases():
            with self.subTest(case=case.id):
                source = case.source
                recorder = Recorder()
                self.assertEqual(observe(source, recorder), observe(source, None))
                for part in recorder.captures:
                    self.assertTrue(0 <= part.start < part.end <= len(source), part)
                    if part.kind is not Detail.MAPPING_KEY:
                        self.assertNotRegex(source[part.start : part.end], r"[\r\n]")
