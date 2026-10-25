import { useCallback, useEffect, useMemo, useState } from "react";
import { apiRequest } from "./api.js";

function formatTime(value) {
  if (!value) return "—";
  return new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit", second: "2-digit" }).format(new Date(value));
}

function Icon({ name }) {
  const paths = {
    bolt: <path d="m13 2-9 12h7l-1 8 10-13h-7l1-7Z" />,
    refresh: <><path d="M20 7v5h-5" /><path d="M4 17v-5h5" /><path d="M5.6 9a7 7 0 0 1 11.6-2L20 12M4 12l2.8 5a7 7 0 0 0 11.6-2" /></>,
    arrow: <><path d="M7 17 17 7M7 7h10v10" /></>,
    pulse: <path d="M3 12h4l3-8 4 16 3-8h4" />,
  };
  return <svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>;
}

export default function TradingDashboard({ user }) {
  const [health, setHealth] = useState(null);
  const [symbol, setSymbol] = useState("DEMO");
  const [book, setBook] = useState({ bids: [], asks: [] });
  const [metrics, setMetrics] = useState(null);
  const [orders, setOrders] = useState([]);
  const [trades, setTrades] = useState([]);
  const [benchmark, setBenchmark] = useState(null);
  const [side, setSide] = useState("buy");
  const [priceTicks, setPriceTicks] = useState("10100");
  const [quantity, setQuantity] = useState("5");
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const symbols = health?.supported_symbols?.length ? health.supported_symbols : ["DEMO", "AAPL", "MSFT", "ETH-USD"];
  const refresh = useCallback(async (quiet = false) => {
    if (!quiet) setRefreshing(true);
    try {
      const [healthData, bookData, metricsData, orderData, tradeData, benchmarkData] = await Promise.all([
        apiRequest("/api/health"),
        apiRequest(`/api/book/${encodeURIComponent(symbol)}`),
        apiRequest(`/api/metrics?symbol=${encodeURIComponent(symbol)}`),
        apiRequest(`/api/orders?symbol=${encodeURIComponent(symbol)}`),
        apiRequest(`/api/trades?symbol=${encodeURIComponent(symbol)}&limit=25`),
        apiRequest("/api/benchmarks/latest"),
      ]);
      setHealth(healthData);
      setBook(bookData);
      setMetrics(metricsData);
      setOrders(orderData);
      setTrades(tradeData);
      setBenchmark(benchmarkData);
      setError("");
    } catch (cause) {
      setError(cause.message || "Could not reach the local API.");
      setHealth((current) => current ? { ...current, connected: false } : current);
    } finally {
      if (!quiet) setRefreshing(false);
    }
  }, [symbol]);

  useEffect(() => {
    refresh();
    const timer = window.setInterval(() => refresh(true), 3000);
    return () => window.clearInterval(timer);
  }, [refresh]);

  const withAction = async (action, successMessage) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(successMessage);
      await refresh(true);
    } catch (cause) {
      setError(cause.message || "The action could not be completed.");
    } finally {
      setBusy(false);
    }
  };

  const submitOrder = async (event) => {
    event.preventDefault();
    await withAction(async () => {
      await apiRequest("/api/orders", {
        method: "POST",
        body: JSON.stringify({ symbol, side, price_ticks: Number(priceTicks), quantity: Number(quantity) }),
      });
    }, "Order accepted by the matching engine.");
  };

  const cancelOrder = (orderId) => withAction(async () => {
    await apiRequest(`/api/orders/${encodeURIComponent(orderId)}`, { method: "DELETE" });
  }, "Order canceled.");

  const loadDemo = () => {
    if (!window.confirm(`Load synthetic demo orders for ${symbol}?`)) return;
    void withAction(async () => {
      await apiRequest(`/api/demo?symbol=${encodeURIComponent(symbol)}`, {
        method: "POST", body: JSON.stringify({ confirmation: "LOAD DEMO" }),
      });
    }, "Synthetic demo data loaded.");
  };

  const runBenchmark = () => withAction(async () => {
    const result = await apiRequest("/api/benchmarks", {
      method: "POST", body: JSON.stringify({ order_count: 1000, parser_iterations: 10000 }),
    });
    setBenchmark(result);
  }, "Benchmark completed and saved locally.");

  const signOut = async () => {
    try {
      await apiRequest("/api/auth/logout", { method: "POST" });
      window.location.assign("/");
    } catch (cause) {
      setError(cause.message || "Could not sign out.");
    }
  };

  const maxDepth = useMemo(() => Math.max(1, ...book.bids.map((level) => level.total_quantity), ...book.asks.map((level) => level.total_quantity)), [book]);

  return (
    <main className="app-shell">
      <header className="topbar">
        <a href="/" className="brand-lockup brand-link">
          <div className="brand-mark"><Icon name="bolt" /></div>
          <div><div className="brand-name">Chronos<span>Match</span></div><div className="brand-caption">LOCAL MATCHING ENGINE</div></div>
        </a>
        <div className="top-actions">
          <label className="symbol-picker"><span>SYMBOL</span><select value={symbol} onChange={(event) => setSymbol(event.target.value)}>{symbols.map((item) => <option key={item}>{item}</option>)}</select></label>
          <button className="button button-quiet" onClick={() => refresh()} disabled={refreshing}><Icon name="refresh" />{refreshing ? "Refreshing" : "Refresh"}</button>
          <a className="button button-quiet help-link" href="/help">Help</a>
          <span className="account-name">{user?.display_name}</span>
          <button className="button button-outline signout-button" onClick={signOut}>Sign out</button>
          <div className={`connection ${health?.connected ? "is-live" : "is-down"}`}><i />{health?.connected ? "MongoDB connected" : "MongoDB offline"}</div>
        </div>
      </header>

      <section className="intro-row">
        <div><p className="eyebrow">YOUR LOCAL PRACTICE SPACE</p><h1>Welcome, {user?.display_name?.split(" ")[0] || "trader"}</h1><p className="intro-copy">Place practice orders and see how the matching engine works.</p></div>
        <div className="intro-buttons"><a className="button button-outline" href="/help">Read the quick guide</a><button className="button button-primary-soft" onClick={loadDemo} disabled={busy}>Load example</button></div>
      </section>

      {error && <div className="alert alert-error" role="alert">{error}<button onClick={() => setError("")} aria-label="Dismiss">×</button></div>}
      {notice && <div className="alert alert-success" role="status">{notice}<button onClick={() => setNotice("")} aria-label="Dismiss">×</button></div>}

      <section className="metric-grid" aria-label="Market metrics">
        <MetricCard label="BEST BID" value={metrics?.best_bid_ticks ?? "—"} sub="price ticks" tone="green" />
        <MetricCard label="BEST ASK" value={metrics?.best_ask_ticks ?? "—"} sub="price ticks" tone="red" />
        <MetricCard label="TRADES EXECUTED" value={metrics?.executed_trade_count ?? 0} sub={`${metrics?.total_traded_quantity ?? 0} units matched`} />
        <MetricCard label="ACTIVE ORDERS" value={(metrics?.active_buy_orders ?? 0) + (metrics?.active_sell_orders ?? 0)} sub={`${metrics?.active_buy_orders ?? 0} buy · ${metrics?.active_sell_orders ?? 0} sell`} />
      </section>

      <div className="content-grid">
        <section className="panel order-entry-panel">
          <PanelHeading eyebrow="NEW ORDER" title="Place an order" detail="Limit orders only" />
          <form className="order-form" onSubmit={submitOrder}>
            <div className="side-switch" role="group" aria-label="Order side"><button type="button" className={side === "buy" ? "selected buy-selected" : ""} onClick={() => setSide("buy")}>Buy</button><button type="button" className={side === "sell" ? "selected sell-selected" : ""} onClick={() => setSide("sell")}>Sell</button></div>
            <label className="field-label">Price <span>INTEGER TICKS</span><div className="input-wrap"><input type="number" min="1" step="1" required value={priceTicks} onChange={(event) => setPriceTicks(event.target.value)} /><span>ticks</span></div></label>
            <label className="field-label">Quantity <span>WHOLE UNITS</span><div className="input-wrap"><input type="number" min="1" step="1" required value={quantity} onChange={(event) => setQuantity(event.target.value)} /><span>units</span></div></label>
            <button className={`button submit-button ${side === "buy" ? "submit-buy" : "submit-sell"}`} type="submit" disabled={busy || !health?.connected}>{busy ? "Working…" : `Submit ${side} order`}<Icon name="arrow" /></button>
            <p className="form-note">Crossing orders execute at the resting order's price. Remaining quantity joins the book.</p>
          </form>
          <div className="divider" />
          <div className="subheading-row"><h3>Open orders</h3><span className="count-chip">{orders.length}</span></div>
          <div className="table-wrap order-table-wrap"><table><thead><tr><th>ORDER</th><th>SIDE</th><th>PRICE</th><th>OPEN</th><th /></tr></thead><tbody>
            {orders.length ? orders.slice(0, 8).map((order) => <tr key={order.order_id}><td className="mono order-id">{order.order_id.slice(0, 12)}</td><td><span className={`side-tag ${order.side}`}>{order.side}</span></td><td className="mono">{order.price_ticks}</td><td className="mono">{order.remaining_quantity}</td><td className="cell-action"><button className="text-button" onClick={() => cancelOrder(order.order_id)} disabled={busy}>Cancel</button></td></tr>) : <tr><td className="empty-cell" colSpan="5">No open orders for {symbol}.</td></tr>}
          </tbody></table></div>
        </section>

        <div className="right-column">
          <section className="panel book-panel">
            <PanelHeading eyebrow="PRICE-TIME PRIORITY" title="Order book" detail={symbol} />
            <div className="book-head"><span>PRICE (TICKS)</span><span>SIZE</span><span>ORDERS</span></div>
            <div className="book-side asks-side">{book.asks.length ? book.asks.slice(0, 6).reverse().map((level) => <BookRow key={level.price_ticks} level={level} maxDepth={maxDepth} side="ask" />) : <div className="empty-book">No resting asks</div>}</div>
            <div className="spread-line"><span>SPREAD</span><b>{metrics?.best_bid_ticks != null && metrics?.best_ask_ticks != null ? metrics.best_ask_ticks - metrics.best_bid_ticks : "—"}</b><span>ticks</span></div>
            <div className="book-side bids-side">{book.bids.length ? book.bids.slice(0, 6).map((level) => <BookRow key={level.price_ticks} level={level} maxDepth={maxDepth} side="bid" />) : <div className="empty-book">No resting bids</div>}</div>
            <p className="book-footnote">FIFO queue order is preserved within each price level.</p>
          </section>

          <section className="panel trades-panel">
            <PanelHeading eyebrow="RECENT ACTIVITY" title="Trade history" detail={`${trades.length} shown`} />
            <div className="table-wrap"><table><thead><tr><th>TIME</th><th>PRICE</th><th>SIZE</th><th>TAKER</th></tr></thead><tbody>
              {trades.length ? trades.slice(0, 8).map((trade) => <tr key={trade.trade_id}><td className="mono muted-cell">{formatTime(trade.timestamp)}</td><td className="mono">{trade.price_ticks}</td><td className="mono">{trade.quantity}</td><td><span className={`side-tag ${trade.taker_side}`}>{trade.taker_side}</span></td></tr>) : <tr><td className="empty-cell" colSpan="4">No trades recorded yet.</td></tr>}
            </tbody></table></div>
          </section>
        </div>
      </div>

      <details className="advanced-tools">
      <summary>Advanced: engine and parser benchmark</summary>
      <section className="panel performance-panel">
        <div className="performance-copy"><div className="performance-icon"><Icon name="pulse" /></div><div><p className="eyebrow">LOCAL MEASUREMENT</p><h2>Engine &amp; parser benchmark</h2><p>Measures this machine's Python order matching and JSON versus binary message parsing.</p></div></div>
        <div className="benchmark-results">
          {benchmark?.results ? <>
            <BenchmarkValue label="ORDERS / SEC" value={Number(benchmark.results.matching_engine?.throughput_orders_per_second || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })} />
            <BenchmarkValue label="JSON MESSAGES / SEC" value={Number(benchmark.results.parser_comparison?.json?.operations_per_second || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })} />
            <BenchmarkValue label="BINARY MESSAGES / SEC" value={Number(benchmark.results.parser_comparison?.binary_memoryview_struct?.operations_per_second || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })} />
          </> : <span className="benchmark-empty">Run a local benchmark to see measured results.</span>}
        </div>
        <button className="button button-outline benchmark-button" onClick={runBenchmark} disabled={busy || !health?.connected}><Icon name="pulse" />Run benchmark</button>
      </section>
      </details>

      <footer className="footer"><span><span className="footer-dot" />LOCAL ONLY · EDUCATIONAL SIMULATOR</span><span>RESTING-ORDER PRICE · INTEGER TICKS · NO EXCHANGE CONNECTION</span></footer>
    </main>
  );
}

function MetricCard({ label, value, sub, tone = "" }) {
  return <article className={`metric-card ${tone}`}><div className="metric-label">{label}</div><div className="metric-value">{value}</div><div className="metric-sub">{sub}</div></article>;
}

function PanelHeading({ eyebrow, title, detail }) {
  return <div className="panel-heading"><div><p className="eyebrow">{eyebrow}</p><h2>{title}</h2></div><span className="panel-detail">{detail}</span></div>;
}

function BookRow({ level, maxDepth, side }) {
  const width = `${Math.max(4, (level.total_quantity / maxDepth) * 100)}%`;
  return <div className={`book-row ${side}`}><i style={{ width }} /><strong className="mono">{level.price_ticks}</strong><span className="mono">{level.total_quantity}</span><span className="mono">{level.order_ids.length}</span></div>;
}

function BenchmarkValue({ label, value }) {
  return <div className="benchmark-value"><span>{label}</span><b>{value}</b></div>;
}

