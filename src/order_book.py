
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
    """Price-time-priority order book with reduced trade-history scanning."""

    def __init__(self):
        self.buys = []
        self.sells = []
        self.trades = []
        self.order_ids = set()
        self.sequence = 0

    def submit_order(self, order_id, side, price, quantity):
        if not isinstance(side, str):
            raise ValueError("Side must be BUY or SELL")

        side = side.upper()

        if not order_id or order_id in self.order_ids:
            raise ValueError("Order ID must be unique and non-empty")

        if side not in ("BUY", "SELL"):
            raise ValueError("Side must be BUY or SELL")

        if (
            not isinstance(price, int)
            or isinstance(price, bool)
            or price <= 0
            or not isinstance(quantity, int)
            or isinstance(quantity, bool)
            or quantity <= 0
        ):
            raise ValueError("Price and quantity must be positive integers")

        first_trade_index = len(self.trades)

        self.order_ids.add(order_id)
        self.sequence += 1

        incoming = Order(
            order_id, side, price, quantity, self.sequence
        )

        opposite = self.sells if side == "BUY" else self.buys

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

            traded = min(incoming.quantity, resting.quantity)

            self.trades.append(
                Trade(
                    buy_order_id=(
                        incoming.order_id
                        if side == "BUY"
                        else resting.order_id
                    ),
                    sell_order_id=(
                        resting.order_id
                        if side == "BUY"
                        else incoming.order_id
                    ),
                    price=resting.price,
                    quantity=traded,
                )
            )

            incoming.quantity -= traded
            resting.quantity -= traded

            if resting.quantity == 0:
                opposite.pop(0)

        if incoming.quantity > 0:
            own_book = self.buys if side == "BUY" else self.sells
            own_book.append(incoming)

        return self.trades[first_trade_index:]
