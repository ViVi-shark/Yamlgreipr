"""Ordered rules for plain scalars in YAML §10.2.2."""

import re

from .._model.tags import BOOL, FLOAT, INT, NULL, Tag

_INTEGER = r"-?(?:0|[1-9][0-9]*)"
_INT = re.compile(_INTEGER)
_FLOAT = re.compile(_INTEGER + r"(?:\.[0-9]*)?(?:[eE][-+]?[0-9]+)?")


def resolve(value: str) -> Tag | None:
    """Return None for an unmatched scalar, including an omitted node."""
    if value == "null":
        return NULL
    if value in ("true", "false"):
        return BOOL
    if _INT.fullmatch(value):
        return INT
    # YAML 1.2.2 allows a decimal point without following digits.
    if _FLOAT.fullmatch(value):
        return FLOAT
    return None
