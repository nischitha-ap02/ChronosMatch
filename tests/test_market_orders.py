import pytest

from app import MatchingEngine, NewOrder, OrderStatus, OrderType, Side


def limit(order_id, side, price, quantity):
    return NewOrder(order_id, side, price, quantity)


def market(order_id, side, quantity):
    return NewOrder(order_id, side, 0, quantity, order_type=OrderType.MARKET)


def test_market_buy_walks_the_book_at_each_makers_price():
    engine = MatchingEngine()
    engine.submit_order(limit("ask-100", Side.SELL, 100, 3))
    engine.submit_order(limit("ask-105", Side.SELL, 105, 4))

    result = engine.submit_order(market("mkt", Side.BUY, 5))

    assert result.order.status is OrderStatus.FILLED
    assert [(t.price_ticks, t.quantity) for t in result.trades] == [(100, 3), (105, 2)]
    assert engine.snapshot().asks[0].total_quantity == 2


def test_market_sell_matches_best_bid_first():
    engine = MatchingEngine()
    engine.submit_order(limit("bid-99", Side.BUY, 99, 2))
    engine.submit_order(limit("bid-101", Side.BUY, 101, 2))

    result = engine.submit_order(market("mkt", Side.SELL, 3))

    assert [(t.price_ticks, t.quantity) for t in result.trades] == [(101, 2), (99, 1)]


def test_unfilled_market_remainder_is_canceled_and_never_rests():
    engine = MatchingEngine()
    engine.submit_order(limit("ask", Side.SELL, 100, 2))

    result = engine.submit_order(market("mkt", Side.BUY, 5))

    assert result.order.status is OrderStatus.CANCELED
    assert result.order.filled_quantity == 2
    assert result.order.remaining_quantity == 3
    assert result.order.order_type is OrderType.MARKET
    book = engine.snapshot()
    assert book.bids == () and book.asks == ()


def test_market_order_into_empty_book_is_canceled_with_no_trades():
    engine = MatchingEngine()

    result = engine.submit_order(market("mkt", Side.SELL, 4))

    assert result.trades == ()
    assert result.order.status is OrderStatus.CANCELED
    assert engine.snapshot().bids == ()


def test_market_orders_reject_a_price_and_limit_orders_still_require_one():
    engine = MatchingEngine()
    with pytest.raises(ValueError):
        engine.submit_order(NewOrder("bad", Side.BUY, 100, 1, order_type=OrderType.MARKET))
    with pytest.raises(ValueError):
        engine.submit_order(NewOrder("bad2", Side.BUY, 0, 1))


def test_market_order_survives_clone_and_restore():
    engine = MatchingEngine()
    engine.submit_order(limit("ask", Side.SELL, 100, 1))
    engine.submit_order(market("mkt", Side.BUY, 3))

    copy = engine.clone()

    assert copy.get_order("mkt").order_type is OrderType.MARKET
    assert copy.get_order("mkt").status is OrderStatus.CANCELED


def test_market_order_api_and_persistence(mongo_repository):
    from fastapi.testclient import TestClient
    from app.web import create_app

    application = create_app(repository=mongo_repository, supported_symbols={"DEMO"})
    with TestClient(application) as client:
        client.post("/api/auth/signup", json={
            "display_name": "Mia", "email": "mia@example.com", "password": "long-password-1"})
        assert client.post("/api/orders", json={
            "symbol": "DEMO", "side": "sell", "price_ticks": 10100, "quantity": 5}).status_code == 201

        # price with a market order, and a limit order without a price, are both invalid
        assert client.post("/api/orders", json={
            "symbol": "DEMO", "side": "buy", "order_type": "market",
            "price_ticks": 10100, "quantity": 1}).status_code == 422
        assert client.post("/api/orders", json={
            "symbol": "DEMO", "side": "buy", "quantity": 1}).status_code == 422

        response = client.post("/api/orders", json={
            "symbol": "DEMO", "side": "buy", "order_type": "market", "quantity": 8})
        assert response.status_code == 201
        body = response.json()
        assert body["order"]["order_type"] == "market"
        assert body["order"]["status"] == "canceled"
        assert body["order"]["filled_quantity"] == 5
        assert [(t["price_ticks"], t["quantity"]) for t in body["trades"]] == [(10100, 5)]

    # a fresh app on the same database rebuilds the market order from the log
    with TestClient(create_app(repository=mongo_repository, supported_symbols={"DEMO"})) as restarted:
        restarted.post("/api/auth/login", json={"email": "mia@example.com", "password": "long-password-1"})
        orders = restarted.get("/api/my/orders", params={"symbol": "DEMO"}).json()
        assert any(o["order_type"] == "market" and o["status"] == "canceled" for o in orders)
