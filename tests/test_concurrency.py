from concurrent.futures import ThreadPoolExecutor

from app import MatchingEngine, NewOrder, OrderStatus, Side
from app.service import SimulatorService
from app.order import ACTIVE_STATUSES


def test_simultaneous_takers_conserve_quantity_and_keep_unique_trades():
    engine = MatchingEngine({"DEMO"})
    engine.submit_order(NewOrder("resting-ask", Side.SELL, 100, 100, "DEMO"))

    def submit(index):
        return engine.submit_order(NewOrder(f"buyer-{index}", Side.BUY, 100, 10, "DEMO"))

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(submit, range(10)))

    trades = [trade for result in results for trade in result.trades]
    resting = engine.get_order("resting-ask")
    assert resting is not None
    assert resting.status is OrderStatus.FILLED
    assert resting.remaining_quantity == 0
    assert sum(trade.quantity for trade in trades) == 100
    assert len({trade.trade_id for trade in trades}) == len(trades)
    assert len(trades) == 10
    assert all(result.order.status is OrderStatus.FILLED for result in results)
    assert engine.snapshot("DEMO").bids == ()
    assert engine.snapshot("DEMO").asks == ()


def test_engine_rejects_symbols_outside_its_allowlist():
    engine = MatchingEngine({"DEMO"})

    try:
        engine.submit_order(NewOrder("other", Side.BUY, 100, 1, "OTHER"))
    except ValueError as error:
        assert "unsupported symbol" in str(error)
    else:
        raise AssertionError("unsupported symbols must be rejected")


def test_concurrent_service_submissions_remain_consistent_after_restart(mongo_repository):
    service = SimulatorService(mongo_repository, {"DEMO"})
    resting = service.submit_order(NewOrder("resting", Side.SELL, 100, 100, "DEMO"))

    def submit(index):
        return service.place_order("DEMO", Side.BUY, 100, 10)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(submit, range(10)))

    restarted = SimulatorService(mongo_repository, {"DEMO"})
    orders = restarted.list_orders("DEMO")
    trades = restarted.list_trades("DEMO", limit=100)
    maker = restarted.get_order(resting.order.order_id)
    assert maker is not None and maker.status is OrderStatus.FILLED
    assert len(results) == 10
    assert sum(trade.quantity for trade in trades) == 100
    assert len({trade.trade_id for trade in trades}) == 10
    assert len({order.order_id for order in orders}) == 11
    assert not any(order.status in ACTIVE_STATUSES for order in orders)
