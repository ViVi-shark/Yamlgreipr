"""Core schema recognition and the lexical forms of explicit scalar tags."""

import re

from .._model.tags import BOOL, FLOAT, INT, NULL, STR, Tag

# Match whole scalars using the ASCII productions in YAML §10.3.2.
_RULES = {
    NULL: re.compile(r"(?:null|Null|NULL|~)?"),
    BOOL: re.compile(r"true|True|TRUE|false|False|FALSE"),
    INT: re.compile(r"[-+]?[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+"),
    FLOAT: re.compile(
        r"[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?"
        r"|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN)"
    ),
}


def resolve(value: str) -> Tag:
    """Prefer integers over floats when both rules match."""
    for tag, rule in _RULES.items():
        if rule.fullmatch(value):
            return tag
    return STR


def accepts(tag: Tag, value: str) -> bool:
    """Check just the requested tag, so !!float 1 is valid."""
    return tag == STR or (tag in _RULES and _RULES[tag].fullmatch(value) is not None)
