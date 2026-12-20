"""Report the pinned YAML Test Suite results, including unavailable stages."""

import argparse
import json
from collections import Counter
from dataclasses import asdict

from .fixtures import load_cases
from .runner import Result, Status, run


def exit_code(results: list[Result], *, strict: bool) -> int:
    if not results or any(r.status == Status.FAIL for r in results):
        return 1
    if strict and any(r.status == Status.PENDING for r in results):
        return 1
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="Include every case ID")
    parser.add_argument("--strict", action="store_true", help="Fail on pending cases")
    parser.add_argument(
        "--stage", choices=("events", "values"), help="Report one stage"
    )
    args = parser.parse_args()
    cases = load_cases()
    stages = (args.stage,) if args.stage else ("events", "values")
    results = run(cases, stages=stages)
    if args.json:
        print(json.dumps([asdict(r) for r in results], ensure_ascii=True))
    else:
        invalid = sum(case.error for case in cases)
        print(f"{len(cases)} cases: {len(cases) - invalid} valid, {invalid} invalid")
        for stage in stages:
            counts = Counter(r.status for r in results if r.stage == stage)
            print(stage, *(f"{s.value}={counts[s]}" for s in Status))
        for result in results:
            if result.status in (Status.FAIL, Status.KNOWN_DIFFERENCE):
                print(result.id, result.stage, result.status.value, result.detail)
    return exit_code(results, strict=args.strict)


if __name__ == "__main__":
    raise SystemExit(main())
