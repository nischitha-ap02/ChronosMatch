from dataclasses import dataclass, field
import time

@dataclass
class Order:
    order_id: int
    side: str
    price: float
    quantity: int
    symbol: str #Company name (e.g., "APPLE", "GOOGL", "MSFT")
    timestamp: float = field(default_factory=time.time)

    def __post_init__(self):
        self.side = self.side.upper()     
        if self.side not in ("BUY", "SELL"):
            raise ValueError("Side must be BUY or SELL")
            
        if self.price <= 0 and self.quantity <= 0:
            raise ValueError("Price and Quantity must be positive")

        self.symbol = self.symbol.strip().upper()
        if not self.symbol:
            raise ValueError("Symbol cannot be empty")
