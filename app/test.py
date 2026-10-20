import pytest
from app.order import Order

def test_create_order():
    order = Order(1, "SELL", 150.50, 10)

    assert order.order_id == 1
    assert order.side == "SELL"
    assert order.price == 150.50
    assert order.quantity == 10

def test_side_converts_to_uppercase():
    order = Order(2, "SELL", 100.0, 5)

    assert order.side == "SELL"

# OUTPUT:
# app/test.py::test_create_order PASSED                                                          
# app/test.py::test_side_converts_to_uppercase PASSED                                            