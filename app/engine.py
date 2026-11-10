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

## BUY Matching
    
    def match_buy(self, buy: Order):
        while buy.quantity > 0 and self.sell_orders:
            self.sell_orders.sort(
                key=lambda x: (x.price, x.timestamp)
            )
            sell = self.sell_orders[0]
            if buy.price < sell.price: # 100 < 95
                break

            # Calculate remaining budget
            remaining_budget = buy.price * buy.quantity                                             #100 * 5 500

            # Calculate maximum shares affordable
            max_shares_by_budget = int(remaining_budget // sell.price)                              # 500 // 95 = 5

            if max_shares_by_budget <= 0:                                                           # 5 <= 0
                break
            #calculate matching quantity
            quantity_to_trade = min(
                buy.quantity,        # 5
                sell.quantity,       # 10
                max_shares_by_budget # 5
                )
            if quantity_to_trade <= 0:                                                    # 5 <= 0
                break
            self.execute_trade(buy, sell, quantity_to_trade)                              # 100 , 95, 5        
            remaining_budget -= quantity_to_trade * sell.price                                      # 500 - 5 * 95 = 25
            if sell.quantity == 0:                                                        # 10 == 0
                self.sell_orders.pop(0) 
            if buy.quantity > 0:                                                          # 5 > 0 
                self.buy_orders.append(buy) 

## Sell Matching 
    #buy_order = Order(1, "BUY", 100.00, 5, "G")
    #sell_order = Order(2,"SELL", 95.00, 10, "G")
    def match_sell(self, sell: Order):
        while sell.quantity > 0 and self.buy_orders:                    #10 > buy_orders = [Order(1, "BUY", 100.00, 5, "G")]
            self.buy_orders.sort(key=lambda x: (-x.price, x.timestamp)) # key=lambda x: (-100.00, timestamp)
            buy = self.buy_orders[0]                                    # buy = Order(1, "BUY", 100.00, 5, "G")
            
            if sell.price > buy.price:                                  # 95 > 100
                break
                
            quantity_to_trade = min(sell.quantity, buy.quantity)        # min(10, 5) = 5
            if quantity_to_trade <= 0:                                  # 5 <= 0
                break
                
            self.execute_trade(buy, sell, quantity_to_trade)            # 100, 50, 5
            
            if buy.quantity == 0:                                       # 5 == 0
                self.buy_orders.pop(0)                                  # remove the buy order from the list if fully matched 
                                                                          
        if sell.quantity > 0:                                           # 10 > 0
            self.sell_orders.append(sell)                               # add the sell order back to the list if not fully matched

## Execute trade
    def execute_trade(self, buy, sell, quantity):

        trade = {
            "trade_id": self.trade_id,
            "symbol": buy.symbol,
            "price": sell.price,
            "quantity": quantity,
            "buyer_order_id": buy.order_id,
            "seller_order_id": sell.order_id
        }

        self.trades.append(trade)

        self.trade_id += 1

        # Update remaining quantities
        buy.quantity -= quantity
        sell.quantity -= quantity

if __name__ == "__main__":
    engine = MatchingEngine()
    buy_order = Order(1, "BUY", 100.00, 5, "G")
    sell_order = Order(2,"SELL", 95.00, 10, "G")
    engine.submit_order(buy_order)
    engine.submit_order(sell_order)
    print("Buy Orders:", engine.buy_orders)
    print("Sell Orders:", engine.sell_orders)
    print("Trades:", engine.trades)
