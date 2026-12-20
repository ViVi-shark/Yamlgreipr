"""Exercise the input layer without claiming any parser event results."""

import unittest

from yamlgreipr._decoder.reader import Reader

from .fixtures import load_cases


class ReaderCorpusTests(unittest.TestCase):
    def test_input_equivalence_across_encodings(self) -> None:
        # These fixtures contain printable source text, even for syntax errors.
        codecs = ("utf-8", "utf-16-le", "utf-16-be", "utf-32-le", "utf-32-be")
        for case in load_cases():
            expected = case.source.replace("\r\n", "\n").replace("\r", "\n")
            for codec in codecs:
                with self.subTest(case=case.id, codec=codec):
                    data = ("\ufeff" + case.source).encode(codec)
                    reader = Reader(data)
                    self.assertEqual("".join(iter(reader.read, "")), expected)
                    self.assertEqual(reader.mark.bytepos, len(data))
                    self.assertEqual(reader.mark.pos, 1 + len(case.source))
