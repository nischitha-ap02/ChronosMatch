from dataclasses import dataclass

@dataclass
class Order:
    order_id: int
    side: str
    price: float
    quantity: float
    
