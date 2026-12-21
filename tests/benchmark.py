"""Measure elapsed time and peak Python allocations in separate runs."""

import argparse
import gc
import platform
import statistics
import time
import tracemalloc
from collections.abc import Callable, Iterator

from yamlgreipr import HighlightSession, highlight, loads_all


def workloads(size: int) -> Iterator[tuple[str, str]]:
    yield "mapping", "".join(f"key{i}: {i}\n" for i in range(size))
    yield "sequence", "[" + ",".join(map(str, range(size))) + "]"
    yield "literal", "|\n" + "  abcdefghijklmnop\n" * size
    yield "documents", "--- [true, 2]\n" * size
    yield "aliases", "[&a [0, 1]" + ", *a" * size + "]"


def consume(source: str) -> None:
    # Do not retain the values of earlier documents.
    for _ in loads_all(source):
        pass


def highlight_workloads(size: int) -> Iterator[tuple[str, str]]:
    yield "mapping", "".join(f"key{i}: {i}\n" for i in range(size))
    yield "flow", "key: [" + "1, " * size
    yield "quoted", 'key: "' + r"猫🐈\n" * size
    yield "recovery", "bad: [1,\r\nok: true\r\n" * size


def last_window(source: str) -> object:
    return highlight(source, start=max(0, len(source) - 512))


def measure(
    source: str, repeat: int, operation: Callable[[str], object] = consume
) -> tuple[float, float]:
    operation(source)
    times = []
    for _ in range(repeat):
        gc.collect()
        start = time.perf_counter_ns()
        operation(source)
        times.append(time.perf_counter_ns() - start)
    gc.collect()
    tracemalloc.start()
    try:
        operation(source)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return statistics.median(times) / 1e6, peak / 1024


def alternating(other: str) -> Callable[[str], object]:
    """Change the same entry on each call, including the allocation sample."""
    session = HighlightSession()
    session.highlight(other)
    edited = False

    def update(source: str) -> object:
        nonlocal edited
        edited = not edited
        return session.highlight(source if edited else other)

    return update


def session_benchmark(size: int, repeat: int) -> None:
    lines = [f"key{i}: {i}\n" for i in range(size)]
    source = "".join(lines)
    index = size // 2
    lines[index] = f"key{index}: {index ^ 1}\n"
    same_length = "".join(lines)
    lines[index] = f"key{index}: edited value\n"
    longer = "".join(lines)
    session = HighlightSession()
    operations: list[tuple[str, Callable[[str], object]]] = [
        ("fresh", highlight),
        ("cold", lambda s: HighlightSession().highlight(s)),
        ("window", lambda s: session.highlight(s, start=max(0, len(s) - 512))),
        ("replace", alternating(same_length)),
        ("resize", alternating(longer)),
    ]
    for name, operation in operations:
        elapsed, peak = measure(source, repeat, operation)
        print(f"{name},{size},{len(source)},{elapsed:.3f},{peak:.1f}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--size", type=int, default=1000)
    parser.add_argument("--repeat", type=int, default=5)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--session", action="store_true", help="Measure editor updates")
    mode.add_argument(
        "--highlight",
        action="store_true",
        help="Measure full and windowed highlighting",
    )
    args = parser.parse_args()
    if args.size < 1 or args.repeat < 1:
        parser.error("size and repeat must be positive")
    print(
        platform.python_implementation(),
        platform.python_version(),
        platform.system(),
        platform.machine(),
    )
    print("workload,size,characters,median_ms,peak_KiB")
    for size in (args.size, 2 * args.size):
        if args.session:
            session_benchmark(size, args.repeat)
            continue
        cases = highlight_workloads(size) if args.highlight else workloads(size)
        operations: list[tuple[str, Callable[[str], object]]] = [("", consume)]
        if args.highlight:
            operations = [("-full", highlight), ("-window", last_window)]
        for name, source in cases:
            for suffix, operation in operations:
                elapsed, peak = measure(source, args.repeat, operation)
                print(f"{name}{suffix},{size},{len(source)},{elapsed:.2f},{peak:.1f}")


if __name__ == "__main__":
    main()
