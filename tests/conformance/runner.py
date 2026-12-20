"""Compare events separately from the optional, schema-sensitive value checks."""

import json
from collections.abc import Callable, Iterable, Set
from dataclasses import dataclass
from difflib import unified_diff
from enum import Enum
from math import copysign

from yamlgreipr import YAMLDecodeError, loads_all
from yamlgreipr._decoder.events import Event
from yamlgreipr._decoder.parser import parse as parse_events

from .expectations import EOF_EXPECTATIONS, EOF_REASON, UNKNOWN_TAGS
from .fixtures import Case
from .notation import render

Parser = Callable[[str], Iterable[Event]]
Loader = Callable[[str], Iterable[object]]


class Status(str, Enum):
    PASS = "pass"
    KNOWN_DIFFERENCE = "known_difference"
    FAIL = "fail"
    PENDING = "pending"
    EXCLUDED = "excluded"


@dataclass(frozen=True)
class Result:
    id: str
    stage: str
    status: Status
    detail: str = ""


def check_events(case: Case, parse: Parser | None) -> Result:
    if parse is None:
        return Result(case.id, "events", Status.PENDING, "Parser unavailable")
    try:
        actual = "".join(render(event) + "\n" for event in parse(case.source))
    except YAMLDecodeError as exc:
        if case.error and exc.code in {
            "syntax",
            "invalid_character",
            "invalid_encoding",
        }:
            return Result(case.id, "events", Status.PASS)
        return Result(case.id, "events", Status.FAIL, f"{exc.code}: {exc}")
    if case.error:
        return Result(case.id, "events", Status.FAIL, "Expected a syntax error")
    if case.events != actual:
        reviewed = EOF_EXPECTATIONS.get(case.id)
        if reviewed is not None and actual == reviewed.events:
            return Result(case.id, "events", Status.KNOWN_DIFFERENCE, EOF_REASON)
        diff = unified_diff(
            case.events.splitlines(keepends=True),
            actual.splitlines(keepends=True),
            "test.event",
            "actual",
        )
        return Result(case.id, "events", Status.FAIL, "".join(diff))
    return Result(case.id, "events", Status.PASS)


def json_documents(text: str) -> list[object]:
    """An empty JSON fixture means zero documents, not a null document."""
    decoder = json.JSONDecoder()
    documents = []
    pos = 0
    while pos < len(text):
        if text[pos] in " \r\n\t":
            pos += 1
            continue
        value, pos = decoder.raw_decode(text, pos)
        documents.append(value)
    return documents


def same_value(expected: object, actual: object) -> bool:
    """Compare JSON-shaped data without Python's bool/int/float coercions."""
    if type(expected) is not type(actual):
        return False
    if isinstance(expected, list) and isinstance(actual, list):
        return len(expected) == len(actual) and all(
            same_value(a, b) for a, b in zip(expected, actual, strict=True)
        )
    if isinstance(expected, dict) and isinstance(actual, dict):
        return expected.keys() == actual.keys() and all(
            same_value(v, actual[k]) for k, v in expected.items()
        )
    if isinstance(expected, float) and isinstance(actual, float) and expected == 0.0:
        return actual == 0.0 and copysign(1, expected) == copysign(1, actual)
    return expected == actual


def check_values(case: Case, load_all: Loader | None) -> Result:
    if case.error:
        return Result(case.id, "values", Status.EXCLUDED, "Invalid syntax")
    if case.expected_json is None:
        return Result(case.id, "values", Status.EXCLUDED, "No in.json")
    if load_all is None:
        return Result(case.id, "values", Status.PENDING, "No approved loader for case")
    expected = json_documents(case.expected_json)
    try:
        actual = list(load_all(case.source))
    except YAMLDecodeError as exc:
        if case.id in UNKNOWN_TAGS and exc.code == "unknown_tag":
            return Result(case.id, "values", Status.EXCLUDED, "Tag outside Core schema")
        return Result(case.id, "values", Status.FAIL, f"{exc.code}: {exc}")
    if case.id in UNKNOWN_TAGS:
        return Result(case.id, "values", Status.FAIL, "Expected an unsupported tag")
    if not same_value(expected, actual):
        reviewed = EOF_EXPECTATIONS.get(case.id)
        if reviewed is not None and same_value(reviewed.documents, actual):
            return Result(case.id, "values", Status.KNOWN_DIFFERENCE, EOF_REASON)
        return Result(
            case.id, "values", Status.FAIL, f"Expected {expected!r}, got {actual!r}"
        )
    return Result(case.id, "values", Status.PASS)


def run(
    cases: Iterable[Case],
    *,
    parse: Parser | None = parse_events,
    load_all: Loader | None = loads_all,
    value_ids: Set[str] | None = None,
    stages: tuple[str, ...] = ("events", "values"),
) -> list[Result]:
    """Compare the pinned Core cases, optionally limiting approved value IDs."""
    results = []
    for case in cases:
        if "events" in stages:
            results.append(check_events(case, parse))
        if "values" in stages:
            approved = value_ids is None or case.id in value_ids
            results.append(check_values(case, load_all if approved else None))
    return results
