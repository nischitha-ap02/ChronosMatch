import pytest
import time
from app.order import Order

def test_create_order():
    order = Order(1, "BUY", 150.50, 10, "APPLE")

    assert order.order_id == 1
    assert order.side == "BUY"
    assert order.price == 150.50
    assert order.quantity == 10
    assert order.symbol == "APPLE"

def test_buy_side_converts_to_uppercase():
    order = Order(2, "buy", 100.0, 5, "GOOGLE")

    assert order.side == "BUY"

def test_sell_side_converts_to_uppercase():
    order = Order(3, "sell", 100.0, 5, "MICROSOFT")

    assert order.side == "SELL"

def test_invalid_side():
    with pytest.raises(ValueError):
        Order(4, "HOLD", 200.0, 15, "amazon")
        assert str(e.value) == "Side must be BUY or SELL"

def test_invalid_price_and_quantity():
    with pytest.raises(ValueError):
        Order(5, "BUY", 0, 0, "TSLA")

def test_invalid_symbol():
    order = Order(6, "BUY", 100.0, 5, " tata ")
    assert order.symbol == "TATA"
        

def test_timestamp():
    before = time.time()

    order = Order(7, "BUY", 100.0, 5, "APPLE")

    after = time.time()

    assert before <= order.timestamp <= after




# OUTPUT:
#tests/test_order.py::test_create_order PASSED                                                                                         [ 14%]
#tests/test_order.py::test_buy_side_converts_to_uppercase PASSED                                                                       [ 28%]
#tests/test_order.py::test_sell_side_converts_to_uppercase PASSED                                                                      [ 42%]
#tests/test_order.py::test_invalid_side PASSED                                                                                         [ 57%]
#tests/test_order.py::test_invalid_price_and_quantity PASSED                                                                           [ 71%]
#tests/test_order.py::test_invalid_symbol PASSED                                                                                       [ 85%]
#tests/test_order.py::test_timestamp PASSED                                                                                            [100%]                                            
