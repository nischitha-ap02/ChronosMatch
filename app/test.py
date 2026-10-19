import pytest
from order import Order

def test_create_order():
    order = Order(1, "BUY", 150.50, 10)

    assert order.order_id == 1
    assert order.side == "BUY"
    assert order.price == 150.50
    assert order.quantity == 10