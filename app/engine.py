from app.order import Order

class MatchingEngine:
    def __init__(self):
        #store buy orders
        self.buy_orders = []
        #store sell orders
        self.sell_orders = []
        #store Completed trades
        self.trades = []
        self.trade_id = 1

    def submit_order(self, order):
        if order.side == "BUY":
            self.match_buy(order)
        else:
            self.match_sell(order)
#BUY Matching with Total Budget
    
    def match_buy(self, buy):
        while buy.quantity > 0 and self.sell_orders:
            self.sell_orders.sort(
                key=lambda x: (x.price, x.timestamp)
            )
            sell = self.sell_orders[0]
            if buy.price < sell.price:
                break
            #calculate matching quantity
            quantity_to_trade = min(
                buy.quantity, 
                sell.quantity
                )
            if quantity_to_trade <= 0:
                break
            self.execute_trade(buy, sell)
            budget -= quantity_to_trade * sell.price
            if sell.quantity == 0:
                self.sell_orders.pop(0)
            if buy.quantity > 0:
                self.buy_orders.append(buy)

