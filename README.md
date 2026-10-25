# ChronosMatch

ChronosMatch is an educational, in-memory limit-order matching engine written in Python. It simulates orders and is not connected to a real exchange or trading account.

## Requirements

- Python 3.10 or newer
- `pip`

## Setup and run in VS Code on Windows

1. In VS Code, choose **File > Open Folder...** and open the `ChronosMatch` folder.
2. Open **Terminal → New Terminal**. Make sure the terminal is in the project root.
3. Create a virtual environment and install the test dependency:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

4. In VS Code, press **Ctrl+Shift+P**, choose **Python: Select Interpreter**, and select `.venv\Scripts\python.exe` if you want VS Code's Run and Debug commands to use this environment.

These setup commands also work in regular Windows PowerShell opened in the project folder. Environment activation is not required.

## Run the demo and tests

From the VS Code terminal or PowerShell, run the demo:

```powershell
.\.venv\Scripts\python.exe main.py
```

Run the test suite:

```powershell
.\.venv\Scripts\python.exe -m pytest
```

The demo submits a resting ask and a crossing bid, then prints the trade and remaining order book. Pytest should report all tests as passed. Python code examples below belong in a `.py` file or Python interpreter, not directly at the PowerShell prompt.

## Use the engine from Python code

```python
from app import MatchingEngine, NewOrder, Side

engine = MatchingEngine()
engine.submit_order(
    NewOrder("ask-1", Side.SELL, price_ticks=10_125, quantity=4, symbol="DEMO")
)
result = engine.submit_order(
    NewOrder("bid-1", Side.BUY, price_ticks=10_130, quantity=2, symbol="DEMO")
)

print(result.trades[0].price_ticks)  # 10125: the resting ask's price
```

For macOS or Linux, create the environment with `python3 -m venv .venv`, then install and run using `.venv/bin/python -m pip install -r requirements.txt`, `.venv/bin/python main.py`, and `.venv/bin/python -m pytest`.

## Matching rules

- Orders are limit orders with a unique ID, symbol, side, integer price ticks, and positive integer quantity.
- Every symbol has independent buy and sell books.
- A buy matches the lowest asks at or below its limit. A sell matches the highest bids at or above its limit.
- Older orders at the same price fill first (FIFO time priority).
- Trades execute at the resting maker order's price. The newly submitted crossing order is the taker.
- Unfilled quantity rests on the book. Active orders, including partially filled orders, may be canceled.
- Prices and quantities are integers. Select the tick scale in the calling application; for example, 10,125 ticks can represent $101.25 if one tick is one cent.

## Project scope

This milestone is synchronous and in-memory. It does not include a web API, database persistence, binary feed parser, or performance optimizations.
