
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
        side = side.upper()

        if not order_id or order_id in self.order_ids:
            raise ValueError("Order ID must be unique and non-empty")

        if side not in ("BUY", "SELL"):
            raise ValueError("Side must be BUY or SELL")

        if price <= 0 or quantity <= 0:
            raise ValueError("Price and quantity must be positive")

        self.order_ids.add(order_id)
        self.sequence += 1

        incoming = Order(
            order_id, side, price, quantity, self.sequence
        )

        opposite = self.sells if side == "BUY" else self.buys

        # Best price first; earlier orders win ties.
        opposite.sort(
            key=lambda o: (
                o.price if side == "BUY" else -o.price,
                o.sequence,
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

            # Execute at the resting order's price.
            trade = Trade(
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

            self.trades.append(trade)
            incoming.quantity -= traded
            resting.quantity -= traded

            if resting.quantity == 0:
                opposite.pop(0)

        if incoming.quantity > 0:
            own_book = self.buys if side == "BUY" else self.sells
            own_book.append(incoming)

        return [
            trade for trade in self.trades
            if trade.buy_order_id == order_id
            or trade.sell_order_id == order_id
        ]
