import pytest
from app.order import Order

def test_create_order():
    order = Order(1, "BUY", 150.50, 10)

    assert order.order_id == 1
    assert order.side == "BUY"
    assert order.price == 150.50
    assert order.quantity == 10

def test_buy_side_converts_to_uppercase():
    order = Order(2, "buy", 100.0, 5)

    assert order.side == "BUY"

def test_sell_side_converts_to_uppercase():
    order = Order(3, "sell", 100.0, 5)

    assert order.side == "SELL"

def test_invalid_side():
    with pytest.raises(ValueError):
        Order(4, "HOLD", 200.0, 15)

def test_invalid_price_and_quantity():
    with pytest.raises(ValueError):
        Order(5, "BUY", 0, 0)


def test_timestamp():
    before = time.time()

    order = Order(
        order_id=1,
        side="BUY",
        price=100,
        quantity=10
    )

    after = time.time()

    assert before <= order.timestamp <= after


# OUTPUT:
# app/test.py::test_create_order PASSED                                                                                                 [ 16%]
# app/test.py::test_buy_side_converts_to_uppercase PASSED                                                                               [ 33%]
# app/test.py::test_sell_side_converts_to_uppercase PASSED                                                                              [ 50%]
# app/test.py::test_invalid_side PASSED                                                                                                 [ 66%]
# app/test.py::test_invalid_price PASSED                                                                                                [ 83%]
# app/test.py::test_invalid_quantity PASSED                                             
