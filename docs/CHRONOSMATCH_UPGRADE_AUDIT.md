# ChronosMatch final implementation audit

Audit date: 4 November 2026. Basis: original supplied project archive, the current working source tree, implementation tests, and current provider documentation. The implementation remains a local educational stock-research and virtual paper-trading application, not a brokerage.

## Product boundary and architecture

The original simulator remains intact: React/Vite frontend, Python/FastAPI/Pydantic backend, PyMongo/MongoDB persistence, and the deterministic in-memory price-time matching engine with append-only event persistence. The new stock domain is additive and isolated:

- `app/market_data.py` handles provider quotes, historical OHLCV normalization, provider exchange-state requests and stock-universe configuration.
- `config/instruments.json` is the local instrument master, editable before server startup. The stable UI symbol maps to the external provider symbol.
- `app/paper_trading.py` owns the virtual INR/USD accounts, idempotent simulated opening/closing orders, reservations, short collateral, P&L, audit events and analytics.
- `app/storage.py` stores user-specific watchlists, app settings, the append-only paper-operation log and rebuildable account/order/transaction projections.
- `app/web.py` exposes authenticated customer and role-protected administrator endpoints.
- React pages cover the trading terminal, portfolio, watchlist, order list, trade history and the existing separate admin console.

Market data is fetched by FastAPI. The API key is read only from backend environment variables; it is not bundled into frontend code or the source ZIP. External quote responses cannot modify the legacy matching engine. A quote can mark one authenticated customer's paper positions and evaluate that customer's pending limit orders, but market-data ingestion never creates a simulated trade by itself.

## Implemented customer capabilities

| Area | Implemented behavior | Boundary / limitation |
|---|---|---|
| Stock catalog | Requested 8 NSE and 7 US instruments, editable JSON instrument master, search by company/ticker/exchange | Restart FastAPI after editing JSON; no in-app symbol CRUD UI |
| Quote/history | Twelve Data REST quote, timestamp and OHLCV candles; OHLC validation and time ordering; explicit unavailable errors | API key, exact symbol coverage and subscription entitlements required; no fake fallback |
| Market state | Provider-reported `/market_state` open/closed result, refreshed by terminal every 5 minutes | If provider result is unavailable, UI shows unavailable; no local-time or holiday inference |
| Charts | Lightweight Charts v5 candlesticks, volume, timeframe buttons, crosshair/zoom/pan/resizing | Historical series only; no chart drawings, deep history paging or WebSocket candle updates |
| Indicators | SMA20, EMA20, Bollinger Bands, RSI14, MACD12/26/9 | Calculated client-side from returned candles with warm-up gating; no fabricated values when history is short |
| Watchlist | One persisted customer-specific watchlist; add/remove supported symbols; refresh quotes | One list per customer; no multiple named lists |
| Paper accounts | INR account at customer signup; USD account on first use; starting defaults configurable and persisted by admins | Virtual balances only; no money deposits or broker integration |
| Long positions | Market/limit opens; cash reservation; partial/full close; realized and unrealized P&L | All-or-nothing order fills, deterministic simulated fill policy |
| Short positions | Market/limit opens; 150% notional collateral rule; simulated sale proceeds; partial/full cover; short P&L | No borrow inventory, interest, margin calls, forced liquidation, or actual broker permissions |
| Orders | OPEN, FILLED, CANCELLED, REJECTED; idempotency keys; rejection reasons; pending order cancel | Limit orders are evaluated only on a customer's quote fetch, not in the background |
| Portfolio | Equity/cash/reservations/collateral, position values, P&L, allocation/activity summaries, persisted equity snapshots, daily/monthly snapshots | Analytics equity curve is bounded to the latest 2,000 account snapshots; unrealized marks depend on the last successful provider quote; no FX conversion between INR and USD accounts |
| Admin | Paper summary, customer paper account snapshots, order inspection, future starting-balance configuration, explicit confirmed reset, audit records, provider configuration status | Does not administer provider licensing or perform symbol CRUD; API provider health is not actively probed by the admin view |

