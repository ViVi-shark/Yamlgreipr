"""Versioned syntax highlights independent of YAML value construction."""

import json

from ._highlight import highlight
from ._schema import Schema


def highlight_json(
    source: str,
    *,
    schema: Schema = "core",
    max_depth: int | None = 256,
    indent: int | None = None,
    start: int = 0,
    end: int | None = None,
) -> str:
    """Return version 1 highlight JSON in code points with no trailing newline."""
    if indent is not None:
        if type(indent) is not int:
            raise TypeError("Expected an integer indent or None")
        if indent < 0:
            raise ValueError("Negative indent")
    spans = highlight(source, schema=schema, max_depth=max_depth, start=start, end=end)
    payload = {
        "version": 1,
        "spec": schema,
        "offset_unit": "codepoint",
        "spans": [
            {"start": span.start, "end": span.end, "tags": span.tags} for span in spans
        ],
    }
    return json.dumps(
        payload,
        ensure_ascii=False,
        indent=indent,
        separators=(",", ":") if indent is None else None,
    )
