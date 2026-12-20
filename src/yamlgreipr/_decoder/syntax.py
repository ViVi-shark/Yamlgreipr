"""Presentation styles and parameters from YAML 1.2.2 §4.2."""

from enum import Enum


class Context(Enum):
    BLOCK_IN = "block-in"
    BLOCK_OUT = "block-out"
    BLOCK_KEY = "block-key"
    FLOW_IN = "flow-in"
    FLOW_OUT = "flow-out"
    FLOW_KEY = "flow-key"


class Chomping(Enum):
    STRIP = "-"
    CLIP = ""
    KEEP = "+"


class ScalarStyle(Enum):
    PLAIN = ""
    SINGLE_QUOTED = "'"
    DOUBLE_QUOTED = '"'
    LITERAL = "|"
    FOLDED = ">"


class CollectionStyle(Enum):
    FLOW = "flow"
    BLOCK = "block"
