"""Repeatable synthetic matching-engine and message-parser measurements."""

import argparse
import json
import os
import platform
import statistics
import sys
import time
import tracemalloc
from threading import Lock
from typing import Callable

from .binary import encode_new_order, parse_message
from .engine import MatchingEngine
from .order import NewOrder, Side

_TRACEMALLOC_LOCK = Lock()


def run_benchmarks(order_count: int = 1_000, parser_iterations: int = 10_000) -> dict[str, object]:
    """Measure a synthetic non-crossing order workload and parser alternatives."""
    if type(order_count) is not int or not 1 <= order_count <= 20_000:
        raise ValueError("order_count must be between 1 and 20000")
    if type(parser_iterations) is not int or not 1 <= parser_iterations <= 100_000:
        raise ValueError("parser_iterations must be between 1 and 100000")

    with _TRACEMALLOC_LOCK:
        return _run_benchmarks(order_count, parser_iterations)


def _run_benchmarks(order_count: int, parser_iterations: int) -> dict[str, object]:

    requests = [_benchmark_order(index) for index in range(order_count)]
    engine = MatchingEngine({"BENCH"})
    latencies_ns: list[int] = []
    started = time.perf_counter_ns()
    for order in requests:
        call_started = time.perf_counter_ns()
        engine.submit_order(order)
        latencies_ns.append(time.perf_counter_ns() - call_started)
    elapsed_seconds = (time.perf_counter_ns() - started) / 1_000_000_000

    # Trace allocations in a separate pass so tracing overhead does not distort
    # the throughput and latency figures above.
    memory_engine = MatchingEngine({"BENCH"})
    tracemalloc.start()
    for order in requests:
        memory_engine.submit_order(order)
    _, peak_memory_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()

    sample = NewOrder("PARSER-1", Side.BUY, 100_100, 7, "BENCH")
    binary_buffer = encode_new_order(sample)
    json_buffer = json.dumps(
        {
            "order_id": sample.order_id,
            "symbol": sample.symbol,
            "side": sample.side.value,
            "price_ticks": sample.price_ticks,
            "quantity": sample.quantity,
        },
        separators=(",", ":"),
    ).encode("utf-8")

    def parse_json() -> NewOrder:
        value = json.loads(json_buffer)
        return NewOrder(
            order_id=value["order_id"],
            symbol=value["symbol"],
            side=Side(value["side"]),
            price_ticks=value["price_ticks"],
            quantity=value["quantity"],
        )

    json_parser = _measure_parser(parse_json, parser_iterations)
    binary_parser = _measure_parser(lambda: parse_message(memoryview(binary_buffer)), parser_iterations)
    return {
        "synthetic": True,
        "environment": {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "processor": platform.processor() or "not reported",
            "logical_cpu_count": os.cpu_count(),
        },
        "matching_engine": {
            "workload": "non-crossing buy limits at unique prices on one symbol",
            "processed_orders": order_count,
            "elapsed_seconds": elapsed_seconds,
            "throughput_orders_per_second": order_count / elapsed_seconds,
            "average_latency_microseconds": statistics.fmean(latencies_ns) / 1_000,
            "median_latency_microseconds": statistics.median(latencies_ns) / 1_000,
            "p95_latency_microseconds": _percentile(latencies_ns, 0.95) / 1_000,
            "tracemalloc_peak_bytes": peak_memory_bytes,
            "memory_note": "Python-tracked peak allocations during this isolated engine run, not total process RSS.",
        },
        "parser_comparison": {
            "iterations_per_parser": parser_iterations,
            "json_input_bytes": len(json_buffer),
            "binary_message_bytes": len(binary_buffer),
            "json": json_parser,
            "binary_memoryview_struct": binary_parser,
            "binary_vs_json_rate_ratio": (
                binary_parser["operations_per_second"]
                / json_parser["operations_per_second"]
            ),
            "note": "Synthetic single-message parser microbenchmark; not end-to-end HTTP, matching, or database throughput.",
        },
    }


def _benchmark_order(index: int) -> NewOrder:
    return NewOrder(
        order_id=f"B{index:08d}",
        symbol="BENCH",
        side=Side.BUY,
        price_ticks=100_000 + index,
        quantity=1,
    )


def _measure_parser(parser: Callable[[], object], iterations: int) -> dict[str, float]:
    latencies_ns: list[int] = []
    started = time.perf_counter_ns()
    for _ in range(iterations):
        call_started = time.perf_counter_ns()
        parser()
        latencies_ns.append(time.perf_counter_ns() - call_started)
    elapsed_seconds = (time.perf_counter_ns() - started) / 1_000_000_000
    return {
        "elapsed_seconds": elapsed_seconds,
        "operations_per_second": iterations / elapsed_seconds,
        "average_latency_microseconds": statistics.fmean(latencies_ns) / 1_000,
        "median_latency_microseconds": statistics.median(latencies_ns) / 1_000,
        "p95_latency_microseconds": _percentile(latencies_ns, 0.95) / 1_000,
    }


def _percentile(values: list[int], quantile: float) -> int:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, int(quantile * len(ordered) + 0.999999) - 1))
    return ordered[index]


def main() -> None:
    parser = argparse.ArgumentParser(description="Run synthetic ChronosMatch benchmarks")
    parser.add_argument("--orders", type=int, default=1_000)
    parser.add_argument("--parser-iterations", type=int, default=10_000)
    arguments = parser.parse_args()
    print(json.dumps(run_benchmarks(arguments.orders, arguments.parser_iterations), indent=2))


if __name__ == "__main__":
    main()
