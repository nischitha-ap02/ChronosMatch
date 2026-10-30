import pytest
from app.order import Order
from app.engine import MatchingEngine

def test_create_matching_engine():
    engine = MatchingEngine()
    assert engine.buy_orders == []
    assert engine.sell_orders == []
    assert engine.trades == []
# tests/test_engine.py::test_create_matching_engine PASSED
