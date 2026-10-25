from app import MatchingEngine, NewOrder, Side


def test_symbols_have_independent_books_and_do_not_cross_match():
    engine = MatchingEngine()
    engine.submit_order(NewOrder("alpha-ask", Side.SELL, 100, 2, symbol="ALPHA"))
    result = engine.submit_order(NewOrder("beta-bid", Side.BUY, 110, 2, symbol="BETA"))

    assert result.trades == ()
    assert engine.snapshot("ALPHA").bids == ()
    assert engine.snapshot("ALPHA").asks[0].order_ids == ("alpha-ask",)
    assert engine.snapshot("BETA").asks == ()
    assert engine.snapshot("BETA").bids[0].order_ids == ("beta-bid",)
