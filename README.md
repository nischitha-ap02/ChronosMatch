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
