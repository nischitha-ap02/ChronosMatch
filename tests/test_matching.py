from app import MatchingEngine, NewOrder, OrderStatus, Side


def order(order_id, side, price, quantity, symbol="DEFAULT"):
    return NewOrder(order_id, side, price, quantity, symbol)


def test_non_crossing_orders_rest_without_a_match():
    engine = MatchingEngine()
    engine.submit_order(order("bid", Side.BUY, 99, 5))
    result = engine.submit_order(order("ask", Side.SELL, 100, 3))

    assert result.trades == ()
    assert result.order.status is OrderStatus.OPEN
    book = engine.snapshot()
    assert [(level.price_ticks, level.total_quantity) for level in book.bids] == [(99, 5)]
    assert [(level.price_ticks, level.total_quantity) for level in book.asks] == [(100, 3)]


def test_crossing_orders_fully_match_at_resting_order_price():
    engine = MatchingEngine()
    engine.submit_order(order("resting-ask", Side.SELL, 100, 3))
    result = engine.submit_order(order("incoming-bid", Side.BUY, 105, 3))

    assert result.order.status is OrderStatus.FILLED
    assert result.order.remaining_quantity == 0
    assert len(result.trades) == 1
    trade = result.trades[0]
    assert (trade.maker_order_id, trade.taker_order_id) == ("resting-ask", "incoming-bid")
    assert (trade.price_ticks, trade.quantity) == (100, 3)
    assert engine.snapshot().asks == ()


def test_partial_fill_updates_resting_order():
    engine = MatchingEngine()
    resting = engine.submit_order(order("ask", Side.SELL, 100, 5)).order
    result = engine.submit_order(order("bid", Side.BUY, 100, 2))

    assert len(result.trades) == 1
    assert result.trades[0].quantity == 2
    assert result.order.status is OrderStatus.FILLED
    current_ask = engine.get_order("ask")
    assert current_ask is not None
    assert current_ask.status is OrderStatus.PARTIALLY_FILLED
    assert current_ask.filled_quantity == 2
    assert current_ask.remaining_quantity == 3
    assert resting.remaining_quantity == 5


def test_incoming_order_rests_unfilled_quantity_after_partial_match():
    engine = MatchingEngine()
    engine.submit_order(order("ask", Side.SELL, 100, 2))

    result = engine.submit_order(order("bid", Side.BUY, 101, 5))

    assert [(trade.price_ticks, trade.quantity) for trade in result.trades] == [(100, 2)]
    assert result.order.status is OrderStatus.PARTIALLY_FILLED
    assert result.order.filled_quantity == 2
    assert result.order.remaining_quantity == 3
    assert engine.snapshot().bids[0].order_ids == ("bid",)


def test_buy_order_matches_lowest_ask_first():
    engine = MatchingEngine()
    engine.submit_order(order("ask-101", Side.SELL, 101, 2))
    engine.submit_order(order("ask-100", Side.SELL, 100, 2))

    result = engine.submit_order(order("bid", Side.BUY, 105, 3))

    assert [(trade.price_ticks, trade.quantity) for trade in result.trades] == [(100, 2), (101, 1)]
    assert [(level.price_ticks, level.total_quantity) for level in engine.snapshot().asks] == [(101, 1)]


def test_sell_order_matches_highest_bid_first():
    engine = MatchingEngine()
    engine.submit_order(order("bid-99", Side.BUY, 99, 2))
    engine.submit_order(order("bid-100", Side.BUY, 100, 2))

    result = engine.submit_order(order("ask", Side.SELL, 98, 3))

    assert [(trade.maker_order_id, trade.price_ticks, trade.quantity) for trade in result.trades] == [
        ("bid-100", 100, 2),
        ("bid-99", 99, 1),
    ]
    assert [(level.price_ticks, level.total_quantity) for level in engine.snapshot().bids] == [(99, 1)]


def test_fifo_time_priority_at_the_same_price():
    engine = MatchingEngine()
    engine.submit_order(order("first", Side.SELL, 100, 2))
    engine.submit_order(order("second", Side.SELL, 100, 2))

    result = engine.submit_order(order("bid", Side.BUY, 100, 3))

    assert [trade.maker_order_id for trade in result.trades] == ["first", "second"]
    assert [trade.quantity for trade in result.trades] == [2, 1]
    assert engine.get_order("first").status is OrderStatus.FILLED
    assert engine.get_order("second").remaining_quantity == 1
