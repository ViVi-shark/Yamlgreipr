"""Document composition, graph identity, and source locations."""

import unittest

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder import events as ev
from yamlgreipr._decoder.composer import Composer, compose
from yamlgreipr._decoder.parser import parse
from yamlgreipr._decoder.syntax import ScalarStyle
from yamlgreipr._model import tags
from yamlgreipr._model.nodes import MappingNode, ScalarNode, SequenceNode
from yamlgreipr._model.tags import Tag


class ComposerTests(unittest.TestCase):
    def test_empty_stream_and_omitted_root(self) -> None:
        self.assertEqual(list(compose("# comment\n")), [])
        (doc,) = compose("---\n...\n")
        assert isinstance(doc.root, ScalarNode)
        self.assertEqual(doc.root.value, "")
        self.assertEqual(doc.root.tag, tags.NULL)
        self.assertEqual(doc.span_for().start, doc.span_for().end)

    def test_non_specific_tags_and_scalar_spellings(self) -> None:
        source = "- 012\n- '012'\n- \"012\"\n- |-\n  012\n- >-\n  012\n- ! 012\n"
        (doc,) = Composer(parse(source))
        assert isinstance(doc.root, SequenceNode)
        self.assertEqual(doc.root.tag, Tag("?"))
        self.assertEqual([n.tag.value for n in doc.root.value], ["?"] + ["!"] * 5)
        for item in doc.root.value:
            assert isinstance(item, ScalarNode)
            self.assertEqual(item.value, "012")

    def test_directives_and_explicit_tags_are_document_local(self) -> None:
        first, second = Composer(
            parse(
                "%YAML 1.2\n%TAG !! tag:example.com,2026:\n"
                "--- !!str x\n...\n--- !!str x\n"
            )
        )
        self.assertEqual(first.start.version, (1, 2))
        self.assertEqual(first.start.tag_handles, (("!!", "tag:example.com,2026:"),))
        self.assertTrue(first.end.explicit)
        self.assertEqual(first.root.tag, Tag("tag:example.com,2026:str"))
        self.assertIsNone(second.start.version)
        self.assertEqual(second.start.tag_handles, ())
        self.assertFalse(second.end.explicit)
        self.assertEqual(second.root.tag, tags.STR)

    def test_resolve_once_per_definition(self) -> None:
        seen: list[ev.NodeStart] = []

        def resolve(event: ev.NodeStart) -> Tag:
            seen.append(event)
            if isinstance(event, ev.Scalar):
                return tags.STR
            return tags.MAP if isinstance(event, ev.MappingStart) else tags.SEQ

        (doc,) = Composer(parse("[&a {&k 'x': *k}, *a]"), resolve=resolve)
        self.assertEqual(
            [type(e) for e in seen], [ev.SequenceStart, ev.MappingStart, ev.Scalar]
        )
        assert isinstance(seen[2], ev.Scalar)
        self.assertEqual(seen[2].style, ScalarStyle.SINGLE_QUOTED)
        assert isinstance(doc.root, SequenceNode)
        mapping, other = doc.root.value
        self.assertIs(mapping, other)
        assert isinstance(mapping, MappingNode)
        ((key, value),) = mapping.value
        self.assertIs(key, value)
        self.assertEqual(
            (doc.root.tag, mapping.tag, key.tag), (tags.SEQ, tags.MAP, tags.STR)
        )

    def test_redefinition_affects_only_later_aliases(self) -> None:
        (doc,) = compose("[&a first, *a, &a second, *a, first]")
        assert isinstance(doc.root, SequenceNode)
        first, before, second, after, equal = doc.root.value
        self.assertIs(before, first)
        self.assertIs(after, second)
        self.assertIsNot(first, second)
        self.assertIsNot(first, equal)

    def test_redefinition_is_not_undone_when_a_collection_closes(self) -> None:
        (doc,) = compose("[&a [*a, &a [*a], *a], *a]")
        assert isinstance(doc.root, SequenceNode)
        outer, last = doc.root.value
        assert isinstance(outer, SequenceNode)
        before, inner, after = outer.value
        self.assertIs(before, outer)
        assert isinstance(inner, SequenceNode)
        self.assertIs(inner.value[0], inner)
        self.assertIs(after, inner)
        self.assertIs(last, inner)

    def test_recursive_collections_are_sealed(self) -> None:
        (doc,) = compose("&a {self: *a, nested: [*a]}")
        root = doc.root
        assert isinstance(root, MappingNode)
        (_, direct), (_, nested) = root.value
        self.assertIs(direct, root)
        assert isinstance(nested, SequenceNode)
        self.assertIs(nested.value[0], root)
        with self.assertRaises(ValueError):
            nested.append(root)
        with self.assertRaises(ValueError):
            root.append((root, root))

    def test_self_reference(self) -> None:
        (doc,) = compose("&a [*a]")
        assert isinstance(doc.root, SequenceNode)
        self.assertIs(doc.root.value[0], doc.root)

    def test_complex_keys_and_duplicate_candidates_stay_in_order(self) -> None:
        (doc,) = Composer(parse("{&a [k]: one, *a : two, k: 3, k: 4}"))
        assert isinstance(doc.root, MappingNode)
        first, alias, third, fourth = doc.root.value
        self.assertIsInstance(first[0], SequenceNode)
        self.assertIs(alias[0], first[0])
        self.assertIsNot(third[0], fourth[0])
        self.assertEqual(
            [v.value for _, v in doc.root.value if isinstance(v, ScalarNode)],
            ["one", "two", "3", "4"],
        )

    def test_span_per_occurrence_including_alias_keys(self) -> None:
        text = "{あ: &a [*a, *a], *a : *a}"
        (doc,) = Composer(parse(bytearray(text.encode())))
        root = doc.root
        assert isinstance(root, MappingNode)
        seq = root.value[0][1]
        self.assertEqual(
            (doc.span_for().start.pos, doc.span_for().end.pos), (0, len(text))
        )
        spans = [doc.span_for(root, i) for i in range(4)]
        self.assertEqual(
            [text[s.start.pos : s.end.pos] for s in spans],
            ["あ", "&a [*a, *a]", "*a", "*a"],
        )
        refs = [doc.span_for(seq, 0), doc.span_for(seq, 1), *spans[2:]]
        self.assertEqual(
            [s.start.pos for s in refs], [i for i, c in enumerate(text) if c == "*"]
        )
        for span in refs:
            self.assertEqual(text[span.start.pos : span.end.pos], "*a")
            self.assertEqual(span.start.bytepos, len(text[: span.start.pos].encode()))

    def test_undefined_and_forward_aliases(self) -> None:
        for text in ("*secret", "[*secret, &secret x]", "あ: 0\r\nx: *secret"):
            with self.subTest(text=text), self.assertRaises(YAMLDecodeError) as exc:
                list(compose(text.encode()))
            err = exc.exception
            self.assertEqual(err.code, "undefined_alias")
            self.assertEqual(err.pos, text.index("*"))
            self.assertEqual(err.bytepos, text.encode().index(b"*"))
            self.assertNotIn("secret", str(err))
        self.assertEqual((err.lineno, err.colno), (2, 4))

    def test_document_is_returned_before_later_error(self) -> None:
        for tail, code in (("*a", "undefined_alias"), ("[", "syntax")):
            docs = compose("--- &a x\n--- " + tail)
            first = next(docs)
            with self.assertRaises(YAMLDecodeError) as exc:
                next(docs)
            self.assertEqual(exc.exception.code, code)
            self.assertEqual(exc.exception.lineno, 2)
            assert isinstance(first.root, ScalarNode)
            self.assertEqual(first.root.value, "x")
            with self.assertRaises(StopIteration):
                next(docs)

    def test_independent_documents_can_reuse_names(self) -> None:
        first, second = compose("--- &a [*a]\n--- &a [*a]\n")
        self.assertIsNot(first.root, second.root)
        for doc in (first, second):
            assert isinstance(doc.root, SequenceNode)
            self.assertIs(doc.root.value[0], doc.root)

    def test_deep_graph_and_depth_limit(self) -> None:
        depth = 1100
        source = "&a " + "[" * depth + "*a" + "]" * depth
        with self.assertRaises(YAMLDecodeError) as exc:
            list(compose(source, max_depth=1))
        self.assertEqual(exc.exception.code, "depth_limit")
        (doc,) = compose(source, max_depth=None)
        child = doc.root
        for _ in range(depth):
            assert isinstance(child, SequenceNode)
            child = child.value[0]
        self.assertIs(child, doc.root)

    def test_repeated_aliases_share_each_level(self) -> None:
        levels = ["&n0 []"] + [f"&n{i + 1} [*n{i}, *n{i}]" for i in range(40)]
        (doc,) = compose("[" + ", ".join(levels) + "]")
        assert isinstance(doc.root, SequenceNode)
        for i, node in enumerate(doc.root.value[1:]):
            assert isinstance(node, SequenceNode)
            self.assertIs(node.value[0], doc.root.value[i])
            self.assertIs(node.value[1], doc.root.value[i])

    def test_broken_event_contract_is_an_internal_error(self) -> None:
        begin, start, seq, item, close, end, stop = parse("[x]")
        _, _, mapping, _, _, map_end, _, _ = parse("{x: y}")
        for events in (
            [],
            [begin],
            [begin, stop, stop],
            [begin, item],
            [begin, start],
            [begin, start, end],
            [begin, start, seq, end],
            [begin, start, close],
            [begin, start, item, item],
            [begin, start, start],
            [begin, start, seq, map_end],
            [begin, start, mapping, item, map_end],
        ):
            with self.subTest(events=events), self.assertRaises(ValueError) as exc:
                list(Composer(events))
            self.assertIs(type(exc.exception), ValueError)
