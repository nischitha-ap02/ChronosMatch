# ChronosMatch

ChronosMatch is a local educational trading simulator and stock-research / paper-trading prototype. The original deterministic limit order book continues to use synthetic orders; a separate stock terminal can display configured provider-supplied market data and execute virtual-money paper trades. It does not connect to a broker, exchange execution system, or real account.

## Technology stack

- **Frontend:** React, JavaScript, HTML, CSS, Vite, Node.js/npm.
- **Backend:** Python, FastAPI, Uvicorn, Pydantic.
- **Persistence:** local MongoDB Community Server and PyMongo.
- **Matching:** in-memory Python price levels and FIFO queues, isolated by symbol.
- **Binary parser:** `memoryview` and `struct.Struct.unpack_from`.
- **Tests and measurements:** pytest and `time.perf_counter_ns()`.

The React app has public home and help pages, customer registration and sign-in, protected customer trading pages, and a separate protected administrator console. Simulator API routes require a local account session. Customer and administrator identities use distinct roles and separate HTTP-only session cookies backed by the same MongoDB session collection. Customer history is account-scoped while the simulated market book is shared. The initial administrator is provisioned once through an interactive local command; customer registration and profile updates cannot grant administrator access. The frontend sends same-origin `/api` requests to the Vite development server. Vite proxies those requests to FastAPI at `127.0.0.1:8000`; both servers bind to localhost. No Node/Express backend, cloud service, external API, Flask, Jinja template, SQL database, or Mongoose is used.

## Requirements

- Python 3.10 or newer (the project has been exercised with Python 3.12).
- Node.js 22.12 or newer and npm. Vite currently requires Node.js 20.19+ or 22.12+; use a current Node LTS release.
- MongoDB Community Server running locally on `127.0.0.1:27017`.
- Git.

