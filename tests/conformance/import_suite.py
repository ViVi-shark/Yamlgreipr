"""Rebuild the offline fixtures from the pinned, unmodified GitHub archive."""

import hashlib
import json
import tarfile
from dataclasses import asdict
from io import BytesIO
from pathlib import Path

from .fixtures import ARCHIVE_SHA256, DATA, REVISION, Case


def collect(archive: bytes) -> list[Case]:
    if hashlib.sha256(archive).hexdigest() != ARCHIVE_SHA256:
        raise ValueError("Unexpected YAML Test Suite archive")
    groups: dict[str, dict[str, str]] = {}
    prefix = f"yaml-test-suite-{REVISION}/"
    with tarfile.open(fileobj=BytesIO(archive), mode="r:gz") as tar:
        for member in tar:
            if not member.isfile() or not member.name.startswith(prefix):
                continue
            key, _, name = member.name.removeprefix(prefix).rpartition("/")
            if name not in {"===", "in.yaml", "error", "test.event", "in.json"}:
                continue
            stream = tar.extractfile(member)
            if stream is None:
                raise ValueError(f"Missing contents: {member.name}")
            groups.setdefault(key, {})[name] = stream.read().decode("utf-8")
    return [
        Case(
            key,
            files["==="].rstrip("\n"),
            files["in.yaml"],
            files["test.event"],
            "error" in files,
            files.get("in.json"),
        )
        for key, files in sorted(groups.items())
    ]


def main() -> None:
    from argparse import ArgumentParser

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    args = parser.parse_args()
    cases = collect(args.archive.read_bytes())
    data = "".join(
        json.dumps(asdict(case), separators=(",", ":")) + "\n" for case in cases
    ).encode("ascii")
    DATA.write_bytes(data)
    print(f"{len(cases)} cases, SHA-256 {hashlib.sha256(data).hexdigest()}")


if __name__ == "__main__":
    main()
