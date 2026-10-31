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
        # TODO: Add your matching loop logic here to process matches 
        # against opposite_orders and update 'remaining'...

        # If there is still quantity left after matching (or no opposite orders exist),
        # add the order to the correct order book.
        if remaining > 0:
            order.quantity = remaining  # update in case of partial fills
            if order.side == "BUY":
                self.buy_orders.append(order)
            else:
                self.sell_orders.append(order)

           
