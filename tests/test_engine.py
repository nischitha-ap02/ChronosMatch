import pytest
from app.order import Order
from app.engine import MatchingEngine

def test_create_matching_engine():
    engine = MatchingEngine()
    assert engine.buy_orders == []
    assert engine.sell_orders == []
    assert engine.trades == []
# tests/test_engine.py::test_create_matching_engine PASSED

def test_create_buy_order():
    engine = MatchingEngine()
    order = Order(1, "BUY", 150.50, 10, "APPLE")
    engine.add_order(order)
    assert len(engine.buy_orders) == 1
    assert engine.buy_orders[0] == order

def test_create_sell_order():
    engine = MatchingEngine()
    order = Order(2, "SELL", 150.50, 10, "APPLE")
    engine.add_order(order)
    assert len(engine.sell_orders) == 1
    assert engine.sell_orders[0] == order