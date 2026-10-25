from datetime import datetime, timezone

import pytest
from pymongo.errors import AutoReconnect

from app import NewOrder, OrderStatus, Side
from app.service import SimulatorService


def test_orders_and_trades_recover_from_the_canonical_operation_log(mongo_repository):
    first_run = SimulatorService(mongo_repository, {"DEMO"})
    first_run.submit_order(NewOrder("ask", Side.SELL, 100, 5, "DEMO"))
    first_run.submit_order(NewOrder("bid", Side.BUY, 100, 2, "DEMO"))

    assert mongo_repository.orders.count_documents({}) == 2
    assert mongo_repository.trades.count_documents({}) == 1

    restarted = SimulatorService(mongo_repository, {"DEMO"})
    order = restarted.get_order("ask")

    assert order is not None
    assert order.status is OrderStatus.PARTIALLY_FILLED
    assert order.remaining_quantity == 3
    assert restarted.book("DEMO").asks[0].total_quantity == 3
    assert len(restarted.list_trades("DEMO")) == 1
    next_result = restarted.place_order("DEMO", Side.BUY, 100, 3)
    assert next_result.trades[0].trade_id == "T00000002"


def test_failed_event_write_does_not_publish_unpersisted_engine_state(mongo_repository, monkeypatch):
    service = SimulatorService(mongo_repository, {"DEMO"})

    def fail_save(*_args, **_kwargs):
        raise AutoReconnect("simulated local database write failure")

    monkeypatch.setattr(mongo_repository, "save_changes", fail_save)
    with pytest.raises(AutoReconnect):
        service.place_order("DEMO", Side.BUY, 100, 5)

    assert service.list_orders("DEMO") == ()
    assert mongo_repository.load_state() == ((), ())


def test_reset_clears_orders_trades_and_saved_benchmarks(mongo_repository):
    service = SimulatorService(mongo_repository, {"DEMO"})
    service.place_order("DEMO", Side.BUY, 100, 1)
    service.run_benchmark(order_count=5, parser_iterations=5)
    assert service.latest_benchmark() is not None

    service.reset()

    assert service.list_orders() == ()
    assert service.list_trades() == ()
    assert service.latest_benchmark() is None
    assert mongo_repository.orders.count_documents({}) == 0
    assert mongo_repository.trades.count_documents({}) == 0


def test_repository_replays_reset_marker_without_resurrecting_old_history(mongo_repository):
    service = SimulatorService(mongo_repository, {"DEMO"})
    service.place_order("DEMO", Side.SELL, 100, 2)
    service.reset()

    recovered = SimulatorService(mongo_repository, {"DEMO"})

    assert recovered.list_orders() == ()
    assert recovered.list_trades() == ()
    assert mongo_repository.operations.count_documents({"kind": "reset"}) == 1


def test_benchmark_timestamp_is_persisted_as_a_datetime(mongo_repository):
    timestamp = datetime.now(timezone.utc)
    mongo_repository.save_benchmark("benchmark-1", timestamp, 10, 20, {"synthetic": True})

    latest = mongo_repository.latest_benchmark()

    assert latest is not None
    assert latest["created_at"].replace(tzinfo=timezone.utc) == timestamp.replace(microsecond=(timestamp.microsecond // 1000) * 1000)