## Paper ledger policy and accounting definitions

- **Available cash:** spendable virtual cash after pending order reservations and collateral rules.
- **Reserved cash:** virtual money locked for pending limit orders.
- **Short collateral:** locked amount for open shorts, currently 150% of opening notional under this simulator's policy.
- **Long market value:** last marked price multiplied by open long quantity.
- **Short liability:** last marked price multiplied by open short quantity.
- **Equity:** available cash + reserved cash + short collateral + long market value − short liability.
- **Unrealized P&L:** long marked value less cost basis, or short entry value less current liability.
- **Realized P&L:** accumulated P&L recorded on partial/full position closes.
- **Total P&L:** current realized plus unrealized P&L. INR and USD accounts are separate and are not converted or consolidated.

The paper ledger appends an operation event before updating read projections. Recovery replays the canonical log if a projection write fails. The portfolio analytics endpoint uses the latest 2,000 account snapshots (then reorders them chronologically) and up to 5,000 recent orders/transactions for its activity breakdowns. This is useful for the local single-process application, but it is not a multi-process atomic transaction design. Only one Uvicorn worker should be used. Do not deploy this ledger as a production brokerage or multi-worker financial system.

### Execution behavior

Market opening orders and position closes use the latest server-fetched provider quote, including its source timestamp. Quotes without timestamps, future timestamps beyond the tolerated skew, or older than 24 hours are rejected for execution. Limit orders reserve cash at submission and are checked when the authenticated customer fetches a new quote: a long is eligible at observed price <= limit, a short at observed price >= limit. To keep the policy deterministic, eligible limit orders execute at the limit price, not at the observed quote. Pending limit orders do not execute if the browser is closed. A terminal tab polls quotes once per minute; each quote refresh may trigger that customer's eligible pending limit orders.

Fees, borrow charges, dividends, corporate actions, partial order fills, stop orders, margin calls, forced liquidation, short borrow availability and exchange/broker execution are not simulated. The 150% short collateral setting is an application policy, not a regulatory or brokerage permission. A quote update itself is not a trade.

## Provider research and licensing considerations

The selected adapter is Twelve Data because one REST API and a WebSocket product cover multiple global exchanges. The delivered implementation uses REST only. Entitlements are exchange- and plan-specific; mode is configured independently for NSE and NASDAQ via `CHRONOSMATCH_MARKET_DATA_MODE_NSE` and `CHRONOSMATCH_MARKET_DATA_MODE_NASDAQ`. The code defaults to `unknown` and does not claim real-time data based solely on the provider name.

| Provider | NSE / India | US equities | Current advertised access (checked 4 Nov 2026) | Assessment |
|---|---|---|---|---|
| Twelve Data | Broad global exchange catalog; exact NSE symbol/timeframe and plan access must be confirmed | Real-time US equities available on current Basic listing | Basic: 8 API credits/minute, 800/day and 8 trial WebSocket credits; lists real-time US equities/ETFs. Grow: 55+ API credits and lists EOD global equities/ETFs plus real-time US equities. Higher tiers add markets/credits. | Best first unified adapter for local experimentation, but this project uses REST and does not use its WebSocket service. Do not assume Basic provides NSE intraday or global EOD. |
| Alpha Vantage | Global equity API categories; verify individual NSE symbols and plan | Yes; real-time/delayed US data is paid | Standard free access is limited (current premium page states 25 API requests/day); premium options unlock higher limits/functions. | Possible alternative for historical/global daily series, but not chosen for the integrated feed. |
| Massive (formerly Polygon) | No NSE coverage is advertised in its stocks product | Broad US stock product | Stocks Basic: EOD, 5 API calls/minute; Starter: 15-minute delayed, currently $29/mo; Advanced: real-time WebSockets/REST, currently $199/mo. Plan and exchange agreements are both required for real-time. | Strong US-only alternative; not a unified NSE+US provider. |
| NSE Data & Analytics | Official NSE data vendor for real-time, snapshots and EOD/historical products | No | Data products and tariffs apply; current NSE tariffs became effective 1 April 2026. Real-time feed levels and 1/5-minute snapshots are separate products. | Strongest official NSE source when licensed; separate US provider still needed. |

