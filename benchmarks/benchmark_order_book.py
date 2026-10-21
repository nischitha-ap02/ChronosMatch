
import time
from src.order_book import OrderBook


def run_benchmark(number_of_orders=10_000):
    book = OrderBook()
    start = time.perf_counter()

    for i in range(number_of_orders):
        if i % 2 == 0:
            book.submit_order(f"B{i}", "BUY", 100, 1)
        else:
            book.submit_order(f"S{i}", "SELL", 101, 1)

    elapsed = time.perf_counter() - start
    orders_per_second = number_of_orders / elapsed

    print(f"Orders submitted: {number_of_orders:,}")
    print(f"Elapsed time: {elapsed:.6f} seconds")
    print(f"Throughput: {orders_per_second:,.0f} orders/second")
    print(f"Trades generated: {len(book.trades):,}")


if __name__ == "__main__":
    run_benchmark()
