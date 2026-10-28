# \# ChronosMatch: Zero-Copy High-Frequency Trading Engine

#

# \## Overview

#

# ChronosMatch is a Python-based order-matching engine developed as an internship project. It simulates how buy and sell orders are matched using price priority and FIFO (First In, First Out) time priority.

#

# The project includes a command-line demonstration, a Flask web dashboard, unit tests, and a basic performance benchmark.

#

# \## Features

#

# \- Submit BUY and SELL orders.

# \- Match orders when their prices are compatible.

# \- Apply price priority and FIFO priority.

# \- Support partial order fills.

# \- Validate order IDs, sides, prices, and quantities.

# \- Record executed trades and retain unfilled orders.

# \- View open orders and executed trades through a web dashboard.

# \- Run unit tests and a basic performance benchmark.

#

# \## Technologies Used

#

# \- Python

# \- Flask

# \- Git and GitHub

# \- Python unittest framework

#

# \## Project Structure

#

# \- `src/order\_book.py` â€” Core order-matching logic.

# \- `src/main.py` â€” Command-line demonstration.

# \- `tests/test\_order\_book.py` â€” Unit tests.

# \- `benchmarks/benchmark\_order\_book.py` â€” Performance benchmark.

# \- `app.py` â€” Flask web dashboard.

#

# \## Getting Started

#

# \### 1. Clone the repository

#

# ```bash

# git clone -b nischitha https://github.com/nischitha-ap02/ChronosMatch.git

# cd ChronosMatch

# ```

#

# \### 2. Install Flask

#

# ```bash

# python -m pip install Flask

# ```

#

# \### 3. Run the command-line demonstration

#

# ```bash

# python src/main.py

# ```

#

# \### 4. Run the web dashboard

#

# ```bash

# python app.py

# ```

#

# Open `http://127.0.0.1:5000` in your browser.

#

# \### 5. Run the unit tests

#

# ```bash

# python -m unittest discover -s tests -v

# ```

#

# \## Current Scope

#

# ChronosMatch is an educational prototype for demonstrating order matching. Its performance benchmark measures a defined test workload and should not be interpreted as proof of production-level high-frequency trading performance. Zero-copy processing and production readiness have not yet been demonstrated.

#

# \## Future Improvements

#

# \- Expand test coverage and error handling.

# \- Improve and evaluate matching performance.

# \- Explore zero-copy processing techniques.

# \- Improve benchmark workloads and documentation.
