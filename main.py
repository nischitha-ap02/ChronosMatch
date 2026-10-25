"""Run a small ChronosMatch demonstration from the project root."""

from app import MatchingEngine, NewOrder, Side


def main() -> None:
    engine = MatchingEngine()
    engine.submit_order(
        NewOrder(order_id="ask-1", side=Side.SELL, price_ticks=10_125, quantity=4, symbol="DEMO")
    )
    result = engine.submit_order(
        NewOrder(order_id="bid-1", side=Side.BUY, price_ticks=10_130, quantity=2, symbol="DEMO")
    )

    print("Trades:")
    for trade in result.trades:
        print(
            f"  {trade.trade_id}: {trade.quantity} {trade.symbol} "
            f"at {trade.price_ticks} ticks "
            f"(maker={trade.maker_order_id}, taker={trade.taker_order_id})"
        )

    print("Remaining book:")
    book = engine.snapshot("DEMO")
    for level in book.bids:
        print(f"  BID {level.price_ticks}: {level.total_quantity} ({', '.join(level.order_ids)})")
    for level in book.asks:
        print(f"  ASK {level.price_ticks}: {level.total_quantity} ({', '.join(level.order_ids)})")


if __name__ == "__main__":
    main()
