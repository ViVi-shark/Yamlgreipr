"""Representation graph identity, ordering and lifecycle."""

import unittest

from yamlgreipr._model import tags
from yamlgreipr._model.nodes import MappingNode, ScalarNode, SequenceNode


class ModelTests(unittest.TestCase):
    def test_tag_equality_is_verbatim(self) -> None:
        self.assertEqual(tags.STR, tags.Tag("tag:yaml.org,2002:str"))
        self.assertNotEqual(tags.Tag("!Local"), tags.Tag("!local"))
        with self.assertRaises(ValueError):
            tags.Tag("")

    def test_scalar_preserves_spelling_and_identity(self) -> None:
        node = ScalarNode(tags.INT, "0xB")
        self.assertEqual(node.value, "0xB")
        self.assertNotEqual(node, ScalarNode(tags.INT, "0xB"))

    def test_recursive_sequence(self) -> None:
        node = SequenceNode(tags.SEQ)
        seen = {node}
        node.append(node)
        node.finish()
        self.assertIs(node.value[0], node)
        self.assertIn(node, seen)
        self.assertNotEqual(node, SequenceNode(tags.SEQ))

    def test_collection_lifecycle(self) -> None:
        node = SequenceNode(tags.SEQ)
        with self.assertRaises(ValueError):
            _ = node.value
        node.finish()
        self.assertEqual(node.value, ())
        with self.assertRaises(ValueError):
            node.append(node)

    def test_mapping_keeps_complex_keys_duplicates_and_shared_values(self) -> None:
        key = SequenceNode(tags.SEQ)
        key.finish()
        value = ScalarNode(tags.STR, "first")
        node = MappingNode(tags.MAP)
        node.append((key, value))
        node.append((key, node))
        node.append((value, value))
        node.finish()
        self.assertEqual(len(node.value), 3)
        self.assertIs(node.value[0][0], key)
        self.assertIs(node.value[1][1], node)
        self.assertIs(node.value[0][1], node.value[2][1])
