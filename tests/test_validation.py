import pytest

from app import MatchingEngine, NewOrder, Side


@pytest.mark.parametrize(
    "order_request",
    [
        NewOrder("", Side.BUY, 100, 1),
        NewOrder("bad-price-zero", Side.BUY, 0, 1),
        NewOrder("bad-price-negative", Side.BUY, -1, 1),
        NewOrder("bad-price-float", Side.BUY, 1.5, 1),
        NewOrder("bad-quantity-zero", Side.BUY, 100, 0),
        NewOrder("bad-quantity-negative", Side.BUY, 100, -1),
        NewOrder("bad-quantity-float", Side.BUY, 100, 1.5),
        NewOrder("bad-symbol", Side.BUY, 100, 1, symbol="  "),
        NewOrder("bad-side", "BUY", 100, 1),
    ],
)
def test_invalid_orders_are_rejected(order_request):
    engine = MatchingEngine()
    with pytest.raises(ValueError):
        engine.submit_order(order_request)
    assert engine.snapshot(order_request.symbol).bids == ()
    assert engine.snapshot(order_request.symbol).asks == ()


def test_order_ids_cannot_be_reused_even_after_cancellation():
    engine = MatchingEngine()
    request = NewOrder("same-id", Side.BUY, 100, 1)
    engine.submit_order(request)
    engine.cancel_order("same-id")

    with pytest.raises(ValueError, match="already been used"):
        engine.submit_order(request)


def test_boolean_price_and_quantity_are_not_accepted_as_integers():
    engine = MatchingEngine()
    with pytest.raises(ValueError):
        engine.submit_order(NewOrder("bool-price", Side.BUY, True, 1))
    with pytest.raises(ValueError):
        engine.submit_order(NewOrder("bool-quantity", Side.BUY, 100, True))
