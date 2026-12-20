"""Render parser events in the test suite's test.event notation."""

from urllib.parse import unquote

from yamlgreipr._decoder import events as ev
from yamlgreipr._decoder.syntax import CollectionStyle, ScalarStyle

_ESCAPES = str.maketrans(
    {
        "\\": r"\\",
        "\n": r"\n",
        "\r": r"\r",
        "\t": r"\t",
        "\b": r"\b",
        "\0": r"\0",
    }
)


def render(event: ev.Event) -> str:
    match event:
        case ev.StreamStart():
            return "+STR"
        case ev.StreamEnd():
            return "-STR"
        case ev.DocumentStart():
            return "+DOC ---" if event.explicit else "+DOC"
        case ev.DocumentEnd():
            return "-DOC ..." if event.explicit else "-DOC"
        case ev.MappingEnd():
            return "-MAP"
        case ev.SequenceEnd():
            return "-SEQ"
        case ev.Alias():
            return f"=ALI *{event.name}"
        case ev.MappingStart() | ev.SequenceStart() | ev.Scalar():
            return _render_node(event)
        case _:
            raise TypeError(f"Unknown event: {type(event).__name__}")


def _render_node(event: ev.MappingStart | ev.SequenceStart | ev.Scalar) -> str:
    if isinstance(event, ev.MappingStart):
        line = "+MAP {}" if event.style is CollectionStyle.FLOW else "+MAP"
    elif isinstance(event, ev.SequenceStart):
        line = "+SEQ []" if event.style is CollectionStyle.FLOW else "+SEQ"
    else:
        line = "=VAL"
    if event.anchor is not None:
        line += f" &{event.anchor}"
    if event.tag is not None:
        # test.event uses decoded URI escapes (6CK3). Keep the real Tag intact.
        line += f" <{unquote(event.tag.value)}>"
    if isinstance(event, ev.Scalar):
        indicator = ":" if event.style is ScalarStyle.PLAIN else event.style.value
        line += f" {indicator}{event.value.translate(_ESCAPES)}"
    return line
