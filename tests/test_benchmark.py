from app.benchmark import run_benchmarks


def test_benchmark_runs_with_measured_workload_details():
    results = run_benchmarks(order_count=12, parser_iterations=20)

    engine = results["matching_engine"]
    parser = results["parser_comparison"]
    assert results["synthetic"] is True
    assert engine["processed_orders"] == 12
    assert engine["throughput_orders_per_second"] > 0
    assert engine["p95_latency_microseconds"] >= 0
    assert engine["tracemalloc_peak_bytes"] > 0
    assert parser["iterations_per_parser"] == 20
    assert parser["binary_message_bytes"] > 0
    assert parser["json"]["operations_per_second"] > 0
    assert parser["binary_memoryview_struct"]["operations_per_second"] > 0
    assert parser["binary_vs_json_rate_ratio"] > 0
