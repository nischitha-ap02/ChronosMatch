# ChronosMatch: Zero-Copy High-Frequency Trading Engine

## Project Overview

ChronosMatch is a learning project focused on understanding order management and matching-engine concepts used in electronic trading systems.

The project aims to accept buy and sell orders, validate order information, and match compatible orders based on price and order side.

## Objectives

- Understand order-book and matching-engine concepts.
- Build a backend API using Python and FastAPI.
- Validate order side, price, and quantity.
- Explore trade generation and order processing.
- Learn software testing, Git, GitHub, and project documentation.

## Technology Stack

- **Language:** Python
- **Backend:** FastAPI
- **Validation:** Pydantic
- **API Server:** Uvicorn
- **Version Control:** Git and GitHub
- **Data Storage:** JSON or in-memory data, depending on the implementation
- **Testing:** pytest (if configured)

## Project Structure

```text
ChronosMatch/
├── main.py
├── requirements.txt
├── app/
│   ├── __init__.py
│   ├── order.py
│   └── engine.py
└── README.md
```

## Prerequisites

- Python 3.10 or a compatible version
- pip
- Git
- Visual Studio Code (recommended)

## Installation

### 1. Clone the repository

```bash
git clone https://github.com/nischitha-ap02/ChronosMatch.git
cd ChronosMatch
git checkout jasbeer
```

### 2. Create a virtual environment

**Windows:**

```bash
python -m venv venv
venv\Scripts\activate
```

### Order Book

The `order.py` module defines the `Order` dataclass, which represents an individual buy or sell order in the ChronosMatch high-frequency trading engine.

### Key Features

- **Order Representation:** Stores the order ID, side, price, and quantity.
- **Dataclass Implementation:** Uses Python's `@dataclass` decorator to generate the initialization method automatically.
- **Order Side Normalization:** Converts the order side to uppercase (`buy` → `BUY`).
- **Input Validation:** Ensures the order ID, price, and quantity are positive.
- **Side Validation:** Accepts only `BUY` or `SELL` orders.
- **Error Handling:** Raises `ValueError` when an order contains invalid data.
- **Data Integrity:** Prevents invalid orders from proceeding to the order book.

### Code Implementation

```python
from dataclasses import dataclass


@dataclass
class Order:
    order_id: int
    side: str
    price: float
    quantity: int

    def __post_init__(self):
        self.side = self.side.upper()

        if self.order_id <= 0:
            raise ValueError("Order ID must be positive")

        if self.side not in ("BUY", "SELL"):
            raise ValueError("Side must be BUY or SELL")

        if self.price <= 0:
            raise ValueError("Price must be positive")

        if self.quantity <= 0:
            raise ValueError("Quantity must be positive")
```

### Example Usage

```python
from app.order import Order

order = Order(
    order_id=1,
    side="buy",
    price=100.50,
    quantity=10
)

print(order)
```

**Output:**

```text
Order(order_id=1, side='BUY', price=100.5, quantity=10)
```

### Example Validation

```python
# Invalid order side
Order(2, "HOLD", 100.50, 10)

# Invalid price
Order(3, "BUY", -10.0, 5)

# Invalid quantity
Order(4, "SELL", 100.0, 0)
```