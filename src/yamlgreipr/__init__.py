"""Pure Python YAML decoding and source highlighting."""

from ._decoder.decoder import YAMLDecoder, load, load_all, loads, loads_all
from ._highlight import Analysis, HighlightSpan, analyze, convert_offsets, highlight
from ._highlight_json import highlight_json
from ._session import HighlightSession
from .errors import YAMLDecodeError, YAMLError

__all__ = [
    "load",
    "loads",
    "load_all",
    "loads_all",
    "highlight",
    "HighlightSpan",
    "HighlightSession",
    "analyze",
    "Analysis",
    "highlight_json",
    "convert_offsets",
    "YAMLDecoder",
    "YAMLDecodeError",
    "YAMLError",
]
