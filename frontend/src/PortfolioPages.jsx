import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "./api.js";
import Navbar from "./Navbar.jsx";
import "./portfolio.css";

const money = (value, currency = "INR") => Number.isFinite(Number(value))
  ? new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 2 }).format(Number(value))
  : "—";
const number = (value) => Number.isFinite(Number(value)) ? Number(value).toLocaleString() : "—";
const when = (value) => value ? new Date(value).toLocaleString() : "—";
const tone = (value) => Number(value) > 0 ? "pp-positive" : Number(value) < 0 ? "pp-negative" : "";

function PageShell({ user, title, subtitle, children, active = "portfolio", currency = "INR", onCurrencyChange, onNavigate }) {
  return (
    <div className="cm-page-shell">
      <Navbar user={user} active={active} currency={currency} onCurrencyChange={onCurrencyChange} onNavigate={onNavigate} />
      <main className="pp-shell">
        <section className="pp-heading">
          <div>
            <p className="pp-eyebrow">LOCAL SIMULATED ACCOUNT · VIRTUAL CAPITAL</p>
            <h1>{title}</h1>
            <p>{subtitle}</p>
          </div>
          <span className="pp-account-pill">PAPER TRADING ONLY</span>
        </section>
        {children}
        <footer className="pp-footer">
          ChronosMatch · Professional Paper Trading Terminal · Zero Brokerage or Real-Money Execution
        </footer>
      </main>
    </div>
  );
}

function Metric({ label, value, sub, className = "" }) {
  return (
    <article className="pp-metric">
      <span>{label}</span>
      <strong className={className}>{value}</strong>
      {sub && <small>{sub}</small>}
    </article>
  );
}

function EquityChart({ points, currency }) {
  if (!points?.length) return <div className="pp-chart-empty">An equity curve will appear after simulated transactions are executed.</div>;
  const values = points.map((point) => Number(point.equity)).filter(Number.isFinite);
  if (!values.length) return <div className="pp-chart-empty">No valid equity snapshots are available.</div>;
  const min = Math.min(...values);
  const max = Math.max(...values);
  const range = max - min || 1;
  const coords = values.map((value, index) => `${(index / Math.max(1, values.length - 1)) * 960},${180 - ((value - min) / range) * 150}`).join(" ");
  return (
    <div className="pp-chart-wrap">
      <svg viewBox="0 0 960 200" role="img" aria-label="Persisted paper portfolio equity history">
        <line x1="0" y1="180" x2="960" y2="180" stroke="rgba(255,255,255,0.1)" />
        <polyline points={coords} fill="none" stroke="#10b981" strokeWidth="3" strokeLinejoin="round" strokeLinecap="round" />
      </svg>
      <div className="pp-chart-meta">
        <span>Start: {when(points[0].timestamp)}</span>
        <b>Current Equity: {money(values.at(-1), currency)}</b>
        <span>Latest: {when(points.at(-1).timestamp)}</span>
      </div>
    </div>
  );
}

