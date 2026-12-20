"""Exact scalar identities for already validated YAML values."""

from collections.abc import Hashable

from .._model import tags
from .._model.nodes import ScalarNode


def integer(value: str) -> int:
    """Core uses decimal for leading zeros, octal and hex for explicit prefixes."""
    if value.startswith(("0o", "0x")):
        return int(value, 0)
    return int(value, 10)


def _float_key(value: str) -> str | tuple[str, int]:
    """Normalize decimal digits and scale without rounding or expanding powers."""
    text = value.lower().removeprefix("+")
    if text in (".inf", "-.inf", ".nan"):
        return text
    mantissa, _, exponent = text.partition("e")
    whole, _, fraction = mantissa.removeprefix("-").partition(".")
    digits = (whole + fraction).lstrip("0")
    if not digits:
        return "0"
    coefficient = digits.rstrip("0")
    scale = int(exponent or "0") - len(fraction) + len(digits) - len(coefficient)
    if mantissa.startswith("-"):
        coefficient = "-" + coefficient
    return coefficient, scale


def scalar_key(node: ScalarNode) -> Hashable:
    """Compute the content part of a signature. The caller also compares tags."""
    if node.tag == tags.NULL:
        return "null"
    if node.tag == tags.BOOL:
        return node.value.lower()
    if node.tag == tags.INT:
        return integer(node.value)
    if node.tag == tags.FLOAT:
        return _float_key(node.value)
    return node.value
