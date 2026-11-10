
from dataclasses import dataclass


@dataclass
class Order:
    order_id: str
    side: str
    price: int
    quantity: int
    sequence: int


@dataclass
class Trade:
    buy_order_id: str
    sell_order_id: str
    price: int
    quantity: int


class OrderBook:
    """A simple price-time-priority order book."""

    def __init__(self):
        self.buys = []
        self.sells = []
        self.trades = []
        self.order_ids = set()
        self.sequence = 0

    def submit_order(self, order_id, side, price, quantity):
        # Validate the order before processing it.
        if not isinstance(order_id, str) or not order_id.strip():
            raise ValueError("Order ID must be a non-empty string")

        if order_id in self.order_ids:
            raise ValueError("Order ID must be unique and non-empty")

        if not isinstance(side, str) or side.upper() not in ("BUY", "SELL"):
            raise ValueError("Side must be BUY or SELL")

        if type(price) is not int or price <= 0:
            raise ValueError("Price must be a positive integer")

        if type(quantity) is not int or quantity <= 0:
            raise ValueError("Quantity must be a positive integer")

        side = side.upper()
        first_trade_index = len(self.trades)

        self.order_ids.add(order_id)
        self.sequence += 1

        incoming = Order(
            order_id,
            side,
            price,
            quantity,
            self.sequence,
        )

        opposite = self.sells if side == "BUY" else self.buys

        # Best price first; FIFO for orders at the same price.
        opposite.sort(
            key=lambda order: (
                order.price if side == "BUY" else -order.price,
                order.sequence,
            )
        )

        while incoming.quantity > 0 and opposite:
            resting = opposite[0]

            crosses = (
                incoming.price >= resting.price
                if side == "BUY"
                else incoming.price <= resting.price
            )

            if not crosses:
                break

            traded_quantity = min(incoming.quantity, resting.quantity)

            trade = Trade(
                buy_order_id=(
                    incoming.order_id if side == "BUY"
                    else resting.order_id
                ),
                sell_order_id=(
                    resting.order_id if side == "BUY"
                    else incoming.order_id
                ),
                price=resting.price,
                quantity=traded_quantity,
            )

            self.trades.append(trade)
            incoming.quantity -= traded_quantity
            resting.quantity -= traded_quantity

            if resting.quantity == 0:
                opposite.pop(0)

        if incoming.quantity > 0:
            own_book = self.buys if side == "BUY" else self.sells
            own_book.append(incoming)

        return self.trades[first_trade_index:]

    def cancel_order(self, order_id):
        """Cancel an open order by its ID."""

        for order in self.buys:
            if order.order_id == order_id:
                self.buys.remove(order)
                self.order_ids.remove(order_id)
                return True

        for order in self.sells:
            if order.order_id == order_id:
                self.sells.remove(order)
                self.order_ids.remove(order_id)
                return True

        return False

    def get_summary(self):
        """Return a summary of pending buy and sell orders."""

        return {
            "best_buy_price": max(
                (order.price for order in self.buys),
                default=None,
            ),
            "best_sell_price": min(
                (order.price for order in self.sells),
                default=None,
            ),
            "total_buy_quantity": sum(
                order.quantity for order in self.buys
            ),
            "total_sell_quantity": sum(
                order.quantity for order in self.sells
            ),
        }

    def get_open_orders(self, side=None):
        """Return pending orders, optionally filtered by side."""

        if side is None:
            return list(self.buys) + list(self.sells)

        if not isinstance(side, str) or side.upper() not in ("BUY", "SELL"):
            raise ValueError("Side must be BUY or SELL")

        if side.upper() == "BUY":
            return list(self.buys)

        return list(self.sells)


if __name__ == "__main__":
    pass
