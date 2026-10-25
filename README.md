# ChronosMatch

ChronosMatch is a local educational trading simulator for a Python development internship. It demonstrates a deterministic limit order book, a FastAPI service, a React/Vite dashboard, MongoDB persistence through PyMongo, a fixed-width binary parser, and synthetic performance measurements. It uses dummy orders only; it does not connect to a broker, exchange, or real account.

## Technology stack

- **Frontend:** React, JavaScript, HTML, CSS, Vite, Node.js/npm.
- **Backend:** Python, FastAPI, Uvicorn, Pydantic.
- **Persistence:** local MongoDB Community Server and PyMongo.
- **Matching:** in-memory Python price levels and FIFO queues, isolated by symbol.
- **Binary parser:** `memoryview` and `struct.Struct.unpack_from`.
- **Tests and measurements:** pytest and `time.perf_counter_ns()`.

The React app has a public home page, sign-up/sign-in pages, a protected simulator dashboard, and an in-app help guide. Simulator API routes require a local account session. All registered users on one installation share the same educational order book; there is no administrator role or separate admin dashboard. The frontend sends same-origin `/api` requests to the Vite development server. Vite proxies those requests to FastAPI at `127.0.0.1:8000`; both servers bind to localhost. No Node/Express backend, cloud service, external API, Flask, Jinja template, SQL database, or Mongoose is used.

## Requirements

- Python 3.10 or newer (the project has been exercised with Python 3.12).
- Node.js 22.12 or newer and npm. Vite currently requires Node.js 20.19+ or 22.12+; use a current Node LTS release.
- MongoDB Community Server running locally on `127.0.0.1:27017`.
- Git.