export function PortfolioPage({ user, onNavigate }) {
  const [currency, setCurrency] = useState("INR");
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [refresh, setRefresh] = useState(0);
  const [busyPosition, setBusyPosition] = useState("");
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    try {
      setData(await apiRequest(`/api/paper/analytics?currency=${currency}`));
      setError("");
    } catch (cause) {
      setError(cause.message || "Portfolio analytics could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, [currency]);

  useEffect(() => {
    setLoading(true);
    void load();
  }, [load, refresh]);

  const account = data?.account;
  const positions = account?.positions || [];

  const closePosition = async (position) => {
    const raw = window.prompt(`Enter quantity to close (1–${position.quantity}):`, String(position.quantity));
    if (raw == null) return;
    const qty = Number(raw);
    if (!Number.isSafeInteger(qty) || qty < 1 || qty > position.quantity) {
      setError("Enter a valid whole-number close quantity.");
      return;
    }
    setBusyPosition(position.position_id);
    setError("");
    setNotice("");
    try {
      const response = await apiRequest(`/api/paper/positions/${encodeURIComponent(position.position_id)}/close`, {
        method: "POST",
        body: JSON.stringify({ quantity: qty, idempotency_key: window.crypto.randomUUID() }),
      });
      setNotice(`Position close filled at ${money(response.fill_price, currency)}. Realized P&L: ${money(response.realized_pnl, currency)}.`);
      await load();
    } catch (cause) {
      setError(cause.message || "Position could not be closed.");
    } finally {
      setBusyPosition("");
    }
  };

  const statusItems = Object.entries(data?.order_status_distribution || {});
  const daily = data?.daily_performance || [];

  return (
    <PageShell
      user={user}
      active="portfolio"
      title="Portfolio Analytics &amp; Risk"
      subtitle="Complete equity curve, exposure distribution, realized and unrealized profit & loss calculated from your virtual ledger."
      currency={currency}
      onCurrencyChange={setCurrency}
      onNavigate={onNavigate}
    >
      <div className="pp-toolbar">
        <div className="cm-currency-toggle" style={{ margin: 0 }}>
          <button type="button" className={currency === "INR" ? "active" : ""} onClick={() => setCurrency("INR")}>
            ₹ INR Account
          </button>
          <button type="button" className={currency === "USD" ? "active" : ""} onClick={() => setCurrency("USD")}>
            $ USD Account
          </button>
        </div>
        <button className="pp-button" onClick={() => setRefresh((v) => v + 1)} disabled={loading}>
          ↻ Refresh Portfolio
        </button>
      </div>

      {error && <div className="pp-alert error" role="alert">{error}</div>}
      {notice && <div className="pp-alert success" role="status">{notice}</div>}

      {loading && !data ? (
        <div className="pp-empty">Loading paper portfolio analytics…</div>
      ) : account ? (
        <>
          <section className="pp-metric-grid">
            <Metric
              label="TOTAL EQUITY"
              value={money(account.total_equity, currency)}
              sub={`Initial Virtual Funds: ${money(account.initial_balance, currency)}`}
            />
            <Metric
              label="AVAILABLE CASH"
              value={money(account.available_cash, currency)}
              sub={`Reserved: ${money(account.reserved_cash, currency)}`}
            />
            <Metric
              label="TOTAL REALIZED P&L"
              value={money(account.realized_pnl, currency)}
              sub={`${data.return_percent || "0.00"}% Overall Return`}
              className={tone(account.realized_pnl)}
            />
            <Metric
              label="UNREALIZED P&L"
              value={money(account.unrealized_pnl, currency)}
              sub="Mark-to-Market Valuation"
              className={tone(account.unrealized_pnl)}
            />
            <Metric
              label="OPEN EXPOSURE"
              value={money(account.long_market_value + account.short_liability, currency)}
              sub={`Short Collateral: ${money(account.collateral, currency)}`}
            />
            <Metric
              label="PAPER ACTIVITY"
              value={number(data.trade_count)}
              sub={`${number(data.order_count)} Orders · ${money(data.traded_notional, currency)} Notional`}
            />
          </section>

          <section className="pp-panel">
            <header>
              <div>
                <p className="pp-eyebrow">EQUITY TRAJECTORY</p>
                <h2>Portfolio Performance Curve</h2>
              </div>
              <span className="pp-muted">{data.equity_curve?.length || 0} Snapshots</span>
            </header>
            <EquityChart points={data.equity_curve} currency={currency} />
            <p className="pp-footnote">{data.history_note}</p>
          </section>

          <div className="pp-two-col">
            <section className="pp-panel">
              <header>
                <div>
                  <p className="pp-eyebrow">POSITION MONITOR</p>
                  <h2>Open Positions</h2>
                </div>
                <b>{positions.length} Active</b>
              </header>
              {positions.length ? (
                <div className="pp-table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Instrument</th>
                        <th>Direction</th>
                        <th>Qty</th>
                        <th>Entry</th>
                        <th>Mark</th>
                        <th>Unrealized P&amp;L</th>
                        <th>Action</th>
                      </tr>
                    </thead>
                    <tbody>
                      {positions.map((position) => (
                        <tr key={position.position_id}>
                          <td>
                            <strong>{position.symbol}</strong>
                          </td>
                          <td>
                            <span className={`cm-dir-badge ${position.direction.toLowerCase()}`}>
                              {position.direction}
                            </span>
                          </td>
                          <td>{number(position.quantity)}</td>
                          <td>{money(position.average_entry_price, currency)}</td>
                          <td>{money(position.mark_price, currency)}</td>
                          <td className={tone(position.unrealized_pnl)}>
                            <strong>{money(position.unrealized_pnl, currency)}</strong>
                          </td>
                          <td>
                            <button
                              className="pp-link-button"
                              disabled={!!busyPosition}
                              onClick={() => void closePosition(position)}
                            >
                              {busyPosition === position.position_id ? "Closing…" : "Close"}
                            </button>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="pp-empty">No open positions in your {currency} paper account.</div>
              )}
            </section>

            <section className="pp-panel">
              <header>
                <div>
                  <p className="pp-eyebrow">CAPITAL EXPOSURE</p>
                  <h2>Long vs Short Distribution</h2>
                </div>
              </header>
              <div className="pp-direction-bar">
                <div
                  style={{
                    width: `${
                      data.long_market_value + data.short_market_value
                        ? (data.long_market_value / (data.long_market_value + data.short_market_value)) * 100
                        : 50
                    }%`,
                    background: "#10b981",
                  }}
                />
                <div
                  style={{
                    width: `${
                      data.long_market_value + data.short_market_value
                        ? (data.short_market_value / (data.long_market_value + data.short_market_value)) * 100
                        : 50
                    }%`,
                    background: "#f43f5e",
                  }}
                />
              </div>
              <div className="pp-distribution">
                <span>Long Value: <b>{money(data.long_market_value, currency)}</b></span>
                <span>Short Liability: <b>{money(data.short_market_value, currency)}</b></span>
              </div>
              <h3>Order Execution Breakdown</h3>
              {statusItems.length ? (
                statusItems.map(([label, value]) => (
                  <div className="pp-status-row" key={label}>
                    <span>{label}</span>
                    <b>{value}</b>
                  </div>
                ))
              ) : (
                <p className="pp-muted">No paper orders recorded.</p>
              )}
            </section>
          </div>

          <div className="pp-two-col">
            <section className="pp-panel">
              <header>
                <div>
                  <p className="pp-eyebrow">DAILY VALUATION</p>
                  <h2>Daily Performance</h2>
                </div>
              </header>
              {daily.length ? (
                <div className="pp-table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Date</th>
                        <th>Equity</th>
                        <th>Change</th>
                        <th>Trades</th>
                        <th>Realized P&amp;L</th>
                      </tr>
                    </thead>
                    <tbody>
                      {daily.slice(-15).reverse().map((item) => (
                        <tr key={item.date}>
                          <td>{item.date}</td>
                          <td>{money(item.equity, currency)}</td>
                          <td className={tone(item.change)}>{money(item.change, currency)}</td>
                          <td>{item.trade_count}</td>
                          <td className={tone(item.realized_pnl)}>{money(item.realized_pnl, currency)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="pp-empty">Daily performance ledger will update as trading sessions conclude.</div>
              )}
            </section>

            <section className="pp-panel">
              <header>
                <div>
                  <p className="pp-eyebrow">EXPOSURE BY STOCK</p>
                  <h2>Asset Allocation</h2>
                </div>
              </header>
              {data.asset_allocation?.length ? (
                <div className="pp-table-scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Symbol</th>
                        <th>Direction</th>
                        <th>Market Value</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.asset_allocation.map((item, index) => (
                        <tr key={`${item.symbol}-${item.direction}-${index}`}>
                          <td><strong>{item.symbol}</strong></td>
                          <td>{item.direction}</td>
                          <td>{money(item.market_value, currency)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <div className="pp-empty">No active stock positions to allocate.</div>
              )}
            </section>
          </div>
        </>
      ) : (
        <div className="pp-empty">Portfolio data is unavailable.</div>
      )}
    </PageShell>
  );
}

export function WatchlistPage({ user, onNavigate }) {
  const [catalog, setCatalog] = useState([]);
  const [items, setItems] = useState([]);
  const [quotes, setQuotes] = useState({});
  const [search, setSearch] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    try {
      const [watch, stocks, qts] = await Promise.all([
        apiRequest("/api/watchlist"),
        apiRequest("/api/market/symbols"),
        apiRequest("/api/market/quotes").catch(() => ({})),
      ]);
      setItems(watch.items || []);
      setCatalog(stocks);
      setQuotes(qts || {});
      setError("");
    } catch (cause) {
      setError(cause.message || "Watchlist could not be loaded.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return catalog.filter((item) => !q || `${item.symbol} ${item.name} ${item.exchange}`.toLowerCase().includes(q));
  }, [catalog, search]);

  const add = async (sym) => {
    try {
      const result = await apiRequest("/api/watchlist/items", { method: "POST", body: JSON.stringify({ symbol: sym }) });
      setItems(result.items || []);
      setError("");
    } catch (cause) {
      setError(cause.message || "Could not add stock to watchlist.");
    }
  };

  const remove = async (sym) => {
    try {
      const result = await apiRequest(`/api/watchlist/items/${encodeURIComponent(sym)}`, { method: "DELETE" });
      setItems(result.items || []);
    } catch (cause) {
      setError(cause.message || "Could not remove stock.");
    }
  };

  const symbols = new Set(items.map((item) => item.symbol));

  return (
    <PageShell
      user={user}
      active="watchlist"
      title="Saved Watchlists"
      subtitle="Organize your preferred Indian and US companies, review live quotes, and launch charts instantly."
      onNavigate={onNavigate}
    >
      {error && <div className="pp-alert error" role="alert">{error}</div>}

      <div className="pp-two-col pp-watchlist-layout">
        <section className="pp-panel">
          <header>
            <div>
              <p className="pp-eyebrow">FAVORITES</p>
              <h2>My Watchlist ({items.length})</h2>
            </div>
            <button className="pp-button" onClick={() => void load()} disabled={loading}>
              ↻ Refresh Quotes
            </button>
          </header>

          {loading ? (
            <div className="pp-empty">Loading watchlist…</div>
          ) : items.length ? (
            <div className="pp-watchlist-items">
              {items.map((item) => {
                const q = quotes[item.symbol];
                const isUp = (q?.change_percent || 0) >= 0;
                return (
                  <div className="pp-watch-row" key={item.symbol}>
                    <div className="pp-symbol-badge">{item.exchange === "NSE" ? "🇮🇳" : "🇺🇸"}</div>
                    <div className="pp-watch-copy">
                      <strong>{item.symbol}</strong>
                      <small>{item.name} · {item.exchange}</small>
                    </div>
                    <div className="pp-watch-price">
                      {q ? (
                        <>
                          <strong>{money(q.price, item.currency)}</strong>
                          <span className={`cm-pill-change ${isUp ? "positive" : "negative"}`}>
                            {isUp ? "+" : ""}{Number(q.change_percent || 0).toFixed(2)}%
                          </span>
                        </>
                      ) : (
                        <small>Quote awaiting refresh</small>
                      )}
                    </div>
                    <button
                      type="button"
                      className="pp-link-button"
                      onClick={() => onNavigate ? onNavigate(`/terminal?symbol=${item.symbol}`) : window.location.assign(`/terminal?symbol=${item.symbol}`)}
                    >
                      Trade ↗
                    </button>
                    <button type="button" className="pp-link-button danger" onClick={() => void remove(item.symbol)}>
                      Remove
                    </button>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="pp-empty">Your watchlist is empty. Add companies from the universe on the right.</div>
          )}
        </section>

        <section className="pp-panel">
          <header>
            <div>
              <p className="pp-eyebrow">STOCK SEARCH</p>
              <h2>Supported Equities Universe</h2>
            </div>
          </header>
          <input
            className="pp-search"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search company, ticker, exchange..."
          />
          <div className="cm-table-scroll" style={{ maxHeight: 420 }}>
            {filtered.map((item) => (
              <div className="pp-discover-row" key={item.symbol}>
                <div>
                  <strong>{item.symbol}</strong>
                  <small>{item.name} · {item.exchange} · {item.currency}</small>
                </div>
                <button
                  type="button"
                  className="pp-button small"
                  onClick={() => void add(item.symbol)}
                  disabled={symbols.has(item.symbol)}
                >
                  {symbols.has(item.symbol) ? "Saved" : "+ Watch"}
                </button>
              </div>
            ))}
          </div>
        </section>
      </div>
    </PageShell>
  );
}

export function PaperActivityPage({ user, mode = "orders", onNavigate }) {
  const [currency, setCurrency] = useState("INR");
  const [items, setItems] = useState([]);
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      const rows = await apiRequest(
        mode === "orders" ? "/api/paper/orders?limit=500" : "/api/paper/transactions?limit=500"
      );
      setItems(rows || []);
      setError("");
    } catch (err) {
      setError(err.message || "Failed to load paper activity.");
    } finally {
      setLoading(false);
    }
  }, [mode]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const filtered = items.filter((item) => {
    if (item.currency !== currency) return false;
    if (mode === "orders" && statusFilter !== "ALL" && item.status !== statusFilter) return false;
    return true;
  });

  const cancel = async (id) => {
    try {
      await apiRequest(`/api/paper/orders/${encodeURIComponent(id)}/cancel`, { method: "POST", body: "{}" });
      await loadData();
    } catch (err) {
      setError(err.message || "Could not cancel order.");
    }
  };

  return (
    <PageShell
      user={user}
      active={mode === "orders" ? "orders" : "history"}
      title={mode === "orders" ? "Paper Trading Orders" : "Execution Trade History"}
      subtitle={
        mode === "orders"
          ? "Complete record of open, filled, rejected, and cancelled simulated market and limit orders."
          : "Persisted ledger of simulated trade executions with prices, notional value, and realized profit/loss."
      }
      currency={currency}
      onCurrencyChange={setCurrency}
      onNavigate={onNavigate}
    >
      <div className="pp-toolbar">
        <div className="cm-currency-toggle" style={{ margin: 0 }}>
          <button type="button" className={currency === "INR" ? "active" : ""} onClick={() => setCurrency("INR")}>
            ₹ INR Account
          </button>
          <button type="button" className={currency === "USD" ? "active" : ""} onClick={() => setCurrency("USD")}>
            $ USD Account
          </button>
        </div>

        {mode === "orders" && (
          <div className="cm-filter-tabs" style={{ margin: 0 }}>
            {["ALL", "OPEN", "FILLED", "CANCELLED", "REJECTED"].map((st) => (
              <button
                key={st}
                type="button"
                className={statusFilter === st ? "active" : ""}
                onClick={() => setStatusFilter(st)}
              >
                {st}
              </button>
            ))}
          </div>
        )}

        <button className="pp-button" onClick={() => void loadData()} disabled={loading}>
          ↻ Refresh
        </button>
      </div>

      {error && <div className="pp-alert error" role="alert">{error}</div>}

      <section className="pp-panel">
        {loading ? (
          <div className="pp-empty">Loading records…</div>
        ) : mode === "orders" ? (
          filtered.length ? (
            <div className="pp-table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>Created</th>
                    <th>Symbol</th>
                    <th>Action</th>
                    <th>Type</th>
                    <th>Quantity</th>
                    <th>Limit / Fill</th>
                    <th>Status</th>
                    <th>Reason</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((item) => (
                    <tr key={item.order_id}>
                      <td>{when(item.created_at)}</td>
                      <td><strong>{item.symbol}</strong></td>
                      <td>{item.action.replaceAll("_", " ")}</td>
                      <td>{item.order_type}</td>
                      <td>{number(item.quantity)}</td>
                      <td>{money(item.fill_price ?? item.limit_price, currency)}</td>
                      <td>
                        <span className={`cm-status-pill ${item.status.toLowerCase()}`}>
                          {item.status}
                        </span>
                      </td>
                      <td><small>{item.rejection_reason || "—"}</small></td>
                      <td>
                        {item.status === "OPEN" && (
                          <button className="pp-link-button danger" onClick={() => void cancel(item.order_id)}>
                            Cancel
                          </button>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <div className="pp-empty">No orders matching this filter in your {currency} paper account.</div>
          )
        ) : filtered.length ? (
          <div className="pp-table-scroll">
            <table>
              <thead>
                <tr>
                  <th>Executed At</th>
                  <th>Symbol</th>
                  <th>Action</th>
                  <th>Quantity</th>
                  <th>Price</th>
                  <th>Notional Value</th>
                  <th>Realized P&amp;L</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((item) => (
                  <tr key={item.transaction_id}>
                    <td>{when(item.created_at)}</td>
                    <td><strong>{item.symbol}</strong></td>
                    <td>{item.action.replaceAll("_", " ")}</td>
                    <td>{number(item.quantity)}</td>
                    <td>{money(item.price, currency)}</td>
                    <td>{money(item.notional, currency)}</td>
                    <td className={tone(item.realized_pnl)}>
                      <strong>{item.realized_pnl !== 0 ? money(item.realized_pnl, currency) : "—"}</strong>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="pp-empty">No executions recorded yet in your {currency} account.</div>
        )}
      </section>
    </PageShell>
  );
}

export function AnalyticsPage({ user, onNavigate }) {
  const [currency, setCurrency] = useState("INR");
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiRequest(`/api/paper/analytics?currency=${currency}`)
      .then(setData)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [currency]);

  return (
    <PageShell
      user={user}
      active="analytics"
      title="Trading Performance &amp; Statistics"
      subtitle="Comprehensive performance attribution, win/loss breakdown, and trading execution analytics."
      currency={currency}
      onCurrencyChange={setCurrency}
      onNavigate={onNavigate}
    >
      {loading ? (
        <div className="pp-empty">Calculating trading performance metrics…</div>
      ) : data ? (
        <>
          <section className="pp-metric-grid">
            <Metric label="TOTAL EXECUTIONS" value={number(data.trade_count)} sub="Simulated Fills" />
            <Metric label="TOTAL ORDERS PLACED" value={number(data.order_count)} sub="Market & Limit" />
            <Metric label="CUMULATIVE NOTIONAL" value={money(data.traded_notional, currency)} sub="Volume Traded" />
            <Metric label="PORTFOLIO RETURN" value={`${data.return_percent}%`} className={Number(data.return_percent) >= 0 ? "pp-positive" : "pp-negative"} sub="Return on Starting Capital" />
          </section>

          <div className="pp-two-col">
            <section className="pp-panel">
              <header>
                <div>
                  <p className="pp-eyebrow">ORDER LIFECYCLE</p>
                  <h2>Execution Distribution</h2>
                </div>
              </header>
              {Object.entries(data.order_status_distribution || {}).map(([st, cnt]) => (
                <div className="pp-status-row" key={st}>
                  <span>{st}</span>
                  <strong>{cnt} orders</strong>
                </div>
              ))}
            </section>

            <section className="pp-panel">
              <header>
                <div>
                  <p className="pp-eyebrow">ACTIVITY BY TICKER</p>
                  <h2>Top Traded Equities</h2>
                </div>
              </header>
              {(data.symbol_activity || []).map((s) => (
                <div className="pp-symbol-row" key={s.symbol}>
                  <div>
                    <strong>{s.symbol}</strong>
                    <small>{s.trade_count} trades · {number(s.quantity)} shares</small>
                  </div>
                  <strong>{money(s.notional, currency)}</strong>
                </div>
              ))}
              {!data.symbol_activity?.length && <div className="pp-empty">No trading history recorded yet.</div>}
            </section>
          </div>
        </>
      ) : (
        <div className="pp-empty">Analytics unavailable.</div>
      )}
    </PageShell>
  );
}
