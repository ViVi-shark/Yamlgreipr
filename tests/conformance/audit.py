"""Check the production index and parse examples from a local YAML 1.2.2 HTML file."""

import argparse
import hashlib
import html
import re
import warnings
from collections.abc import Iterator
from pathlib import Path

from yamlgreipr import YAMLDecodeError
from yamlgreipr._decoder.parser import parse

SPEC_SHA256 = "2fe1bf40792df22ef8b8a5972a34c48e639969222e0bbae605aa9bb2ca85e9ab"
INDEX = Path(__file__).resolve().parents[2] / "docs" / "conformance.md"
_INVALID = {"5.2", "5.10", "5.14", "6.15", "6.17", "6.25", "6.27", "7.22", "8.3"}
_GLYPHS = str.maketrans({"·": " ", "→": "\t", "⇔": "\ufeff", "°": "", "↓": "", "⇓": ""})


def production_index() -> list[tuple[int, str]]:
    """Expand each inclusive range in the project index in document order."""
    rows = re.finditer(
        r"^\| \[([0-9.]+)\]\([^)]+\) \| (\d+)(?:–(\d+))? \|",
        INDEX.read_text(encoding="utf-8"),
        re.MULTILINE,
    )
    return [
        (i, row[1])
        for row in rows
        for i in range(int(row[2]), int(row[3] or row[2]) + 1)
    ]


def spec_index(page: str) -> list[tuple[int, str]]:
    entries = []
    section = ""
    for m in re.finditer(
        r'<h\d id="[^"]+">([\d.]+)\.|<pre class="rule">\s*\[(\d+)\]', page
    ):
        if m[1]:
            section = m[1]
        else:
            entries.append((int(m[2]), section))
    return entries


def examples(page: str) -> Iterator[tuple[str, str]]:
    """Extract just the input panel of each example in the pinned HTML layout."""
    for block in re.split(r'<div id="example-[^"]+" class="example">', page)[1:]:
        title = re.search(r"Example (\d+\.\d+) ", block)
        panel = re.search(r"<pre[^>]*>(.*?)</pre>", block, re.DOTALL)
        if not title or not panel:
            raise ValueError("Unrecognized example layout")
        number = title[1]
        source = html.unescape(re.sub(r"<[^>]+>", "", panel[1])).removeprefix("\n")
        source = source.translate(_GLYPHS)
        if number == "6.9":
            source = source.removesuffix("eof\n")
        if number == "7.22":
            source = source.replace("...>1K characters...", "x" * 1025)
        yield number, source


def audit(page: str) -> None:
    index = spec_index(page)
    if index != production_index() or [n for n, _ in index] != list(range(1, 212)):
        raise ValueError(
            "Production numbers or sections do not match the specification"
        )
    inputs = dict(examples(page))
    if len(inputs) != 132 or not _INVALID.issubset(inputs):
        raise ValueError("Incomplete example inventory")
    rejected = set()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        for number, source in inputs.items():
            try:
                list(parse(source))
            except YAMLDecodeError as exc:
                if number not in _INVALID or exc.code not in {
                    "syntax",
                    "invalid_character",
                }:
                    raise ValueError(f"Unexpected failure in example {number}") from exc
                rejected.add(number)
    if rejected != _INVALID:
        raise ValueError(f"Accepted invalid examples: {sorted(_INVALID - rejected)}")
    print(
        f"{len(index)} productions, {len(inputs) - len(rejected)} valid examples, "
        f"{len(rejected)} invalid examples"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("spec", type=Path)
    data = parser.parse_args().spec.read_bytes()
    if hashlib.sha256(data).hexdigest() != SPEC_SHA256:
        parser.error("Unexpected specification checksum")
    audit(data.decode("utf-8"))


if __name__ == "__main__":
    main()
