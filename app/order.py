from dataclasses import dataclass

@dataclass
class Order:
    order_id: int
    side: str
    price: float
    quantity: int

    def __post_init__(self):
        self.side = self.side.upper()

        if self.side not in ("BUY", "SELL"):
            raise ValueError("Side must be BUY or SELL")

        if self.price <= 0:
            raise ValueError("Price must be positive")

        if self.quantity <= 0:
            raise ValueError("Quantity must be positive")
