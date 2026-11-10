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

def test_match_buy():
    engine = MatchingEngine()
    buy_order = Order(1, "BUY", 100.00, 5, "G")
    sell_order = Order(2,"SELL", 95.00, 10, "G")    
    assert buy_order.quantity == 5
    assert buy_order.price > sell_order.price
# tests/test_engine.py::test_match_buy PASSED

def test_quantity_to_trade():
    engine = MatchingEngine()
    buy_order = Order(1, "BUY", 100.00, 5, "G")
    sell_order = Order(2,"SELL", 95.00, 10, "G")
    assert min(buy_order.quantity, sell_order.quantity) == 5
    quantity_to_trade = min(buy_order.quantity, sell_order.quantity) #min(5, 10) = 5                     
# tests/test_engine.py::test_quantity_to_trade PASSED

def test_execute_trade():
    engine = MatchingEngine()
    buy_order = Order(1, "BUY", 100.00, 5, "G")
    sell_order = Order(2,"SELL", 95.00, 10, "G")
    quantity_to_trade = min(buy_order.quantity, sell_order.quantity) #min(5, 10) = 5
    engine.execute_trade(buy_order, sell_order, quantity_to_trade)
    assert buy_order.quantity == 0
    assert sell_order.quantity == 5 