Install missing prerequisites from the official project sites: [Python downloads](https://www.python.org/downloads/), [Node.js LTS](https://nodejs.org/en/download), and [MongoDB Community Server for Windows](https://www.mongodb.com/docs/manual/tutorial/install-mongodb-on-windows/). The MongoDB Windows installer can register a service; the project-local `mongod` command below is an alternative when the server binaries are installed but the service cannot be started.

## Quick start on Windows (recommended)

From the project folder in a VS Code or PowerShell terminal:

```powershell
.\start.ps1 -CreateAdmin   # first time: sets everything up and creates the administrator
.\start.ps1                # every later time
```

You can also double-click `setup.bat` and then `start.bat`. If PowerShell says scripts are disabled, use the `.bat` files, or run `powershell -ExecutionPolicy Bypass -File .\start.ps1`.

`setup.ps1` checks Python 3.10+, Node 22.12+ and MongoDB, creates `.venv`, installs the Python and npm packages, and copies `.env.example` to `.env`. `start.ps1` starts MongoDB if it is not already running (the Windows service first, then `mongod` with a `data\mongodb` folder), starts the API and the website in their own windows, waits until both answer, and opens the browser. When something is missing it prints the exact fix. It is safe to run again.

The manual steps below do the same thing one command at a time.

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
npm ci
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
npm ci
npm run dev
```

Open <http://127.0.0.1:5173>.

## Provision the initial administrator

Start local MongoDB and install the Python dependencies first. From the project root, run the command for your shell:

Windows PowerShell:

    .\.venv\Scripts\python.exe -m app.provision_admin

macOS/Linux:

    .venv/bin/python -m app.provision_admin

The command prompts for the administrator name, email, and password; password input is hidden and must be confirmed. It creates the initial ADMIN account once and refuses to promote an existing customer or create another initial administrator. Sign in at http://127.0.0.1:5173/admin/login after FastAPI and Vite are running. Customer sign-in remains at http://127.0.0.1:5173/login. The protected admin workspace includes overview, customers, orders, trades, paper-account management, stock-data configuration status, datasets, analytics, audit, and settings views. From Customers an administrator can **suspend** or **re-activate** a customer. A suspended customer is signed out immediately and cannot sign in or place orders until activated. Paper Management shows account/order counts and customer account snapshots, permits starting-balance changes for future accounts, and supports explicit, audited paper-account resets. Customer roles and passwords cannot be changed from the workspace.

## Real stock market-data integration

The stock-research domain uses a backend-only Twelve Data REST adapter. The stable instrument master is in `config/instruments.json`; edit this file to add supported stocks (unique stable symbols, currency `INR` or `USD`, exchange and provider identifier), then restart FastAPI. Alternatively set `CHRONOSMATCH_INSTRUMENTS_FILE` to another JSON file. This catalog is separate from the legacy matching-engine symbol list.

Set `CHRONOSMATCH_TWELVEDATA_API_KEY` in the backend `.env`; never expose it through Vite or browser JavaScript. Market-data status must be configured per exchange after verifying the exact account entitlement. Use `CHRONOSMATCH_MARKET_DATA_MODE_NSE` and `CHRONOSMATCH_MARKET_DATA_MODE_NASDAQ` with `realtime`, `delayed`, `eod`, or `unknown`. The default is `unknown`, and the application will not guess. Twelve Data's current pricing page lists Basic as 8 API credits/minute and 800/day, with real-time US equities/ETFs and 8 trial WebSocket credits; Grow adds global EOD equities/ETFs and internal display access. Do not assume Basic includes NSE intraday or global EOD, and do not assume any personal plan permits redistribution. Validate the symbol, response freshness, subscription, and display rights before using the feed beyond local experimentation.

Authenticated endpoints:

- `GET /api/market/symbols?q=<company-or-ticker>` — editable NSE/US instrument master.
- `GET /api/market/quote/{symbol}` — latest provider quote, timestamp, data mode and source.
- `GET /api/market/candles/{symbol}?interval=1day&outputsize=500` — validated OHLCV history (`1min`, `5min`, `15min`, `30min`, `1h`, `4h`, `1day`, `1week`, `1month`).
- `GET /api/market/state/{exchange}` — provider-reported open/closed status for an exchange.

The terminal requests historical candles and refreshes the selected quote about once per minute while visible. Provider market state refreshes about every five minutes; it is never inferred from the viewer's local clock. Twelve Data documents `/market_state` at one API credit per request; its `/exchange_schedule` costs 100 credits and is restricted to Ultra/Enterprise, so it is not called. There is no WebSocket streaming implementation or server-side market-data cache yet. Provider failures, missing entitlements, stale quotes and unavailable candles are shown as unavailable; prices are never generated or filled with dummy values. Market orders/position closes require a provider quote no older than 24 hours. See `docs/CHRONOSMATCH_UPGRADE_AUDIT.md` for the current provider comparison and licensing constraints.

## Live dashboard

The customer dashboard refreshes itself every 2 seconds while its browser tab is visible (the **Live** button in the top bar pauses or resumes it, and shows the time of the last update). This is simple polling of the normal API, not WebSockets: it needs no extra server setup, never starts a new request while the previous one is still running, and stops when the tab is hidden.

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
- **Market orders** have no price. They match immediately against the best opposite prices, one level at a time, each trade at the resting order's price. A market order never rests in the book: any part the book cannot fill is canceled (status `canceled`, with `filled_quantity` showing what did trade, and no trade at all if the opposite side is empty). Send `"order_type": "market"` and omit `price_ticks`; limit orders (the default) require `price_ticks`.
- Active orders can be canceled. Filled and already-canceled orders cannot be canceled again.
- The Python engine owns the live in-memory books and serializes mutations with a re-entrant lock. The local API is intentionally run as one Uvicorn process so concurrent requests share a single engine state.
- API-generated order and trade IDs are unique. Engine-generated sequence numbers preserve deterministic ordering and are recovered from the persisted state.

## MongoDB persistence and recovery

The default database is `chronosmatch`, configured with `CHRONOSMATCH_MONGODB_URI` and `CHRONOSMATCH_MONGODB_DATABASE`. The app stores orders, trades, benchmark runs, operation records, local accounts/sessions, imported admin datasets, and administrator audit entries in separate MongoDB collections. Matching reads and writes use the in-memory engine, not repeated database queries.

Local accounts are stored in the `users` collection with Argon2id password hashes. Existing scrypt hashes are verified and upgraded to Argon2id after a successful sign-in. Sign-in creates a random HttpOnly session cookie whose hashed token is stored in `sessions`; expired sessions are removed by a MongoDB TTL index. Signup, login, current-account, and logout routes are listed below. This is a local internship demo, not a production identity service.

Each accepted order mutation is first committed as a single atomic document in the `operations` collection. The `orders` and `trades` collections are queryable projections of this log. On startup the engine restores from the operation records and the repository rebuilds those projections, which keeps the local standalone MongoDB setup independent of replica-set-only multi-document transactions. Writes are serialized within the one local API process.

`POST /api/reset` is an administrator-only simulator control and requires `{"confirmation":"RESET"}`. It records a reset marker and clears simulator order/trade projections and benchmark runs while retaining users, sessions, admin datasets, and audit history. It does not drop the MongoDB database or access MongoDB's system databases.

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
| `POST` | `/api/orders` | Submit a limit order, or a market order with `"order_type": "market"` and no `price_ticks` |
| `GET` | `/api/orders` | List active orders, optionally by symbol |
| `GET` | `/api/orders/{order_id}` | Read an order |
| `DELETE` | `/api/orders/{order_id}` | Cancel an active order |
| `GET` | `/api/book/{symbol}` | Read aggregated price levels |
| `GET` | `/api/trades` | Read recent trades |
| `GET` | `/api/metrics?symbol=DEMO` | Read dashboard metrics |
| `GET` | `/api/market/symbols?q=RELIANCE` | Search configured real-stock instruments |
| `GET` | `/api/market/quote/{symbol}` | Read provider-backed quote and source timestamp |
| `GET` | `/api/market/candles/{symbol}` | Read normalized historical OHLCV data |
| `GET` | `/api/market/state/{exchange}` | Read provider-reported exchange open/closed status |
| `GET` | `/api/watchlist` | Read the signed-in customer's watchlist |
| `POST` | `/api/watchlist/items` | Add one supported instrument to the watchlist |
| `DELETE` | `/api/watchlist/items/{symbol}` | Remove an instrument from the watchlist |
| `GET` | `/api/paper/account?currency=INR` | Read a virtual paper account snapshot |
| `GET` | `/api/paper/orders` | Read paper orders for the signed-in customer |
| `GET` | `/api/paper/transactions` | Read paper fills and closures for the signed-in customer |
| `GET` | `/api/paper/analytics?currency=INR` | Read persisted account metrics and performance summaries |
| `POST` | `/api/paper/orders` | Place a simulated long/short market or limit order |
| `POST` | `/api/paper/orders/{order_id}/cancel` | Cancel a pending paper limit order |
| `POST` | `/api/paper/positions/{position_id}/close` | Close some or all of a paper position using provider data |
| `GET` | `/api/admin/market-data/status` | Inspect backend provider configuration and transport mode |
| `GET` | `/api/admin/paper/summary` | Read aggregate paper-account activity counts |
| `GET` | `/api/admin/paper/accounts` | Inspect customer paper-account snapshots |
| `GET` | `/api/admin/paper/orders` | Inspect persisted customer paper orders |
| `GET` | `/api/admin/paper/settings` | Read starting-balance policy for future accounts |
| `PATCH` | `/api/admin/paper/settings` | Change future paper-account starting balances (audited) |
| `POST` | `/api/admin/paper/accounts/{customer_id}/{currency}/reset` | Reset a paper account after exact confirmation (audited) |
| `POST` | `/api/demo?symbol=DEMO` | Load confirmed synthetic example orders |
| `POST` | `/api/reset` | Admin-only confirmed reset of simulator history |
| `POST` | `/api/binary/messages` | Parse one fixed-width binary order/cancel message |
| `POST` | `/api/benchmarks` | Run and save a synthetic engine/parser benchmark |
| `GET` | `/api/benchmarks/latest` | Read the latest saved benchmark |
| `POST` | `/api/admin/auth/login` | Sign in as a locally provisioned administrator |
| `GET` | `/api/admin/auth/me` | Read the signed-in administrator identity |
| `POST` | `/api/admin/auth/logout` | End the administrator session |
| `GET` | `/api/admin/summary` | Read actual customer, order, trade, and system totals |
| `GET` | `/api/admin/customers` | Search and page through customer accounts without password data |
| `GET` | `/api/admin/customers/{customer_id}` | Inspect a customer profile and activity counts |
| `POST` | `/api/admin/customers/{customer_id}/suspend` | Suspend a customer: ends their sessions and blocks sign-in and orders (audited) |
| `POST` | `/api/admin/customers/{customer_id}/activate` | Re-activate a suspended customer (audited) |
| `GET` | `/api/admin/orders` | Search/filter/paginate persisted orders by symbol, side, status, owner, and time |
| `GET` | `/api/admin/orders/{order_id}` | Inspect an order and its persisted fill history |
| `POST` | `/api/admin/orders/{order_id}/cancel` | Confirm and cancel an active order through the normal matching service |
| `GET` | `/api/admin/trades` | Search/filter/paginate persisted trade executions |
| `GET` | `/api/admin/trades/{trade_id}` | Inspect an executed trade and order references |
| `GET` | `/api/admin/analytics` | Read order status/symbol and trade-volume aggregates |
| `GET` | `/api/admin/audit` | Search recent administrator actions |
| `GET` | `/api/admin/datasets` | List isolated imported datasets |
| `POST` | `/api/admin/datasets` | Validate and import a CSV/JSON dataset into the dataset library |
| `GET` | `/api/admin/datasets/{dataset_id}` | Preview dataset metadata and the first 25 records |
| `DELETE` | `/api/admin/datasets/{dataset_id}` | Delete an imported dataset after explicit confirmation |
| `GET` | `/api/admin/settings` | Read local service settings and capability status |

Request fields are validated by Pydantic. Invalid quantities, prices, symbols, and malformed binary messages return an error response; unknown orders return `404`; terminal orders return `409` on cancellation; database write failures return `503`.

The health and account sign-in routes are public. Customer simulator routes require a customer session. Administrative data routes require a separate administrator session and backend role check; hiding a frontend link is not the access control. Admin order cancellation uses the simulator service's normal active-order cancellation path. It does not edit book structures or delete order records. Simulator resets require an admin session, a confirmation dialog, and the exact `RESET` phrase.

### Admin dataset library

There are no bundled market datasets in this repository; the `data` folder is reserved for local runtime storage. The admin dataset section therefore provides an isolated library for demonstration CSV/JSON imports. It accepts UTF-8 `.csv` and `.json` files up to 1 MiB, with 1–5,000 flat records and at most 32 safe field names. Imports are stored separately from the engine's orders/trades and are never executed or loaded into a matching book. Preview is limited to the first 25 records. Dataset deletion requires typing `DELETE DATASET <dataset_id>` in the confirmation prompt. Imports and deletions, admin order cancellations, and simulator resets are recorded in `admin_audit` with actor ID, target, timestamp, result, and non-secret details. Audit entries do not include dataset contents, passwords, or session tokens.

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
  web.py             FastAPI JSON routes and validated admin dataset upload
  market_data.py     Twelve Data REST adapter and JSON-configured stock catalog
  paper_trading.py   Isolated virtual account, order, position and P&L ledger
config/
  instruments.json   Editable supported-stock master (restart API after changes)
frontend/
  src/App.jsx        Page selection and session guard
  src/Pages.jsx      Home, account forms, and help guide
  src/TradingDashboard.jsx  Legacy matching-engine dashboard
  src/TradingTerminal.jsx   Provider-backed stock research and paper-order terminal
  src/PortfolioPages.jsx    Portfolio, watchlist, order and execution-history pages
  src/AdminConsole.jsx     Separate protected administrator workspace and paper controls
  src/api.js         Same-origin API client
  src/styles.css     Local app styles
  src/terminal.css  Stock terminal layout and responsive styling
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
| **Member 1 - Frontend and user experience** | React pages, sign-in/sign-up flow, simulator dashboard, protected admin workspace, responsive styling, and same-origin API client. | `frontend/src/App.jsx`, `Pages.jsx`, `TradingDashboard.jsx`, `AdminConsole.jsx`, `api.js`, `styles.css`, and `vite.config.js`. Present the customer workflow, admin sections, and how Vite proxies requests to FastAPI. |
| **Member 2 - Web API and request protocol** | FastAPI routes, Pydantic validation, role-protected admin operations, local session endpoints, API errors, and binary message endpoint/parser. | `app/web.py`, `schemas.py`, `auth.py`, and `binary.py`. Present the JSON/multipart request boundaries, protected endpoints, and the fixed-width `memoryview`/`struct` parser. |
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

This project is a local educational simulator and stock-research prototype, not a real brokerage system. The original matching-engine simulator uses its own local order book; the separate stock terminal can display provider-supplied real market data when configured. It provides basic local account sign-in for the demo, not production identity or security controls. It does not connect to an exchange or broker, provide financial advice, or execute real-money trades. Keep MongoDB, Uvicorn, and Vite bound to localhost. Never present the matching-engine demo book as real market data.

## Stock research terminal and paper trading

The customer experience includes `/terminal`, `/watchlist`, `/portfolio`, `/paper-orders`, and `/paper-history`. The `/terminal` workspace provides the configured NSE/US stock universe, company/ticker/exchange search, provider quote and source timestamp, market state, historical TradingView Lightweight Charts candlesticks and volume, timeframe selection, SMA(20), EMA(20), Bollinger Bands, RSI(14), and MACD(12,26,9). The watchlist page loads saved-stock quotes when opened and lets customers refresh them on demand. Indicator values are withheld until their calculation warm-up periods are met. Historical candles are not presented as a live stream.

Each customer receives a persisted INR paper account at signup (default ₹10,00,000). A USD paper account (default $100,000) is initialized on first USD access. Account defaults can be changed in Admin → Paper Trading; persisted settings override `.env` defaults on restart and apply only to new accounts. Existing account balances are not reset on login or when defaults change.

The separate paper ledger is virtual-only and never routes orders to the existing `/trade` matching engine. It supports opening LONG and SHORT positions with market and limit orders, pending-order cancellation, full/partial position closes, customer-scoped order and transaction history, account equity, realized/unrealized P&L, watchlists, portfolio snapshots, and admin account inspection/reset. A required idempotency key prevents a retry from double-submitting the same order. Rejected orders are saved with a reason.

Simulation policy:

- Market entries and position closes fill at the latest backend-fetched provider quote. A quote older than 24 hours or missing a timestamp is blocked for execution. No frontend-supplied price is accepted.
- Limit long entries become eligible when observed price is at or below the limit; limit short entries when price is at or above the limit. They fill all-or-nothing at the limit price when the next authenticated quote is fetched. This is a deterministic educational fill policy, not exchange matching.
- Pending long limits reserve the full limit notional. Pending short limits reserve the 50% shortfall before the simulated sale proceeds are posted. Open short positions hold collateral equal to 150% of opening notional and credit the simulated sale proceeds.
- Partial position closes are supported. Fees, borrowing charges, dividends, corporate actions, partial order fills, margin calls, forced liquidation and exchange/broker behavior are not simulated. Short collateral rules are application simulation rules, not broker permissions.
- Limit orders are checked only when that customer's browser fetches a quote (the visible terminal polls every minute). There is no background execution while the browser is closed. Market data is REST polling, not WebSockets.
- Portfolio equity curves are derived from the most recent 2,000 persisted account-operation snapshots (returned in chronological order). Daily/monthly performance, current open exposure by symbol, realized and unrealized P&L, and execution activity are calculated from persisted ledger records; unrealized P&L reflects the last provider quote successfully applied to each open position. Account analytics are not backfilled with synthetic prices.

The paper ledger uses an append-only `paper_operations` event log and rebuildable `paper_accounts`, `paper_orders`, and `paper_transactions` read projections. The local service lock coordinates a single FastAPI process. Run one Uvicorn worker only; multi-process atomicity and replica-set transactions are not implemented.

Provider setup: place `CHRONOSMATCH_TWELVEDATA_API_KEY` in the backend `.env`, then explicitly set the mode for each exchange only after verifying the plan and symbol entitlement. With no key or unavailable provider, the terminal displays an unavailable state and market orders/position closes are blocked. The software never fabricates stock data. For educational/local use only: no broker connection, real-money deposit, or actual brokerage order execution exists.
