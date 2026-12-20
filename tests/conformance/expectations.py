"""Reviewed differences and Core schema exceptions in the pinned test suite."""

from typing import NamedTuple


class BlockScalarExpectation(NamedTuple):
    events: str
    documents: list[object]


# PyYAML preserves only real line breaks. Pin the complete output of both stages.
EOF_REASON = (
    "No implicit final newline (https://github.com/yaml/yaml-test-suite/issues/118)"
)
EOF_EXPECTATIONS = {
    "JEF9/02": BlockScalarExpectation(
        "+STR\n+DOC\n+SEQ\n=VAL |\n-SEQ\n-DOC\n-STR\n", [[""]]
    ),
    "L24T/01": BlockScalarExpectation(
        "+STR\n+DOC\n+MAP\n=VAL :foo\n=VAL |x\\n \n-MAP\n-DOC\n-STR\n",
        [{"foo": "x\n "}],
    ),
}

# These inputs deliberately use local, application-specific or optional tags.
UNKNOWN_TAGS = {
    "2XXW",
    "565N",
    "5TYM",
    "6CK3",
    "6WLZ",
    "7FWL",
    "9WXW",
    "C4HZ",
    "CC74",
    "CUP7",
    "J7PZ",
    "M5C3",
    "P76L",
    "UGM3",
    "Z67P",
    "Z9M4",
}
# Positions of the first and repeated key, including alias occurrences.
DUPLICATES = {"2JQS": (0, 4), "X38W": (2, 20)}
