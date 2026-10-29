from app.order import Order

class MatchingEngine:
    def __init__(self):
        #store buy orders
        self.buy_orders = []
        #store sell orders
        self.sell_orders = []
        #store Completed trades
        self.trades = []

    def add_order(self, order: Order):

        # Remaining quantity to be matched
        remaining = order.quantity

        # If BUY, find SELL orders.
        # If SELL, find BUY orders
        opposite_orders = (
            self.sell_orders
            if order.side == "BUY"
            else self.buy_orders
        )

while remaining > 0 and opposite_orders:
            best = opposite_orders[0]

             # Check whether prices match
            if order.side == "BUY":
                if order.price < best["price"]:
                    break
            else:
                if order.price > best["price"]:
                    break
            
            quantity = min(
                remaining,
                best["quantity"]
            )

            # Create trade details
            trade = {
                "buy_order_id": (
                    order.order_id
                    if order.side == "BUY"
                    else best["order_id"]
                ),
                "sell_order_id": (
                    best["order_id"]
                    if order.side == "BUY"
                    else order.order_id
                ),
                "price": best["price"],
                "quantity": quantity
            }
           
