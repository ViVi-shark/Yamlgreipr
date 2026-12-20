"""Encoding selection and strict decoding for a single YAML stream."""

import codecs

from .positions import Mark


def detect_encoding(data: bytes) -> str:
    """Apply the ordered byte signatures of YAML 1.2.2 §5.2.

    Use explicit endianness so the codec preserves the BOM for position tracking.
    """
    if data.startswith(codecs.BOM_UTF32_BE) or (
        len(data) >= 4 and data.startswith(b"\0\0\0")
    ):
        return "utf-32-be"
    if data.startswith(codecs.BOM_UTF32_LE) or data[1:4] == b"\0\0\0":
        return "utf-32-le"
    if data.startswith(codecs.BOM_UTF16_BE) or (len(data) >= 2 and data[0] == 0):
        return "utf-16-be"
    if data.startswith(codecs.BOM_UTF16_LE) or data[1:2] == b"\0":
        return "utf-16-le"
    # Both the UTF-8 BOM and the default case use the same decoder.
    return "utf-8"


def normalize_breaks(text: str) -> str:
    """YAML [24]–[30] leave NEL, LS and PS untouched."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def decode(data: bytes, encoding: str) -> str:
    """Report the original byte and character positions of a malformed unit."""
    try:
        return data.decode(encoding)
    except UnicodeDecodeError as exc:
        prefix = data[: exc.start].decode(encoding)
        logical = normalize_breaks(prefix.removeprefix("\ufeff"))
        mark = Mark(
            len(prefix),
            logical.count("\n") + 1,
            len(logical) - logical.rfind("\n"),
            exc.start,
        )
        raise mark.error(f"Invalid {encoding} input", "invalid_encoding") from exc
