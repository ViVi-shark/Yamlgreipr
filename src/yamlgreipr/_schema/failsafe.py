"""Application defaults for unresolved plain scalars in YAML §10.1."""

from .._model.tags import STR, Tag


def resolve(value: str) -> Tag:
    return STR
