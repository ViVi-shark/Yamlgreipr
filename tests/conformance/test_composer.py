"""Check composed graphs against the event streams covered by test_parser."""

import unittest
import warnings
from collections.abc import Iterator

from yamlgreipr._decoder import events as ev
from yamlgreipr._decoder.composer import Composer, Document
from yamlgreipr._decoder.parser import parse
from yamlgreipr._decoder.positions import Span
from yamlgreipr._model.nodes import MappingNode, Node, ScalarNode, SequenceNode

from .fixtures import load_cases


class ComposerConformanceTests(unittest.TestCase):
    def test_all_valid_streams(self) -> None:
        for case in load_cases():
            if case.error:
                continue
            with self.subTest(case=case.id), warnings.catch_warnings(record=True):
                warnings.simplefilter("always", UserWarning)
                events = list(parse(case.source))
                expected = iter(events)
                self.assertIsInstance(next(expected), ev.StreamStart)
                for doc in Composer(events):
                    self.assertEqual(doc.start, next(expected))
                    self.check_graph(doc, expected)
                    self.assertEqual(doc.end, next(expected))
                self.assertIsInstance(next(expected), ev.StreamEnd)
                self.assertIsNone(next(expected, None))

    def check_graph(self, doc: Document, events: Iterator[ev.Event]) -> None:
        anchors: dict[str, Node] = {}
        seen: set[Node] = set()

        def visit(node: Node, span: Span) -> None:
            event = next(events)
            if isinstance(event, ev.Alias):
                self.assertIs(node, anchors[event.name])
                self.assertEqual(span, event.span)
                return

            self.assertNotIn(node, seen)
            seen.add(node)
            assert isinstance(event, ev.NodeEvent)
            if event.anchor is not None:
                anchors[event.anchor] = node
            if event.tag is not None:
                self.assertEqual(node.tag, event.tag)

            if isinstance(node, ScalarNode):
                assert isinstance(event, ev.Scalar)
                self.assertEqual(node.value, event.value)
                self.assertEqual(span, event.span)
                return
            if isinstance(node, SequenceNode):
                self.assertIsInstance(event, ev.SequenceStart)
                for i, item in enumerate(node.value):
                    visit(item, doc.span_for(node, i))
                end = next(events)
                self.assertIsInstance(end, ev.SequenceEnd)
            else:
                assert isinstance(node, MappingNode)
                self.assertIsInstance(event, ev.MappingStart)
                for i, (key, value) in enumerate(node.value):
                    visit(key, doc.span_for(node, 2 * i))
                    visit(value, doc.span_for(node, 2 * i + 1))
                end = next(events)
                self.assertIsInstance(end, ev.MappingEnd)
            self.assertEqual(span, Span(event.span.start, end.span.end))

        visit(doc.root, doc.span_for())
