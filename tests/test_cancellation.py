from app import MatchingEngine, NewOrder, OrderStatus, Side


def test_cancel_active_order_removes_it_from_book():
    engine = MatchingEngine()
    engine.submit_order(NewOrder("ask", Side.SELL, 100, 4))

    result = engine.cancel_order("ask")

    assert result.canceled is True
    assert result.order.status is OrderStatus.CANCELED
    assert result.order.remaining_quantity == 4
    assert engine.snapshot().asks == ()
    assert engine.get_order("ask").status is OrderStatus.CANCELED


def test_cancel_partially_filled_order_cancels_only_remaining_quantity():
    engine = MatchingEngine()
    engine.submit_order(NewOrder("ask", Side.SELL, 100, 5))
    engine.submit_order(NewOrder("bid", Side.BUY, 100, 2))

    result = engine.cancel_order("ask")

    assert result.canceled is True
    assert result.order.filled_quantity == 2
    assert result.order.remaining_quantity == 3
    assert result.order.status is OrderStatus.CANCELED
    next_bid = engine.submit_order(NewOrder("next-bid", Side.BUY, 100, 3))
    assert next_bid.trades == ()


def test_unknown_and_terminal_orders_cannot_be_canceled():
    engine = MatchingEngine()
    assert engine.cancel_order("missing").reason == "unknown_order"

    engine.submit_order(NewOrder("ask", Side.SELL, 100, 1))
    engine.submit_order(NewOrder("bid", Side.BUY, 100, 1))
    result = engine.cancel_order("ask")
    assert result.canceled is False
    assert result.reason == "order_not_active"
    assert result.order.status is OrderStatus.FILLED


def test_canceled_order_does_not_block_fifo_queue():
    engine = MatchingEngine()
    engine.submit_order(NewOrder("first", Side.SELL, 100, 2))
    engine.submit_order(NewOrder("second", Side.SELL, 100, 2))
    engine.cancel_order("first")

    result = engine.submit_order(NewOrder("bid", Side.BUY, 100, 1))
    assert len(result.trades) == 1
    assert result.trades[0].maker_order_id == "second"
