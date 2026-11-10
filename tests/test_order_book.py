
import unittest

from src.order_book import OrderBook


class TestOrderBook(unittest.TestCase):

    def test_matching_orders_create_trade(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 5)
        trades = book.submit_order("S1", "SELL", 100, 3)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].price, 100)
        self.assertEqual(trades[0].quantity, 3)

    def test_partial_fill_keeps_remaining_quantity(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 10)
        book.submit_order("S1", "SELL", 100, 4)

        self.assertEqual(len(book.buys), 1)
        self.assertEqual(book.buys[0].quantity, 6)

    def test_partial_fill_keeps_remaining_sell_quantity(self):
        book = OrderBook()
        book.submit_order("S1", "SELL", 100, 10)
        book.submit_order("B1", "BUY", 100, 4)

        self.assertEqual(len(book.sells), 1)
        self.assertEqual(book.sells[0].order_id, "S1")
        self.assertEqual(book.sells[0].quantity, 6)

    def test_non_matching_orders_remain_open(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 90, 5)
        book.submit_order("S1", "SELL", 100, 5)

        self.assertEqual(len(book.trades), 0)
        self.assertEqual(len(book.buys), 1)
        self.assertEqual(len(book.sells), 1)

    def test_best_price_is_matched_first(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 2)
        book.submit_order("B2", "BUY", 105, 2)
        trades = book.submit_order("S1", "SELL", 95, 1)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].buy_order_id, "B2")
        self.assertEqual(trades[0].price, 105)

    def test_invalid_order_is_rejected(self):
        book = OrderBook()
        with self.assertRaises(ValueError):
            book.submit_order("B1", "BUY", 100, 0)

    def test_fifo_priority_for_same_price(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 2)
        book.submit_order("B2", "BUY", 100, 2)
        trades = book.submit_order("S1", "SELL", 100, 1)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].buy_order_id, "B1")
        self.assertEqual(trades[0].quantity, 1)

    def test_fifo_priority_for_same_sell_price(self):
        book = OrderBook()
        book.submit_order("S1", "SELL", 100, 2)
        book.submit_order("S2", "SELL", 100, 2)

        trades = book.submit_order("B1", "BUY", 100, 1)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].sell_order_id, "S1")
        self.assertEqual(trades[0].quantity, 1)

        self.assertEqual(len(book.sells), 2)
        self.assertEqual(book.sells[0].order_id, "S1")
        self.assertEqual(book.sells[0].quantity, 1)

    def test_duplicate_order_id_is_rejected(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 5)

        with self.assertRaises(ValueError):
            book.submit_order("B1", "BUY", 101, 2)

    def test_invalid_order_side_is_rejected(self):
        book = OrderBook()
        with self.assertRaises(ValueError):
            book.submit_order("X1", "INVALID", 100, 5)

    def test_negative_price_is_rejected(self):
        book = OrderBook()
        with self.assertRaises(ValueError):
            book.submit_order("B1", "BUY", -100, 5)

    def test_fully_filled_order_is_removed_from_book(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 5)
        trades = book.submit_order("S1", "SELL", 100, 5)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].quantity, 5)
        self.assertEqual(len(book.buys), 0)
        self.assertEqual(len(book.sells), 0)

    def test_float_price_is_rejected(self):
        book = OrderBook()
        with self.assertRaises(ValueError):
            book.submit_order("B1", "BUY", 100.5, 5)

    def test_float_quantity_is_rejected(self):
        book = OrderBook()
        with self.assertRaises(ValueError):
            book.submit_order("B1", "BUY", 100, 2.5)

    def test_non_string_side_is_rejected(self):
        book = OrderBook()
        with self.assertRaises(ValueError):
            book.submit_order("B1", None, 100, 5)

    def test_one_order_matches_multiple_resting_orders(self):
        book = OrderBook()
        book.submit_order("S1", "SELL", 100, 3)
        book.submit_order("S2", "SELL", 100, 3)

        trades = book.submit_order("B1", "BUY", 100, 5)

        self.assertEqual(len(trades), 2)
        self.assertEqual(trades[0].sell_order_id, "S1")
        self.assertEqual(trades[0].quantity, 3)
        self.assertEqual(trades[1].sell_order_id, "S2")
        self.assertEqual(trades[1].quantity, 2)

        self.assertEqual(len(book.sells), 1)
        self.assertEqual(book.sells[0].order_id, "S2")
        self.assertEqual(book.sells[0].quantity, 1)

    def test_one_sell_order_matches_multiple_buy_orders(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 105, 3)
        book.submit_order("B2", "BUY", 100, 3)

        trades = book.submit_order("S1", "SELL", 95, 5)

        self.assertEqual(len(trades), 2)
        self.assertEqual(trades[0].buy_order_id, "B1")
        self.assertEqual(trades[0].quantity, 3)
        self.assertEqual(trades[1].buy_order_id, "B2")
        self.assertEqual(trades[1].quantity, 2)

        self.assertEqual(len(book.buys), 1)
        self.assertEqual(book.buys[0].order_id, "B2")
        self.assertEqual(book.buys[0].quantity, 1)
        self.assertEqual(len(book.sells), 0)

    def test_best_sell_price_is_matched_first(self):
        book = OrderBook()
        book.submit_order("S1", "SELL", 105, 2)
        book.submit_order("S2", "SELL", 100, 2)

        trades = book.submit_order("B1", "BUY", 110, 1)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].sell_order_id, "S2")
        self.assertEqual(trades[0].price, 100)
        self.assertEqual(trades[0].quantity, 1)

    def test_best_buy_price_is_matched_first(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 105, 2)
        book.submit_order("B2", "BUY", 100, 2)

        trades = book.submit_order("S1", "SELL", 95, 1)

        self.assertEqual(len(trades), 1)
        self.assertEqual(trades[0].buy_order_id, "B1")
        self.assertEqual(trades[0].price, 105)
        self.assertEqual(trades[0].quantity, 1)

        self.assertEqual(len(book.buys), 2)
        self.assertEqual(book.buys[0].order_id, "B1")
        self.assertEqual(book.buys[0].quantity, 1)

    # Order cancellation tests

    def test_cancel_open_buy_order(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 5)

        result = book.cancel_order("B1")

        self.assertTrue(result)
        self.assertEqual(len(book.buys), 0)
        self.assertNotIn("B1", book.order_ids)

    def test_cancel_open_sell_order(self):
        book = OrderBook()
        book.submit_order("S1", "SELL", 100, 5)

        result = book.cancel_order("S1")

        self.assertTrue(result)
        self.assertEqual(len(book.sells), 0)
        self.assertNotIn("S1", book.order_ids)

    def test_cancel_nonexistent_order(self):
        book = OrderBook()

        result = book.cancel_order("UNKNOWN")

        self.assertFalse(result)

    def test_cancelled_order_id_can_be_reused(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 5)

        self.assertTrue(book.cancel_order("B1"))

        book.submit_order("B1", "BUY", 105, 3)

        self.assertEqual(len(book.buys), 1)
        self.assertEqual(book.buys[0].order_id, "B1")
        self.assertEqual(book.buys[0].price, 105)

    # Order book summary tests

    def test_summary_returns_best_prices_and_total_quantities(self):
        book = OrderBook()

        book.submit_order("B1", "BUY", 100, 5)
        book.submit_order("B2", "BUY", 105, 3)
        book.submit_order("S1", "SELL", 110, 4)
        book.submit_order("S2", "SELL", 108, 6)

        summary = book.get_summary()

        self.assertEqual(summary["best_buy_price"], 105)
        self.assertEqual(summary["best_sell_price"], 108)
        self.assertEqual(summary["total_buy_quantity"], 8)
        self.assertEqual(summary["total_sell_quantity"], 10)

    def test_summary_for_empty_order_book(self):
        book = OrderBook()

        summary = book.get_summary()

        self.assertIsNone(summary["best_buy_price"])
        self.assertIsNone(summary["best_sell_price"])
        self.assertEqual(summary["total_buy_quantity"], 0)
        self.assertEqual(summary["total_sell_quantity"], 0)

    def test_summary_after_partial_execution(self):
        book = OrderBook()

        book.submit_order("B1", "BUY", 100, 10)
        book.submit_order("S1", "SELL", 100, 4)

        summary = book.get_summary()

        self.assertEqual(summary["total_buy_quantity"], 6)
        self.assertEqual(summary["total_sell_quantity"], 0)
        self.assertEqual(summary["best_buy_price"], 100)
        self.assertIsNone(summary["best_sell_price"])

    # Open order retrieval tests

    def test_get_all_open_orders(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 5)
        book.submit_order("S1", "SELL", 110, 3)

        orders = book.get_open_orders()

        self.assertEqual(len(orders), 2)
        self.assertEqual(
            {order.order_id for order in orders},
            {"B1", "S1"},
        )

    def test_get_only_open_buy_orders(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 5)
        book.submit_order("S1", "SELL", 110, 3)

        orders = book.get_open_orders("BUY")

        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0].order_id, "B1")

    def test_get_only_open_sell_orders(self):
        book = OrderBook()
        book.submit_order("B1", "BUY", 100, 5)
        book.submit_order("S1", "SELL", 110, 3)

        orders = book.get_open_orders("SELL")

        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0].order_id, "S1")

    def test_invalid_side_for_open_orders_is_rejected(self):
        book = OrderBook()

        with self.assertRaises(ValueError):
            book.get_open_orders("INVALID")


if __name__ == "__main__":
    unittest.main()
