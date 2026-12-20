"""Scalar resolution independent of parser events and input positions."""

from collections.abc import Callable
from typing import Literal, TypeAlias

from .._model.tags import Tag
from . import core, failsafe, json

Schema: TypeAlias = Literal["core", "json", "failsafe"]
ScalarRule: TypeAlias = Callable[[str], Tag | None]

_RULES: dict[str, ScalarRule] = {
    "core": core.resolve,
    "json": json.resolve,
    "failsafe": failsafe.resolve,
}


def scalar_rule(schema: Schema) -> ScalarRule:
    if not isinstance(schema, str):
        raise TypeError("Expected a schema name")
    if schema not in _RULES:
        raise ValueError("Unknown schema")
    return _RULES[schema]
