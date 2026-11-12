
# ⚡ ChronosMatch – High-Performance Order Matching Engine

**A Python-based High-Frequency Trading (HFT) Engine with FastAPI integration, designed to simulate efficient stock order execution using Price-Time Priority and performance-focused architecture.**

<p align="center">

![Python](https://img.shields.io/badge/Python-3.10%2B-blue?logo=python)
![FastAPI](https://img.shields.io/badge/FastAPI-REST_API-009688?logo=fastapi)
![Cython](https://img.shields.io/badge/Cython-Optimization-green)
![Pytest](https://img.shields.io/badge/Testing-Pytest-orange?logo=pytest)
![Status](https://img.shields.io/badge/Project-Development-purple)

</p>

---

## 📌 Project Overview

ChronosMatch is a Python-based High-Frequency Trading (HFT) order matching engine inspired by real-world stock market trading systems.

The system simulates financial market operations by processing incoming BUY and SELL orders, maintaining order books, identifying matching opportunities, and generating trade execution records.

FastAPI provides a REST API layer through which clients can submit orders and interact with the matching engine.

The project also explores performance optimization using Cython to improve execution speed and reduce computational overhead.

## 🎯 Project Objectives

- Develop an efficient order matching engine.
- Implement BUY and SELL order processing.
- Apply Price-Time Priority matching.
- Maintain separate buy and sell order books.
- Support partial order execution.
- Generate detailed trade execution records.
- Expose matching engine functionality through FastAPI.
- Optimize performance using Cython.
- Validate functionality through automated testing.

---

## 🏗️ System Architecture

```text
                 CHRONOSMATCH
                      |
                      ▼
                  FastAPI
                      |
                      ▼
                   main.py
                      |
                      ▼
                Order Submission
                      |
                      ▼
                 Order Validation
                      |
                      ▼
                Matching Engine
                      |
               ┌──────┴──────┐
               ▼             ▼
           BUY Orders     SELL Orders
               |             |
               └──────┬──────┘
                      |
                      ▼
                 Order Matching
                      |
                      ▼
                Trade Execution
                      |
                      ▼
                 Trade Records
                      |
                      ▼
                 API Response
```

---

## ⚙️ Core Features

### 1. Order Management

- Create BUY and SELL orders.
- Validate order prices and quantities.
- Normalize trading symbols.
- Generate order timestamps.
- Validate trading sides.

### 2. Order Matching Engine

- Process incoming buy and sell orders.
- Match compatible orders.
- Prioritize the best available prices.
- Support partial order execution.
- Maintain remaining order quantities.

### 3. Price-Time Priority

ChronosMatch follows the Price-Time Priority principle:

1. Better prices receive execution priority.
2. Orders with identical prices are prioritized by submission timestamp.
3. Remaining quantities are maintained for partially executed orders.

### 4. FastAPI Integration

FastAPI provides REST API endpoints for interacting with the matching engine.

Planned API functionality:

- Submit new orders.
- Retrieve buy orders.
- Retrieve sell orders.
- View completed trades.
- Check engine status.
- Retrieve trading statistics.

### 5. Performance Optimization

- Cython-based optimization of critical components.
- Efficient order book management.
- Reduced computational overhead.
- Performance benchmarking.
- Memory-efficient data structures.

---

## 💻 Technology Stack

| Technology | Purpose |
|---|---|
| Python | Core application development |
| FastAPI | REST API development |
| Cython | Performance optimization |
| Pytest | Automated testing |
| Uvicorn | ASGI application server |
| Pydantic | Request validation |
| NumPy | Numerical computing |
| Git & GitHub | Version control |

---

## 📂 Project Structure

```text
ChronosMatch/
│
├── app/
│   ├── __init__.py
│   ├── order.py
│   └── engine.py
│
├── tests/
│   ├── test_order.py
│   └── test_engine.py
│
├── main.py
├── requirements.txt
├── .gitignore
└── README.md
```

---

## 🚀 Installation and Setup

### Prerequisites

- Python 3.10 or later
- Git
- pip

### Step 1: Clone Repository

```bash
git clone https://github.com/nischitha-ap02/ChronosMatch.git
```

```bash
cd ChronosMatch
```

### Step 2: Create Virtual Environment

**Windows:**

```bash
python -m venv venv
```

Activate the environment:

```bash
venv\Scripts\activate
```

### Step 3: Install Dependencies

```bash
python -m pip install --upgrade pip
```

```bash
pip install -r requirements.txt
```

### Step 4: Start FastAPI Application

```bash
uvicorn main:app --reload
```

### Step 5: Open API Documentation

| URL | Purpose |
|---|---|
| http://127.0.0.1:8000 | Application home |
| http://127.0.0.1:8000/docs | Swagger API documentation |
| http://127.0.0.1:8000/redoc | ReDoc documentation |

---

## 🔌 API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/` | Check application status |
| GET | `/health` | Check API health |
| POST | `/orders` | Submit a trading order |
| GET | `/orders/buy` | Retrieve BUY orders |
| GET | `/orders/sell` | Retrieve SELL orders |
| GET | `/trades` | Retrieve executed trades |
| GET | `/stats` | Retrieve engine statistics |

*Endpoints should be marked as implemented only after they are available in main.py.*

---

## 📈 Example Trading Scenario

Consider the following trading orders:

### BUY Order

```python
buy_order = Order(
    1,
    "BUY",
    100.00,
    5,
    "G"
)
```

### SELL Order

```python
sell_order = Order(
    2,
    "SELL",
    95.00,
    10,
    "G"
)
```

### Matching Calculation

| Parameter | Value |
|---|---:|
| Buy Price | ₹100 |
| Sell Price | ₹95 |
| Buy Quantity | 5 |
| Sell Quantity | 10 |
| Execution Price | ₹95 |
| Executed Quantity | 5 |

### Expected Result

- BUY order matches SELL order.
- Five shares are executed.
- BUY order is completely filled.
- Five shares remain in the SELL order book.

---

## 🧪 Testing

ChronosMatch uses Pytest for automated testing.

Test coverage includes:

- Order creation.
- BUY and SELL validation.
- Invalid trading sides.
- Invalid prices and quantities.
- Symbol validation.
- Order matching.
- Partial order execution.
- Trade execution records.
- API endpoint testing.

Run all tests:

```bash
python -m pytest tests/ -v
```

---

## 🛣️ Development Roadmap

| Phase | Development | Status |
|---|---|---|
| 1 | Order Model and Validation | Implemented |
| 2 | BUY/SELL Matching Logic | In Progress |
| 3 | Price-Time Priority | Planned |
| 4 | Partial Order Execution | Planned |
| 5 | FastAPI Integration (main.py) | Planned |
| 6 | Cython Optimization | Planned |
| 7 | Performance Benchmarking | Planned |
| 8 | API and Engine Testing | Planned |

---

## 🔮 Future Enhancements

- Real-time market data integration.
- Multi-symbol order book support.
- Advanced order types.
- High-throughput benchmarking.
- Cython-based matching engine optimization.
- Real-time order book visualization.
- Latency and throughput monitoring.
- REST API expansion.

---

## 🎓 Learning Outcomes

- High-frequency trading architecture.
- Financial market order execution.
- Python object-oriented programming.
- FastAPI REST API development.
- Price-Time Priority algorithms.
- Automated testing using Pytest.
- Performance optimization using Cython.
- Efficient data structures and algorithms.

---

## 👨‍💻 Author

**ChronosMatch Development Project**

GitHub Repository:

https://github.com/nischitha-ap02/ChronosMatch/tree/jasbeer

---

## 📄 License

No license has been specified yet. Add an appropriate open-source license before distributing the project.

---

<p align="center">

**ChronosMatch – Building Efficient and Scalable Order Matching Systems.**

</p>
