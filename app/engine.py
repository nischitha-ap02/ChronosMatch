from app.order import Order

class MatchingEngine:
    def __init__(self):
        self.buy_orders = []
        self.sell_orders = []
        self.trades = []
        self.next_trade_id = 1

    def add_order(self, order: Order):
        remaining = order.quantity
        new_trades = []

        opposite_orders = (
            self.sell_orders
            if order.side == "BUY"
            else self.buy_orders
        )

while remaining > 0 and opposite_orders:
            best = opposite_orders[0]

            if order.side == "BUY" and order.price < best.price:
                break

            if order.side == "SELL" and order.price > best.price:
                break

            matched_qty = min(remaining, best.quantity)