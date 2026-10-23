from app.order import Order

class MatchingEngine:
    def __init__(self):
        self.buy_orders = []
        self.sell_orders = []
        self.trades = []

    def add_order(self, order: Order):
        remaining = order.quantity

        opposite_orders = (
            self.sell_orders
            if order.side == "BUY"
            else self.buy_orders
        )