Install missing prerequisites from the official project sites: [Python downloads](https://www.python.org/downloads/), [Node.js LTS](https://nodejs.org/en/download), and [MongoDB Community Server for Windows](https://www.mongodb.com/docs/manual/tutorial/install-mongodb-on-windows/). The MongoDB Windows installer can register a service; the project-local `mongod` command below is an alternative when the server binaries are installed but the service cannot be started.

## Run locally on Windows PowerShell

Open three PowerShell terminals in the project folder.

### 1. Start MongoDB Community Server

If MongoDB was installed as a Windows service, start that service from an elevated PowerShell window:

```powershell
Start-Service MongoDB
```

If the service is unavailable or you prefer a user-owned local data directory, run MongoDB directly. This command stores MongoDB's files under the ignored project `data` folder and binds only to localhost:

```powershell
New-Item -ItemType Directory -Force .\data\mongodb | Out-Null
mongod --dbpath .\data\mongodb --bind_ip 127.0.0.1 --port 27017
```

Keep this terminal open. If `mongod` is not recognized, add the MongoDB Server `bin` directory to `PATH` or run its full path, for example:

```powershell
& 'C:\Program Files\MongoDB\Server\8.2\bin\mongod.exe' --dbpath .\data\mongodb --bind_ip 127.0.0.1 --port 27017
```

### 2. Install Python dependencies and start FastAPI

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
.\.venv\Scripts\python.exe -m uvicorn app.web:app --host 127.0.0.1 --port 8000
```

Open the API docs at <http://127.0.0.1:8000/docs>. The health endpoint is <http://127.0.0.1:8000/api/health>. The backend exits with a MongoDB connection error if the local server is not reachable.

### 3. Install frontend dependencies and start Vite

In a second terminal at the project folder:

```powershell
Set-Location .\frontend
npm install
npm run dev
```

Open the dashboard at <http://127.0.0.1:5173>. Vite's localhost-only proxy forwards `/api`, `/docs`, and `/openapi.json` to FastAPI. For a production asset build check, run `npm run build` from `frontend`.

If Node is installed but PowerShell still says `npm` is not recognized, close and reopen VS Code so it refreshes `PATH`. This machine has Node at `C:\node.exe`; in its frontend terminal use `$env:Path = 'C:\;' + $env:Path`, then run `npm.cmd install` and `npm.cmd run dev`.

To stop each server, press **Ctrl+C** in its terminal. The simulator is local; do not expose these development servers to a public network.

## Run on macOS/Linux

Start MongoDB Community Server using its installed service manager, or launch `mongod` with a local data path and `--bind_ip 127.0.0.1`. Then run the API and Vite in separate terminals:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements-dev.txt
cp .env.example .env
.venv/bin/python -m uvicorn app.web:app --host 127.0.0.1 --port 8000
```

```bash
cd frontend
npm install
npm run dev
```

Open <http://127.0.0.1:5173>.

## Run tests

The default test suite uses `mongomock` to exercise the PyMongo persistence adapter without touching a real MongoDB database. Every test gets an isolated database named `chronosmatch_test_<random-id>`; cleanup only drops that generated test database.

```powershell
.\.venv\Scripts\python.exe -m pytest
```

To also run the optional real-MongoDB integration test, make a local MongoDB URI available to the test process. The integration test generates and cleans up its own `chronosmatch_test_<random-id>` database; it never uses the application database:

```powershell
$env:CHRONOSMATCH_TEST_MONGODB_URI = 'mongodb://127.0.0.1:27017'
.\.venv\Scripts\python.exe -m pytest -m mongodb
Remove-Item Env:CHRONOSMATCH_TEST_MONGODB_URI
```

The frontend build can be checked separately with `cd frontend; npm run build`.

## Matching behavior

- Limit orders use **integer price ticks** and positive whole-number quantities.
- Each symbol has independent buy and sell books.
- The best price trades first: highest bid and lowest ask.
- Orders at the same price execute FIFO by arrival sequence.
- Partial fills update the remaining quantity; any unfilled taker quantity rests in its own book.
- A trade executes at the **resting maker order's price**.
- Active orders can be canceled. Filled and already-canceled orders cannot be canceled again.
- The Python engine owns the live in-memory books and serializes mutations with a re-entrant lock. The local API is intentionally run as one Uvicorn process so concurrent requests share a single engine state.
- API-generated order and trade IDs are unique. Engine-generated sequence numbers preserve deterministic ordering and are recovered from the persisted state.

## MongoDB persistence and recovery

The default database is `chronosmatch`, configured with `CHRONOSMATCH_MONGODB_URI` and `CHRONOSMATCH_MONGODB_DATABASE`. The app stores orders, trades, benchmark runs, and operation records in separate MongoDB collections. Matching reads and writes use the in-memory engine, not repeated database queries.

Local accounts are stored in the `users` collection with scrypt password hashes. Sign-in creates a random HttpOnly session cookie whose hashed token is stored in `sessions`; expired sessions are removed by a MongoDB TTL index. Signup, login, current-account, and logout routes are listed below. This is a local internship demo, not a production identity service.

Each accepted order mutation is first committed as a single atomic document in the `operations` collection. The `orders` and `trades` collections are queryable projections of this log. On startup the engine restores from the operation records and the repository rebuilds those projections, which keeps the local standalone MongoDB setup independent of replica-set-only multi-document transactions. Writes are serialized within the one local API process.

`POST /api/reset` is an explicit simulator control and requires `{"confirmation":"RESET"}`. It records a reset marker and clears this app database's simulator collections. It does not delete the MongoDB database itself or access MongoDB's system databases.

Copy `.env.example` to `.env` to configure the local URI, application database, accepted symbols, or API port. Shell environment variables take precedence over `.env`. Never put real credentials in committed files; `.env` is ignored by Git.

If an older `.sqlite3` file exists under `data`, this MongoDB version leaves it untouched and does not read or import it.

## API routes

| Method | Route | Purpose |
| --- | --- | --- |
| `GET` | `/api/health` | API and MongoDB health |
| `POST` | `/api/auth/signup` | Create a local user account and start a session |
| `POST` | `/api/auth/login` | Sign in and start a session |
| `GET` | `/api/auth/me` | Read the signed-in account |
| `POST` | `/api/auth/logout` | End the local session |
| `POST` | `/api/orders` | Submit a limit order |
| `GET` | `/api/orders` | List active orders, optionally by symbol |
| `GET` | `/api/orders/{order_id}` | Read an order |
| `DELETE` | `/api/orders/{order_id}` | Cancel an active order |
| `GET` | `/api/book/{symbol}` | Read aggregated price levels |
| `GET` | `/api/trades` | Read recent trades |
| `GET` | `/api/metrics?symbol=DEMO` | Read dashboard metrics |
| `POST` | `/api/demo?symbol=DEMO` | Load confirmed synthetic example orders |
| `POST` | `/api/reset` | Reset confirmed local simulator history |
| `POST` | `/api/binary/messages` | Parse one fixed-width binary order/cancel message |
| `POST` | `/api/benchmarks` | Run and save a synthetic engine/parser benchmark |
| `GET` | `/api/benchmarks/latest` | Read the latest saved benchmark |

Request fields are validated by Pydantic. Invalid quantities, prices, symbols, and malformed binary messages return an error response; unknown orders return `404`; terminal orders return `409` on cancellation; database write failures return `503`.

The health and account routes are public. Simulator data and mutation routes require the signed-in local session cookie.

## Binary message parser and benchmark

The binary protocol uses fixed-size versioned messages for new orders and cancellations. The parser accepts a `memoryview` and uses `struct.Struct.unpack_from` to decode fields without first copying the input buffer. It validates lengths, version, enum values, and text fields before creating typed commands. The JSON parser baseline and binary parser process equivalent synthetic messages.

Run a benchmark in the current Python environment:

```powershell
.\.venv\Scripts\python.exe -m app.benchmark --orders 1000 --parser-iterations 10000
```

The command reports measured elapsed time and throughput for matching and both parser paths, plus latency samples and Python/platform metadata. Measurements use `time.perf_counter_ns()` and are machine- and workload-dependent. They are not end-to-end HTTP or MongoDB throughput. No performance improvement should be inferred without running the same benchmark on the same machine and workload.

One run in this workspace (Python 3.12.0, Windows 11, Intel64 Family 6 Model 140, 8 logical CPUs; 1,000 engine orders and 10,000 parser iterations) measured:

| Workload | Elapsed | Throughput | Average latency | Median | P95 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Matching engine | 34.29 ms | 29,164 orders/s | 33.31 µs | 33.55 µs | 50.60 µs |
| JSON parser | 198.12 ms | 50,474 messages/s | 19.09 µs | 15.30 µs | 29.00 µs |
| Binary `memoryview`/`struct` parser | 137.03 ms | 72,979 messages/s | 13.00 µs | 9.80 µs | 18.40 µs |

The measured binary-to-JSON parser throughput ratio in that run was 1.45. This is a single synthetic parser microbenchmark result, not a guaranteed speedup or an end-to-end application comparison. Re-run the command to measure your own machine.

## Project layout

```text
app/
  benchmark.py       Synthetic engine and parser measurements
  binary.py          Versioned memoryview/struct message parser
  engine.py          In-memory price-time matching engine
  order.py           Core order, trade, side, and result data models
  schemas.py         Pydantic HTTP request/response models
  service.py         Thread-safe orchestration and persistence boundary
  settings.py        Local environment configuration
  storage.py         PyMongo collections and replayable operation log
  web.py             FastAPI routes (JSON API only)
frontend/
  src/App.jsx        Page selection and session guard
  src/Pages.jsx      Home, account forms, and help guide
  src/TradingDashboard.jsx  Signed-in trading dashboard
  src/api.js         Same-origin API client
  src/styles.css     Local app styles
  vite.config.js     Local-only Vite server and API proxy
tests/
  conftest.py        Isolated Mongo test repositories
  test_*.py          Engine, API, persistence, parser, and benchmark tests
```

## Project presentation and team responsibilities

The presentation handout is available at [ChronosMatch Project Presentation Guide](output/pdf/ChronosMatch_Project_Presentation_Guide.pdf). It explains the architecture, matching rules, technology choices, persistence and parser design, benchmark scope, test coverage, a live demo sequence, and a four-person work split.

The following is a suggested ownership split for a four-person internship team. Replace the member numbers with the team's names and adjust the descriptions to match the work each person actually completed.

| Team member | Primary ownership | Main files and presentation points |
| --- | --- | --- |
| **Member 1 - Frontend and user experience** | React pages, sign-in/sign-up flow, simulator dashboard, responsive styling, and same-origin API client. | `frontend/src/App.jsx`, `Pages.jsx`, `TradingDashboard.jsx`, `api.js`, `styles.css`, and `vite.config.js`. Present the user journey, order form, live book, trade history, and how Vite proxies requests to FastAPI. |
| **Member 2 - Web API and request protocol** | FastAPI routes, Pydantic validation, local session endpoints, API errors, and binary message endpoint/parser. | `app/web.py`, `schemas.py`, `auth.py`, and `binary.py`. Present the JSON request/response boundary, protected simulator routes, validated inputs, and the fixed-width `memoryview`/`struct` parser. |
| **Member 3 - Matching engine and market rules** | Core order/trade models, price-time matching, partial fills, cancellation, symbol isolation, and engine-level concurrency behavior. | `app/order.py`, `engine.py`, `tests/test_matching.py`, `test_cancellation.py`, `test_symbols.py`, and `test_concurrency.py`. Present best-price selection, FIFO within a level, integer ticks, maker-price execution, and quantity conservation. |
| **Member 4 - Persistence, integration, and measurement** | MongoDB/PyMongo storage, operation replay and recovery, application service coordination, integration tests, benchmark reporting, and setup documentation. | `app/storage.py`, `service.py`, `settings.py`, `benchmark.py`, persistence/integration tests, `.env.example`, and this README. Present durable operation records, startup recovery, the single-process constraint, safe test databases, and how measured results are interpreted. |

### Team handoff points

1. Member 3 defines immutable order/trade models and matching outcomes; Member 2 exposes those outcomes through validated API schemas.
2. Member 4 coordinates the engine and repository so a proposed in-memory state is persisted before it becomes the live state; Member 2 maps validation and storage failures to HTTP responses.
3. Member 1 consumes the API contract through `frontend/src/api.js`; Vite forwards local `/api` traffic to FastAPI without a separate Node backend.
4. Members 2-4 agree on the binary message format, parser result types, and benchmark workloads. Member 1 displays the resulting measurements without presenting them as exchange or end-to-end throughput.
5. All members review acceptance tests and rehearse the same clean, synthetic demo sequence. The role split is a presentation proposal, not a record of historical contribution.

For a short live explanation, introduce the local-only purpose, trace one order through the architecture, demonstrate a partial fill at the resting order's price, and finish with the four work areas and the limits of the benchmark. Use synthetic data only.

## Local-only and educational use

This project is a learning simulator and benchmark exercise, not a real trading system. It provides basic local account sign-in for the demo, not production identity or security controls. It does not provide exchange connectivity, financial advice, or production trading guarantees. Keep MongoDB, Uvicorn, and Vite bound to localhost and use synthetic data only.
