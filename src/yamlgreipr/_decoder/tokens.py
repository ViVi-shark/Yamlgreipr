"""Lexical units. Punctuation and properties retain their original spelling."""

from dataclasses import dataclass
from enum import Enum, auto

from .positions import Span
from .syntax import ScalarStyle


class TokenKind(Enum):
    STREAM_START = auto()
    STREAM_END = auto()
    DIRECTIVE = auto()
    DOCUMENT_START = auto()
    DOCUMENT_END = auto()
    BLOCK_SEQUENCE_START = auto()
    BLOCK_MAPPING_START = auto()
    BLOCK_END = auto()
    BLOCK_ENTRY = auto()
    FLOW_SEQUENCE_START = auto()
    FLOW_SEQUENCE_END = auto()
    FLOW_MAPPING_START = auto()
    FLOW_MAPPING_END = auto()
    FLOW_ENTRY = auto()
    KEY = auto()
    VALUE = auto()
    ALIAS = auto()
    ANCHOR = auto()
    TAG = auto()
    SCALAR = auto()


@dataclass(frozen=True, slots=True)
class Token:
    """Only scalar tokens store a decoded value and a scalar style."""

    kind: TokenKind
    span: Span
    value: str = ""
    style: ScalarStyle | None = None

    def __post_init__(self) -> None:
        if (self.kind is TokenKind.SCALAR) != (self.style is not None):
            raise ValueError("A style is required exactly for scalar tokens")
