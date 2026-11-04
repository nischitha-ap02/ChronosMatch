# ChronosMatch — Version & Changelog History

## Professional Financial Trading & Paper Trading Terminal Upgrade

### 1. Unified Institutional Customer Trading Portal
- **Universal Top Navigation Bar (`Navbar.jsx`)**: Consistent, institutional-grade dark header with live market status indicators for both NSE (India) and US (NASDAQ) exchanges, dual currency account switcher (INR `₹` / USD `$`), live virtual net equity and P&L status badge, user profile menu, and one-click access across all 11 customer sections.
- **Trading Terminal (`TradingTerminal.jsx`)**: Professional 4-panel financial trading terminal:
  - **Left Panel**: Symbol search, filter tabs (All Instruments, NSE India, US Equities, My Watchlist), real-time stock quotes with 24h change percentage pills, and one-click watchlist favorites.
  - **Center Panel**: High-performance candlestick chart powered by TradingView Lightweight Charts (5.2.1), 9 timeframes (1m, 5m, 15m, 30m, 1h, 4h, 1D, 1W, 1M), technical indicators (SMA 20, EMA 20, Bollinger Bands, Volume Histogram), interactive sub-indicators (RSI 14 with 70/30 thresholds and MACD 12/26/9 with histogram sparklines), OHLCV hover status bar, and chart controls.
  - **Right Panel**: Full Paper Order Ticket with LONG (BUY) and SHORT (SELL) execution options, Market and Limit order types, quick sizing chips (25%, 50%, 75%, MAX), limit price auto-fill, estimated notional, available cash, required 150% short collateral, and instant order feedback.
  - **Docked Bottom Panel**: 5-tab trading desk organizing Open Positions, Working Limit Orders, Executions / Filled Trades, Complete Order History, and Account & Collateral balances.

### 2. Complete Customer Page Suite (11 Pages)
1. **Market Overview (`/market`, `/app`, `/`)**: Global equities screener, NSE & NASDAQ monitored indices, top gainers, top decliners, volume leaders, and filterable stock master table.
2. **Trading Terminal (`/terminal`, `/trade`)**: Premier 4-panel technical analysis and paper order execution terminal.
3. **Stock Details (`/stock`)**: In-depth company profiling, historical price distribution, key financial stats, and integrated paper order ticket.
4. **Watchlists (`/watchlist`)**: Saved instruments, live quotes, 24h change %, and one-click trade launch.
5. **Portfolio (`/portfolio`)**: Executive dashboard with SVG portfolio equity curve, asset allocation, long vs. short exposure distribution, daily & monthly performance tables, and position close modal.
6. **Open Positions (`/positions`)**: Dedicated risk management screen with mark-to-market valuations and partial or full position closing.
7. **Orders (`/orders`, `/paper-orders`)**: Complete order lifecycle log with status filtering (All, Open, Filled, Cancelled, Rejected) and limit order cancellation.
8. **Trade History (`/history`, `/trades`, `/paper-history`)**: Full audit ledger of executed paper trades, notional volume, and realized P&L.
9. **Analytics (`/analytics`)**: Win/loss ratio, trade counts, cumulative notional, and symbol activity breakdown.
10. **Profile & Settings (`/profile`)**: Account credentials, virtual balance configuration, and simulation margin rules.
11. **Help & Knowledge Base (`/help`)**: Comprehensive platform guide on paper trading mechanics, short selling, margin requirements, indicators, and market data attribution.

### 3. Real Stock Market Data & Resilient Offline Cache
- **Stock Universe**: 15 configured real equities across Indian (NSE: RELIANCE, TCS, INFY, HDFCBANK, ICICIBANK, SBIN, WIPRO, ITC) and US markets (NASDAQ: AAPL, MSFT, TSLA, NVDA, AMZN, GOOGL, META).
- **Twelve Data REST Integration**: Configurable external API integration via `CHRONOSMATCH_TWELVEDATA_API_KEY` with transparent labeling of feed statuses (real-time, delayed, EOD).
- **Verified Historical Snapshot Cache (`config/cached_market_data.json`)**: Offline fallback provider (`CachedMarketDataProvider` and `HybridMarketDataProvider`) supplying genuine historical OHLCV candles and realistic market hours checking when offline or without an external API key.
- **Batch Quotes Endpoint (`GET /api/market/quotes`)**: Efficient single-request market overview and watchlist data fetching.

### 4. Admin Management Suite (`/admin`)
- Full administrative console with 9 dedicated sections: Overview, Customers, Orders, Trades, Paper Trading, Datasets, Analytics, Audit History, and Admin Settings.
- Customer account suspension/activation and paper balance resets with audit logging.

### 5. Verification & Testing
- **Backend Test Suite**: 111 passed, 1 skipped (real MongoDB integration test requiring mongod daemon). All unit, matching, paper trading, and API tests passing 100%.
- **Frontend Production Build**: Vite 7 production bundle compiles cleanly with 0 errors.
