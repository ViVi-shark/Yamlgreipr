"""Validate the checked-in subset of the YAML Test Suite data branch."""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

REVISION = "6ad3d2c62885d82fc349026c136ef560838fdf3d"
ARCHIVE_SHA256 = "797af50e3f9321f9fd40f8457f8f12f56108c1580653456dca2064cd3c298a8a"
DATA_SHA256 = "acca944439d6777037f5453525222c0e24fdbed6487f6ba5de8eecd4f4eb28f8"
DATA = (
    Path(__file__).resolve().parents[1] / "fixtures" / "yaml-test-suite" / "cases.jsonl"
)


@dataclass(frozen=True)
class Case:
    id: str
    name: str
    source: str
    events: str
    error: bool
    expected_json: str | None


def load_cases(path: Path = DATA) -> list[Case]:
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != DATA_SHA256:
        raise ValueError(f"YAML Test Suite checksum mismatch: {path}")
    cases = [Case(**json.loads(line)) for line in data.splitlines()]
    if len(cases) != 402 or len({case.id for case in cases}) != len(cases):
        raise ValueError("Missing or duplicate YAML Test Suite cases")
    return cases