Provider-specific notes:

- Twelve Data's `/market_state` endpoint reports exchange open/closed state and costs one API credit per request. The terminal refreshes it about once every five minutes. `/exchange_schedule` is documented at 100 API credits/request and limited to Ultra/Enterprise, so it is not called.
- Twelve Data's current EOD guidance says personal plans are for individual, non-commercial use and business external distribution depends on plan/approval. Confirm display and redistribution rights for the intended use. A locally-run educational prototype is not a grant of third-party data rights.
- Massive says real-time access can require the relevant paid product and signed exchange agreements; a paid tier alone does not guarantee real-time permission.
- The project does not scrape NSE web pages, and it does not expose provider API keys to customers.

Current source links:

- Twelve Data pricing and entitlements: https://twelvedata.com/pricing
- Twelve Data API reference (quotes, time series, market state, WebSocket): https://twelvedata.com/docs
- Twelve Data market-state endpoint: https://twelvedata.com/docs/markets/market-state
- Twelve Data EOD usage guidance (18 Aug 2026): https://support.twelvedata.com/en/articles/12682324-end-of-day-eod-pricing-market-data
- Twelve Data extended-hours availability (12 Jan 2026): https://support.twelvedata.com/en/articles/5195429-pre-post-market-data
- Alpha Vantage premium/usage: https://www.alphavantage.co/premium/ and https://www.alphavantage.co/documentation/
- Massive stocks plans: https://massive.com/stocks
- Massive real-time entitlement and exchange-agreement guidance: https://massive.com/knowledge-base/article/how-quickly-can-i-access-massives-market-date
- NSE real-time data subscription: https://www.nseindia.com/static/market-data/real-time-data-subscription
- NSE data vending and tariffs: https://www.nseindia.com/static/nse-data-and-analytics/data-information-vending

## Local run and security notes

Use the included `setup.ps1`/`start.ps1` or the README macOS/Linux steps. Local MongoDB, FastAPI and Vite bind to localhost; use one Uvicorn worker. Provision the initial administrator with `python -m app.provision_admin`. Set market-data keys only in backend `.env`. `.env`, the MongoDB `data` directory, `.venv`, `node_modules`, and built artifacts are intentionally excluded from the source ZIP. The original matching engine is retained and must not be confused with market exchange pricing.

## Verification performed for this handoff

- Python compilation: `python -m py_compile app/*.py tests/*.py` passed.
- Direct pure-unit execution: 15 paper-ledger test functions plus 10 market-data test functions passed (25 total) using in-memory fakes/provider monkeypatches. The Mongo-backed API tests were not included in this direct run.
- JSX syntax: TypeScript's JSX transpiler parsed all 8 frontend JavaScript/JSX source files with zero syntax errors.
- Full `pytest` and MongoDB/API integration: not executed because this runtime lacks `pymongo` and `mongomock`, and package-registry DNS was unavailable during this session. Run `python -m pip install -r requirements-dev.txt` then `python -m pytest` locally.
- Vite production build: not executed because frontend npm dependencies could not be installed in this runtime. Run `npm ci` and `npm run build` from `frontend/` on a network-enabled machine.
- Provider connection and entitlements: not verified because no actual API key was configured. The final deliverable does not claim live prices are currently flowing.
- No real-money trading or broker connection exists.

## Known remaining limitations

This is a substantial local research and paper-trading prototype, not a production brokerage. There is no provider WebSocket stream, server-side quote cache, market-data failover, market-calendar holiday validation, deeper history pagination, chart drawing tools, symbol CRUD UI, multiple named watchlists, cross-currency consolidation, fees/borrow/dividends/corporate actions, partial order fills, automatic background limit-order worker, margin-call/forced-liquidation engine, multi-worker atomic locking, or formal security review. Provider entitlements and exchange data display rights must be arranged separately. Where data/status is unavailable, the app displays unavailable instead of inferring or fabricating it.
