
from src.order_book import OrderBook


def main():
    book = OrderBook()

    print("=" * 45)
    print("       CHRONOSMATCH TRADING ENGINE")
    print("=" * 45)

    print("\n1. Submitting BUY order: 5 shares at Rs. 100")
    book.submit_order("B1", "BUY", 100, 5)

    print("2. Submitting SELL order: 3 shares at Rs. 100")
    trades = book.submit_order("S1", "SELL", 100, 3)

    print("\n--- EXECUTED TRADES ---")
    if trades:
        for trade in trades:
            print(
                f"Trade: BUY {trade.buy_order_id} matched with "
                f"SELL {trade.sell_order_id} | "
                f"Price: Rs. {trade.price} | "
                f"Quantity: {trade.quantity}"
            )
    else:
        print("No trades executed.")

    print("\n--- REMAINING ORDER BOOK ---")
    print(f"Open BUY orders: {len(book.buys)}")
    for order in book.buys:
        print(
            f"Order {order.order_id}: "
            f"{order.quantity} shares at Rs. {order.price}"
        )

    print(f"Open SELL orders: {len(book.sells)}")
    for order in book.sells:
        print(
            f"Order {order.order_id}: "
            f"{order.quantity} shares at Rs. {order.price}"
        )

    print("\nSimulation complete.")


if __name__ == "__main__":
    main()
