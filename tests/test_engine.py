import pytest
from app.order import Order
from app.engine import MatchingEngine

def test_create_matching_engine():
    engine = MatchingEngine()
    assert engine.buy_orders == []
    assert engine.sell_orders == []
    assert engine.trades == []
    assert engine.trade_id == 1
# tests/test_engine.py::test_create_matching_engine PASSED

def test_submit_order():
    engine = MatchingEngine()
    order = Order(1, "Buy", 100.00, 5, "G")
    engine.submit_order(order)
    assert order.side in ("BUY", "SELL")
#tests/test_engine.py::test_submit_order PASSED

