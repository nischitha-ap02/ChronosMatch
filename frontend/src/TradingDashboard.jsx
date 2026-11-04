import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { apiRequest } from "./api.js";

const PAGES = [
  { key: "dashboard", href: "/app", label: "Dashboard" },
  { key: "terminal", href: "/terminal", label: "Stock terminal" },
  { key: "trade", href: "/trade", label: "Trade" },
  { key: "market", href: "/market", label: "Market" },
  { key: "orders", href: "/orders", label: "My orders" },
  { key: "trades", href: "/trades", label: "My trades" },
  { key: "profile", href: "/profile", label: "Profile & analytics" },
  { key: "help", href: "/help", label: "Help" },
];

const PAGE_INFO = {
  dashboard: ["Your practice dashboard", "A live snapshot of your selected simulator market and your own activity."],
  trade: ["Place an order", "Choose limit or market, a side, a symbol, and a whole-unit quantity. Limit orders also take a price in integer ticks."],
  market: ["Market order book", "Shared resting liquidity and executed trades for the selected symbol."],
  orders: ["My orders", "Review your submitted orders and cancel any active remainder."],
  trades: ["My trades", "Review executions in which one of your orders participated."],
  profile: ["Profile & analytics", "Your local account details and persisted activity totals."],
};

function formatTime(value) {
  if (!value) return "—";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "—" : new Intl.DateTimeFormat(undefined, {
    dateStyle: "medium",
    timeStyle: "medium",
  }).format(date);
}

function statusText(value) {
  return String(value || "unknown").replaceAll("_", " ");
}

function utcDateInput(offsetDays = 0) {
  const date = new Date();
  date.setUTCDate(date.getUTCDate() + offsetDays);
  return date.toISOString().slice(0, 10);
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

export default function TradingDashboard({ user, page = "dashboard" }) {
  const [accountUser, setAccountUser] = useState(user);
  const [profileName, setProfileName] = useState(user ? user.display_name : "");
  const [profileEmail, setProfileEmail] = useState(user ? user.email : "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [profileBusy, setProfileBusy] = useState(false);
  const [health, setHealth] = useState(null);
  const [symbol, setSymbol] = useState("DEMO");
  const [book, setBook] = useState({ bids: [], asks: [] });
  const [metrics, setMetrics] = useState(null);
  const [orders, setOrders] = useState([]);
  const [myTrades, setMyTrades] = useState([]);
  const [marketTrades, setMarketTrades] = useState([]);
  const [summary, setSummary] = useState(null);
  const [symbolSummary, setSymbolSummary] = useState(null);
  const [profileAnalytics, setProfileAnalytics] = useState(null);
  const [profileAnalyticsLoading, setProfileAnalyticsLoading] = useState(false);
  const [profileAnalyticsError, setProfileAnalyticsError] = useState("");
  const [profileAnalyticsSymbol, setProfileAnalyticsSymbol] = useState("all");
  const [profileDateFrom, setProfileDateFrom] = useState(() => utcDateInput(-29));
  const [profileDateTo, setProfileDateTo] = useState(() => utcDateInput());
  const [profileInterval, setProfileInterval] = useState("day");
  const [profileRefreshKey, setProfileRefreshKey] = useState(0);
  const [benchmark, setBenchmark] = useState(null);
  const [side, setSide] = useState("buy");
  const [orderType, setOrderType] = useState("limit");
  const [live, setLive] = useState(true);
  const [lastUpdated, setLastUpdated] = useState(null);
  const inFlight = useRef(false);
  const [priceTicks, setPriceTicks] = useState("10100");
  const [quantity, setQuantity] = useState("5");
  const [statusFilter, setStatusFilter] = useState("all");
  const [lastSubmission, setLastSubmission] = useState(null);
  const [busy, setBusy] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const symbols = health && health.supported_symbols && health.supported_symbols.length
    ? health.supported_symbols
    : ["DEMO", "AAPL", "MSFT", "ETH-USD"];

  const refresh = useCallback(async (quiet = false) => {
    if (!quiet) setRefreshing(true);
    try {
      const selected = encodeURIComponent(symbol);
      const values = await Promise.all([
        apiRequest("/api/health"),
        apiRequest("/api/book/" + selected),
        apiRequest("/api/metrics?symbol=" + selected),
        apiRequest("/api/my/orders?symbol=" + selected + "&limit=500"),
        apiRequest("/api/my/trades?symbol=" + selected + "&limit=500"),
        apiRequest("/api/trades?symbol=" + selected + "&limit=25"),
        apiRequest("/api/my/summary"),
        apiRequest("/api/my/summary?symbol=" + selected),
        apiRequest("/api/benchmarks/latest"),
      ]);
      setHealth(values[0]);
      setBook(values[1]);
      setMetrics(values[2]);
      setOrders(values[3]);
      setMyTrades(values[4]);
      setMarketTrades(values[5]);
      setSummary(values[6]);
      setSymbolSummary(values[7]);
      setBenchmark(values[8]);
      setLastUpdated(new Date());
      setError("");
    } catch (cause) {
      if (cause.status === 401) {
        window.location.replace("/login?next=" + encodeURIComponent(window.location.pathname));
        return;
      }
      setError(cause.message || "Could not load simulator data. Please refresh and try again.");
      setHealth((current) => current ? { ...current, connected: false } : current);
    } finally {
      setLoaded(true);
      if (!quiet) setRefreshing(false);
    }
  }, [symbol]);

  useEffect(() => {
    setLoaded(false);
    refresh();
  }, [refresh]);

  // Live updates: poll every 2 seconds while the tab is visible. A new request is
  // never started while the previous one is still running.
  useEffect(() => {
    if (!live) return undefined;
    const tick = async () => {
      if (document.visibilityState !== "visible" || inFlight.current) return;
      inFlight.current = true;
      try { await refresh(true); } finally { inFlight.current = false; }
    };
    const timer = window.setInterval(tick, 2000);
    document.addEventListener("visibilitychange", tick);
    return () => {
      window.clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
  }, [live, refresh]);

  useEffect(() => {
    if (page !== "profile") return undefined;
    if (profileDateFrom && profileDateTo && profileDateFrom > profileDateTo) {
      setProfileAnalyticsError("Start date must be on or before the end date.");
      setProfileAnalytics(null);
      return undefined;
    }
    let active = true;
    setProfileAnalyticsLoading(true);
    setProfileAnalyticsError("");
    const params = new URLSearchParams({
      interval: profileInterval,
      date_from: `${profileDateFrom}T00:00:00Z`,
      date_to: `${profileDateTo}T23:59:59.999Z`,
    });
    if (profileAnalyticsSymbol !== "all") params.set("symbol", profileAnalyticsSymbol);
    apiRequest(`/api/my/analytics?${params.toString()}`)
      .then((result) => { if (active) setProfileAnalytics(result); })
      .catch((cause) => {
        if (!active) return;
        if (cause.status === 401) {
          window.location.replace("/login?next=" + encodeURIComponent(window.location.pathname));
          return;
        }
        setProfileAnalytics(null);
        setProfileAnalyticsError(cause.message || "Trading analytics could not be loaded.");
      })
      .finally(() => { if (active) setProfileAnalyticsLoading(false); });
    return () => { active = false; };
  }, [page, profileAnalyticsSymbol, profileDateFrom, profileDateTo, profileInterval, profileRefreshKey]);

  const perform = async (action, message) => {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await action();
      setNotice(typeof message === "function" ? message(result) : message);
      await refresh(true);
      return result;
    } catch (cause) {
      if (cause.status === 401) {
        window.location.replace("/login?next=" + encodeURIComponent(window.location.pathname));
        return null;
      }
      setError(cause.message || "The action could not be completed.");
      return null;
    } finally {
      setBusy(false);
    }
  };

  const submitOrder = async (event) => {
    event.preventDefault();
    const isMarket = orderType === "market";
    const price = Number(priceTicks);
    const size = Number(quantity);
    const priceOk = isMarket || (Number.isSafeInteger(price) && price > 0);
    if (!priceOk || !Number.isSafeInteger(size) || size <= 0) {
      setError(isMarket ? "Enter a positive whole-number quantity." : "Enter a positive whole-number price and quantity.");
      return;
    }
    const result = await perform(
      async () => apiRequest("/api/orders", {
        method: "POST",
        body: JSON.stringify(isMarket
          ? { symbol, side, order_type: "market", quantity: size }
          : { symbol, side, order_type: "limit", price_ticks: price, quantity: size }),
      }),
      (response) => {
        setLastSubmission(response);
        const fillCount = response.trades.length;
        if (response.order.order_type === "market" && response.order.remaining_quantity > 0) {
          return "Market order filled " + response.order.filled_quantity + " of " + response.order.original_quantity + " units. The other " + response.order.remaining_quantity + " were canceled because the book had no more liquidity.";
        }
        return "Order " + statusText(response.order.status) + ". " + fillCount + " execution" + (fillCount === 1 ? "" : "s") + " recorded.";
      },
    );
    if (result) setLastSubmission(result);
  };

  const cancelOrder = (orderId) => {
    if (!window.confirm(`Cancel the remaining quantity of order ${orderId}?`)) return;
    return perform(
      () => apiRequest("/api/orders/" + encodeURIComponent(orderId), { method: "DELETE" }),
      "Order remainder canceled.",
    );
  };

  const runBenchmark = () => perform(async () => {
    const result = await apiRequest("/api/benchmarks", {
      method: "POST",
      body: JSON.stringify({ order_count: 1000, parser_iterations: 10000 }),
    });
    setBenchmark(result);
    return result;
  }, "Local benchmark completed and saved.");

  const signOut = async () => {
    try {
      await apiRequest("/api/auth/logout", { method: "POST" });
      window.location.assign("/");
    } catch (cause) {
      setError(cause.message || "Could not sign out.");
    }
  };

  const saveProfile = async (event) => {
    event.preventDefault();
    setProfileBusy(true);
    setError("");
    setNotice("");
    const updates = { display_name: profileName };
    if (profileEmail.trim().toLowerCase() !== accountUser.email) {
      updates.email = profileEmail;
      updates.current_password = currentPassword;
    }
    try {
      const updated = await apiRequest("/api/auth/me", {
        method: "PATCH",
        body: JSON.stringify(updates),
      });
      setAccountUser(updated);
      setProfileName(updated.display_name);
      setProfileEmail(updated.email);
      setCurrentPassword("");
      setNotice("Profile updated.");
    } catch (cause) {
      setError(cause.message || "Profile could not be updated.");
    } finally {
      setProfileBusy(false);
    }
  };

  const maxDepth = useMemo(
    () => Math.max(1, ...book.bids.map((level) => level.total_quantity), ...book.asks.map((level) => level.total_quantity)),
    [book],
  );
  const pageInfo = PAGE_INFO[page] || PAGE_INFO.dashboard;
  const activeOrders = symbolSummary
    ? symbolSummary.open_orders + symbolSummary.partially_filled_orders
    : 0;
  const visibleOrders = statusFilter === "all" ? orders : orders.filter((order) => order.status === statusFilter);
  const bestBid = metrics && metrics.best_bid_ticks != null ? metrics.best_bid_ticks : "—";
  const bestAsk = metrics && metrics.best_ask_ticks != null ? metrics.best_ask_ticks : "—";

  return (
    <main className="app-shell portal-shell">
      <header className="topbar portal-topbar">
        <a href="/" className="brand-lockup brand-link">
          <div className="brand-mark"><Icon name="bolt" /></div>
          <div><div className="brand-name">Chronos<span>Match</span></div><div className="brand-caption">LOCAL PRACTICE PORTAL</div></div>
        </a>
        <div className="top-actions">
          <label className="symbol-picker"><span>SYMBOL</span><select aria-label="Selected market symbol" value={symbol} onChange={(event) => setSymbol(event.target.value)}>{symbols.map((item) => <option key={item}>{item}</option>)}</select></label>
          <button className="button button-quiet" onClick={() => { void refresh(); setProfileRefreshKey((value) => value + 1); }} disabled={refreshing}><Icon name="refresh" />{refreshing ? "Refreshing" : "Refresh"}</button>
          <button type="button" className={"button button-quiet live-toggle" + (live ? " is-on" : "")} aria-pressed={live} onClick={() => setLive((value) => !value)} title="Refresh the dashboard automatically every 2 seconds"><i aria-hidden="true" />{live ? "Live" : "Paused"}{lastUpdated ? " · " + lastUpdated.toLocaleTimeString() : ""}</button>
          <span className="account-name">{accountUser && accountUser.display_name}</span>
          <button className="button button-outline signout-button" onClick={signOut}>Sign out</button>
          <div className={"connection " + (health && health.connected ? "is-live" : "is-down")} role="status"><i />{health && health.connected ? "Simulator connected" : "Service unavailable"}</div>
        </div>
      </header>

      <nav className="portal-nav" aria-label="Customer navigation">
        {PAGES.map((item) => (
          <a key={item.key} href={item.href} className={item.key === page ? "active" : ""} aria-current={item.key === page ? "page" : undefined}>{item.label}</a>
        ))}
      </nav>

      <section className="intro-row portal-intro">
        <div><p className="eyebrow">CUSTOMER PRACTICE SPACE · {symbol}</p><h1>{page === "dashboard" ? "Welcome, " + (accountUser && accountUser.display_name ? accountUser.display_name.split(" ")[0] : "trader") : pageInfo[0]}</h1><p className="intro-copy">{page === "dashboard" ? pageInfo[1] : pageInfo[1]}</p></div>
        <div className="intro-buttons"><a className="button button-outline" href="/help">Help &amp; guide</a></div>
      </section>

      {error && <div className="alert alert-error" role="alert">{error}<button onClick={() => setError("")} aria-label="Dismiss error">×</button></div>}
      {notice && <div className="alert alert-success" role="status">{notice}<button onClick={() => setNotice("")} aria-label="Dismiss notification">×</button></div>}
      {!loaded && !error && <div className="portal-loading" role="status">Loading your simulator data…</div>}
      {loaded && error && !health && <div className="panel portal-retry"><p>Simulator data is not available right now.</p><button className="button button-outline" onClick={() => refresh()} disabled={refreshing}>Try again</button></div>}

      {loaded && page === "dashboard" && (
        <>
          <section className="metric-grid" aria-label="Selected market and personal activity">
            <MetricCard label="BEST BID" value={bestBid} sub="price ticks" tone="green" />
            <MetricCard label="BEST ASK" value={bestAsk} sub="price ticks" tone="red" />
            <MetricCard label="YOUR ACTIVE ORDERS" value={activeOrders} sub="selected symbol · all saved orders" />
            <MetricCard label="YOUR TRADES" value={symbolSummary ? symbolSummary.trade_count : 0} sub="selected symbol · all saved executions" />
          </section>
          <section className="portal-link-grid" aria-label="Portal pages">
            <QuickLink href="/terminal" title="Stock terminal" detail="Explore supported equities with provider-backed quotes and candlestick history." />
            <QuickLink href="/trade" title="Exchange simulator" detail="Submit practice orders to the existing independent matching engine." />
            <QuickLink href="/market" title="Market" detail="Review the live book and market trades." />
            <QuickLink href="/orders" title="My orders" detail={orders.length + " orders in your selected-symbol history."} />
            <QuickLink href="/trades" title="My trades" detail={myTrades.length + " executions involving your orders."} />
            <QuickLink href="/profile" title="Profile & analytics" detail="View your account details and saved activity totals." />
            <QuickLink href="/help" title="Help" detail="Learn order entry, matching, and status meanings." />
          </section>
          <div className="content-grid portal-content-grid">
            <section className="panel">
              <PanelHeading eyebrow="YOUR ACTIVITY" title="Recent executions" detail={myTrades.length + " for " + symbol} />
              <TradeTable trades={myTrades.slice(0, 8)} empty="Your orders have not executed in this symbol yet." />
            </section>
            <section className="panel book-panel">
              <PanelHeading eyebrow="SHARED MARKET" title="Order book preview" detail={symbol} />
              <div className="book-head"><span>PRICE (TICKS)</span><span>SIZE</span><span>ORDERS</span></div>
              <BookContents book={book} maxDepth={maxDepth} />
              <a className="portal-inline-link" href="/market">Open full market page →</a>
            </section>
          </div>
          <BenchmarkPanel benchmark={benchmark} busy={busy} connected={Boolean(health && health.connected)} onRun={runBenchmark} />
        </>
      )}

      {loaded && page === "trade" && (
        <div className="content-grid portal-trade-grid">
          <section className="panel order-entry-panel">
            <PanelHeading eyebrow="NEW ORDER" title={orderType === "market" ? "Market order ticket" : "Limit order ticket"} detail={orderType === "market" ? "Best available price · whole units" : "Integer ticks · whole units"} />
            <form className="order-form portal-order-form" onSubmit={submitOrder}>
              <div className="side-switch" role="group" aria-label="Order side">
                <button type="button" className={side === "buy" ? "selected buy-selected" : ""} aria-pressed={side === "buy"} onClick={() => setSide("buy")}>Buy</button>
                <button type="button" className={side === "sell" ? "selected sell-selected" : ""} aria-pressed={side === "sell"} onClick={() => setSide("sell")}>Sell</button>
              </div>
              <div className="side-switch order-type-switch" role="group" aria-label="Order type">
                <button type="button" className={orderType === "limit" ? "selected buy-selected" : ""} aria-pressed={orderType === "limit"} onClick={() => setOrderType("limit")}>Limit</button>
                <button type="button" className={orderType === "market" ? "selected buy-selected" : ""} aria-pressed={orderType === "market"} onClick={() => setOrderType("market")}>Market</button>
              </div>
              {orderType === "limit" && <label className="field-label">Limit price <span>INTEGER TICKS</span><div className="input-wrap"><input type="number" min="1" step="1" required value={priceTicks} onChange={(event) => setPriceTicks(event.target.value)} /><span>ticks</span></div></label>}
              <label className="field-label">Quantity <span>WHOLE UNITS</span><div className="input-wrap"><input type="number" min="1" step="1" required value={quantity} onChange={(event) => setQuantity(event.target.value)} /><span>units</span></div></label>
              <button className={"button submit-button " + (side === "buy" ? "submit-buy" : "submit-sell")} type="submit" disabled={busy || !(health && health.connected)}>{busy ? "Submitting…" : "Submit " + side + " " + orderType}<Icon name="arrow" /></button>
              <p className="form-note">{orderType === "market" ? "A market order buys or sells right away at the best prices in the book, one price level at a time. Any part the book cannot fill is canceled; it never rests in the book." : "A crossing order matches at the resting order’s price. Any unfilled remainder stays active in the book."}</p>
            </form>
            <div className="divider" />
            <PanelHeading eyebrow="ORDER SUMMARY" title="Review before submitting" detail="Practice data only" />
            <dl className="order-summary">
              <div><dt>Side</dt><dd className={"side-tag " + side}>{side}</dd></div>
              <div><dt>Symbol</dt><dd>{symbol}</dd></div>
              <div><dt>{orderType === "market" ? "Price" : "Limit price"}</dt><dd className="mono">{orderType === "market" ? "Best available" : (priceTicks || "—") + " ticks"}</dd></div>
              <div><dt>Quantity</dt><dd className="mono">{quantity || "—"} units</dd></div>
            </dl>
            {lastSubmission && <div className="submission-result" role="status">
              <div><b>Latest order result</b><span className={"status-pill status-" + lastSubmission.order.status}>{statusText(lastSubmission.order.status)}</span></div>
              <p>Order {lastSubmission.order.order_id} · {lastSubmission.order.filled_quantity} filled · {lastSubmission.order.remaining_quantity} remaining</p>
              {lastSubmission.trades.length > 0 && <>
                <p>{lastSubmission.trades.length} execution record(s) returned by the API.</p>
                <ul className="submission-fills">{lastSubmission.trades.map((trade) => <li key={trade.trade_id}><span className="mono">{trade.trade_id}</span> · {trade.price_ticks} ticks × {trade.quantity} units</li>)}</ul>
              </>}
            </div>}
          </section>
          <section className="panel book-panel">
            <PanelHeading eyebrow="CURRENT MARKET" title="Opposite-side liquidity" detail={symbol} />
            <div className="best-price-row"><div><span>BEST BID</span><b className="green-text">{bestBid}</b></div><div><span>BEST ASK</span><b className="red-text">{bestAsk}</b></div></div>
            <div className="book-head"><span>PRICE (TICKS)</span><span>SIZE</span><span>ORDERS</span></div>
            <BookContents book={book} maxDepth={maxDepth} />
            <p className="book-footnote">Compare your limit price with the opposite side. An order that does not cross can remain open.</p>
          </section>
        </div>
      )}

      {loaded && page === "market" && (
        <>
          <section className="metric-grid" aria-label="Market data">
            <MetricCard label="BEST BID" value={bestBid} sub="highest resting buy" tone="green" />
            <MetricCard label="BEST ASK" value={bestAsk} sub="lowest resting sell" tone="red" />
            <MetricCard label="MARKET TRADES" value={metrics ? metrics.executed_trade_count : 0} sub="selected symbol" />
            <MetricCard label="QUANTITY TRADED" value={metrics ? metrics.total_traded_quantity : 0} sub="selected symbol" />
          </section>
          <div className="content-grid portal-content-grid">
            <section className="panel book-panel">
              <PanelHeading eyebrow="SHARED MARKET DATA" title="Order book" detail={symbol} />
              <div className="best-price-row"><div><span>BEST BID</span><b className="green-text">{bestBid}</b></div><div><span>BEST ASK</span><b className="red-text">{bestAsk}</b></div><div><span>SPREAD</span><b>{metrics && metrics.best_bid_ticks != null && metrics.best_ask_ticks != null ? metrics.best_ask_ticks - metrics.best_bid_ticks : "—"}</b></div></div>
              <div className="book-head"><span>PRICE (TICKS)</span><span>SIZE</span><span>ORDERS</span></div>
              <BookContents book={book} maxDepth={maxDepth} />
              <p className="book-footnote">Best price is considered first. At an equal price, orders are matched FIFO. This market view is shared by signed-in simulator accounts.</p>
            </section>
            <section className="panel trades-panel">
              <PanelHeading eyebrow="ALL MARKET EXECUTIONS" title="Recent trades" detail={marketTrades.length + " shown"} />
              <TradeTable trades={marketTrades} empty="No executions have been recorded for this symbol." />
            </section>
          </div>
        </>
      )}

      {loaded && page === "orders" && (
        <section className="panel portal-history-panel">
          <div className="history-toolbar">
            <PanelHeading eyebrow="PRIVATE TO YOUR ACCOUNT" title="My orders" detail={orders.length + " for " + symbol} />
            <label className="history-filter">Status<select value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="all">All statuses</option><option value="open">Open</option><option value="partially_filled">Partially filled</option><option value="filled">Filled</option><option value="canceled">Canceled</option></select></label>
          </div>
          <OrdersTable orders={visibleOrders} busy={busy} onCancel={cancelOrder} />
          <p className="book-footnote">Only orders submitted by your account appear here. Open and partially filled orders can be canceled; a cancellation removes only the remaining quantity.</p>
        </section>
      )}

      {loaded && page === "trades" && (
        <section className="panel portal-history-panel">
          <PanelHeading eyebrow="PRIVATE TO YOUR ACCOUNT" title="My trades" detail={myTrades.length + " for " + symbol} />
          <TradeTable trades={myTrades} empty="No trades involving your orders have been recorded for this symbol." personal />
          <p className="book-footnote">A trade appears here if one of your own orders was the maker or taker. Market-wide executions are on the Market page.</p>
        </section>
      )}

      {loaded && page === "profile" && (
        <>
          <section className="profile-card panel">
            <div className="profile-avatar" aria-hidden="true">{accountUser && accountUser.display_name ? accountUser.display_name.slice(0, 1).toUpperCase() : "C"}</div>
            <div><p className="eyebrow">LOCAL CUSTOMER ACCOUNT</p><h2>{accountUser && accountUser.display_name}</h2><p>{accountUser && accountUser.email}</p><span className="profile-local-badge">Signed in to this simulator</span><p className="profile-created">Account created {accountUser?.created_at ? formatTime(accountUser.created_at) : "date unavailable"}</p></div>
          </section>
          <section className="panel profile-edit-panel">
            <PanelHeading eyebrow="ACCOUNT DETAILS" title="Update your profile" detail="Customer account" />
            <form className="profile-edit-form" onSubmit={saveProfile}>
              <label>Display name<input autoComplete="name" required minLength="2" maxLength="50" value={profileName} onChange={(event) => setProfileName(event.target.value)} /></label>
              <label>Email address<input type="email" autoComplete="email" required maxLength="254" value={profileEmail} onChange={(event) => setProfileEmail(event.target.value)} /></label>
              <label className="profile-current-password">Current password <span>Required only when changing email</span><input type="password" autoComplete="current-password" minLength="8" maxLength="128" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} /></label>
              <button className="button button-outline" type="submit" disabled={profileBusy}>{profileBusy ? "Saving…" : "Save profile"}</button>
            </form>
            <p className="book-footnote">Your account role is managed by the application and cannot be changed from this form.</p>
          </section>
          <section className="metric-grid profile-metrics" aria-label="All-time customer trading statistics">
            <MetricCard label="SUBMITTED ORDERS" value={summary ? summary.order_count : 0} sub="accepted by the simulator · all symbols" />
            <MetricCard label="OPEN ORDERS" value={summary ? summary.open_orders : 0} sub="all symbols" tone="green" />
            <MetricCard label="PARTIALLY FILLED" value={summary ? summary.partially_filled_orders : 0} sub="remaining quantity may be canceled" />
            <MetricCard label="FILLED ORDERS" value={summary ? summary.filled_orders : 0} sub="completed by quantity" />
            <MetricCard label="CANCELED ORDERS" value={summary ? summary.canceled_orders : 0} sub="canceled order records" />
            <MetricCard label="EXECUTED TRADES" value={summary ? summary.trade_count : 0} sub="executions involving your orders" />
            <MetricCard label="EXECUTED QUANTITY" value={summary ? summary.total_traded_quantity : 0} sub="units · not a currency value" />
          </section>
          <section className="panel profile-status-panel">
            <PanelHeading eyebrow="ORDER OUTCOMES" title="All-time status distribution" detail="All symbols" />
            <div className="status-summary-row"><StatusCount label="Open" value={summary ? summary.open_orders : 0} /><StatusCount label="Partially filled" value={summary ? summary.partially_filled_orders : 0} /><StatusCount label="Filled" value={summary ? summary.filled_orders : 0} /><StatusCount label="Canceled" value={summary ? summary.canceled_orders : 0} /></div>
            <StatusDistribution summary={summary} />
            <p className="book-footnote">These accepted order and execution totals are calculated from records belonging to your signed-in account. Trade quantity is not profit, loss, balance, or portfolio value.</p>
          </section>
          <section className="panel profile-analytics-filters">
            <PanelHeading eyebrow="FILTERED ACTIVITY" title="Trading analytics" detail="UTC dates · up to 366 days" />
            <div className="analytics-filter-grid">
              <label>Symbol<select value={profileAnalyticsSymbol} onChange={(event) => setProfileAnalyticsSymbol(event.target.value)}><option value="all">All supported symbols</option>{symbols.map((item) => <option key={item} value={item}>{item}</option>)}</select></label>
              <label>From date (UTC)<input type="date" value={profileDateFrom} onChange={(event) => setProfileDateFrom(event.target.value)} /></label>
              <label>To date (UTC)<input type="date" value={profileDateTo} onChange={(event) => setProfileDateTo(event.target.value)} /></label>
              <label>Bucket<select value={profileInterval} onChange={(event) => setProfileInterval(event.target.value)}><option value="day">Daily</option><option value="week">Weekly</option></select></label>
            </div>
            <p className="book-footnote">Daily buckets use UTC calendar days. Weekly buckets start on Monday UTC. The chart measures executed units only; it does not estimate returns.</p>
          </section>
          {profileAnalyticsError && <div className="alert alert-error" role="alert">{profileAnalyticsError}</div>}
          {profileAnalyticsLoading && <div className="portal-loading" role="status">Loading your filtered trading analytics…</div>}
          {!profileAnalyticsLoading && profileAnalytics && <>
            <div className="content-grid profile-analytics-grid">
              <section className="panel analytics-chart-panel">
                <PanelHeading eyebrow="EXECUTED QUANTITY" title={profileInterval === "day" ? "Daily trading volume" : "Weekly trading volume"} detail={`${profileAnalytics.summary.total_traded_quantity} units`} />
                <VolumeChart series={profileAnalytics.volume_series} interval={profileInterval} />
              </section>
              <section className="panel side-activity-panel">
                <PanelHeading eyebrow="YOUR ORDER SIDES" title="Buy and sell activity" detail={profileAnalytics.symbol || "All symbols"} />
                <SideActivityCards activity={profileAnalytics.side_activity} />
              </section>
            </div>
            <section className="panel profile-recent-panel">
              <PanelHeading eyebrow="FILTERED RANGE" title="Recent executions" detail={`${profileAnalytics.summary.trade_count} trades`} />
              <TradeTable trades={profileAnalytics.recent_trades} empty="No customer executions in this symbol and date range." personal />
              <div className="profile-recent-orders"><PanelHeading eyebrow="ORDER HISTORY" title="Recent submitted orders" detail={`${profileAnalytics.summary.order_count} accepted orders in range`} /><OrdersTable orders={profileAnalytics.recent_orders} busy={busy} onCancel={cancelOrder} /></div>
            </section>
          </>}
        </>
      )}

      <footer className="footer"><span><span className="footer-dot" />LOCAL ONLY · EDUCATIONAL SIMULATOR</span><span>RESTING-ORDER PRICE · INTEGER TICKS · NO BROKERAGE CONNECTION</span></footer>
    </main>
  );
}

function MetricCard({ label, value, sub, tone = "" }) {
  return <article className={"metric-card " + tone}><div className="metric-label">{label}</div><div className="metric-value">{value}</div><div className="metric-sub">{sub}</div></article>;
}

function PanelHeading({ eyebrow, title, detail }) {
  return <div className="panel-heading"><div><p className="eyebrow">{eyebrow}</p><h2>{title}</h2></div><span className="panel-detail">{detail}</span></div>;
}

function QuickLink({ href, title, detail }) {
  return <a className="portal-quick-link" href={href}><span>{title}</span><p>{detail}</p><b aria-hidden="true">→</b></a>;
}

function BookContents({ book, maxDepth }) {
  return <>
    <div className="book-side asks-side">{book.asks.length ? book.asks.slice(0, 8).reverse().map((level) => <BookRow key={level.price_ticks} level={level} maxDepth={maxDepth} side="ask" />) : <div className="empty-book">No resting asks</div>}</div>
    <div className="spread-line"><span>BEST ASK</span><b>{book.asks.length ? book.asks[0].price_ticks : "—"}</b><span>ticks</span></div>
    <div className="book-side bids-side">{book.bids.length ? book.bids.slice(0, 8).map((level) => <BookRow key={level.price_ticks} level={level} maxDepth={maxDepth} side="bid" />) : <div className="empty-book">No resting bids</div>}</div>
  </>;
}

function BookRow({ level, maxDepth, side }) {
  const width = Math.max(4, (level.total_quantity / maxDepth) * 100) + "%";
  return <div className={"book-row " + side}><i style={{ width }} /><strong className="mono">{level.price_ticks}</strong><span className="mono">{level.total_quantity}</span><span className="mono">{level.order_ids.length}</span></div>;
}

function TradeTable({ trades, empty, personal = false }) {
  return <div className="table-wrap"><table><thead><tr><th>TIME</th><th>SYMBOL</th><th>PRICE</th><th>SIZE</th><th>TAKER</th>{personal && <th>YOUR ORDER</th>}</tr></thead><tbody>
    {trades.length ? trades.map((trade) => <tr key={trade.trade_id}><td className="mono muted-cell">{formatTime(trade.timestamp)}</td><td>{trade.symbol}</td><td className="mono">{trade.price_ticks}</td><td className="mono">{trade.quantity}</td><td><span className={"side-tag " + trade.taker_side}>{trade.taker_side}</span></td>{personal && <td className="mono order-id">{trade.maker_order_id} / {trade.taker_order_id}</td>}</tr>) : <tr><td className="empty-cell" colSpan={personal ? 6 : 5}>{empty}</td></tr>}
  </tbody></table></div>;
}

function OrdersTable({ orders, busy, onCancel }) {
  return <div className="table-wrap"><table><thead><tr><th>ORDER</th><th>SYMBOL</th><th>SIDE</th><th>LIMIT</th><th>ORIGINAL</th><th>FILLED</th><th>REMAINING</th><th>STATUS</th><th>SUBMITTED</th><th /></tr></thead><tbody>
    {orders.length ? orders.map((order) => {
      const cancelable = order.status === "open" || order.status === "partially_filled";
      return <tr key={order.order_id}><td className="mono order-id" title={order.order_id}>{order.order_id}</td><td>{order.symbol}</td><td><span className={"side-tag " + order.side}>{order.side}</span></td><td className="mono">{order.order_type === "market" ? "MKT" : order.price_ticks}</td><td className="mono">{order.original_quantity}</td><td className="mono">{order.filled_quantity}</td><td className="mono">{order.remaining_quantity}</td><td><span className={"status-pill status-" + order.status}>{statusText(order.status)}</span></td><td className="mono muted-cell">{formatTime(order.created_at)}</td><td>{cancelable ? <button className="text-button" onClick={() => onCancel(order.order_id)} disabled={busy}>Cancel</button> : "—"}</td></tr>;
    }) : <tr><td className="empty-cell" colSpan="10">No orders match this symbol and status filter.</td></tr>}
  </tbody></table></div>;
}

function StatusCount({ label, value }) {
  return <div className="status-count"><span>{label}</span><b>{value}</b></div>;
}

function StatusDistribution({ summary }) {
  const values = [
    ["Open", summary?.open_orders || 0, "open"],
    ["Partially filled", summary?.partially_filled_orders || 0, "partial"],
    ["Filled", summary?.filled_orders || 0, "filled"],
    ["Canceled", summary?.canceled_orders || 0, "canceled"],
  ];
  const total = values.reduce((sum, [, value]) => sum + value, 0);
  if (!total) return <p className="analytics-empty">No submitted orders are recorded yet.</p>;
  return <div className="status-distribution">
    <div className="status-distribution-bar" role="img" aria-label={values.map(([label, value]) => `${label}: ${value}`).join(", ")}>
      {values.filter(([, value]) => value > 0).map(([label, value, key]) => <span key={key} className={`status-segment ${key}`} style={{ width: `${(value / total) * 100}%` }} title={`${label}: ${value}`} />)}
    </div>
    <div className="status-distribution-legend">{values.map(([label, value, key]) => <span key={key}><i className={key} />{label}<b>{value}</b></span>)}</div>
  </div>;
}

function VolumeChart({ series, interval }) {
  const values = series || [];
  const maximum = Math.max(0, ...values.map((item) => item.traded_quantity));
  if (!maximum) return <p className="analytics-empty">No executions occurred during this range. The chart will use real order fills when available.</p>;
  const plot = { left: 30, top: 12, width: 720, height: 144, bottom: 172 };
  const slot = plot.width / values.length;
  const barWidth = Math.max(1, Math.min(22, slot * 0.62));
  const labelEvery = Math.max(1, Math.ceil(values.length / 7));
  const label = interval === "week" ? "week starting" : "UTC day";
  return <figure className="volume-chart-figure">
    <svg className="volume-chart" viewBox="0 0 780 210" role="img" aria-label={`${interval === "week" ? "Weekly" : "Daily"} executed quantity chart. Maximum bucket ${maximum} units.`}>
      <title>Executed quantity by {interval === "week" ? "week" : "UTC day"}</title>
      <line x1={plot.left} y1={plot.bottom} x2={plot.left + plot.width} y2={plot.bottom} className="chart-axis" />
      {values.map((item, index) => {
        const height = (item.traded_quantity / maximum) * plot.height;
        const x = plot.left + index * slot + (slot - barWidth) / 2;
        const dateLabel = String(item.bucket_start).slice(5);
        return <g key={item.bucket_start}>
          <rect x={x} y={plot.bottom - height} width={barWidth} height={height} rx="2" className="volume-bar">
            <title>{`${label} ${item.bucket_start}: ${item.traded_quantity} units across ${item.trade_count} trades`}</title>
          </rect>
          {(index % labelEvery === 0 || index === values.length - 1) && <text x={x + barWidth / 2} y="194" textAnchor="middle" className="chart-label">{dateLabel}</text>}
        </g>;
      })}
      <text x={plot.left} y="10" className="chart-unit">UNITS</text>
    </svg>
    <figcaption>Executed quantity per {interval === "week" ? "Monday-to-Sunday UTC week" : "UTC calendar day"}. Bars represent fills in the selected range.</figcaption>
  </figure>;
}

function SideActivityCards({ activity }) {
  return <div className="side-activity-cards">
    {["buy", "sell"].map((side) => {
      const values = activity?.[side] || { orders: 0, executions: 0, executed_quantity: 0 };
      return <article key={side} className={`side-activity-card ${side}`}>
        <h3>{side === "buy" ? "Buy-side" : "Sell-side"}</h3>
        <dl><div><dt>Orders submitted</dt><dd>{values.orders}</dd></div><div><dt>Executions</dt><dd>{values.executions}</dd></div><div><dt>Executed quantity</dt><dd>{values.executed_quantity} units</dd></div></dl>
      </article>;
    })}
  </div>;
}

function BenchmarkPanel({ benchmark, busy, connected, onRun }) {
  return <details className="advanced-tools">
    <summary>Advanced: local engine and parser benchmark</summary>
    <section className="panel performance-panel">
      <div className="performance-copy"><div className="performance-icon"><Icon name="pulse" /></div><div><p className="eyebrow">MEASURED ON THIS MACHINE</p><h2>Engine &amp; parser benchmark</h2><p>Optional local measurement for the Python matching engine and JSON versus binary message parsing.</p></div></div>
      <div className="benchmark-results">
        {benchmark && benchmark.results ? <>
          <BenchmarkValue label="ORDERS / SEC" value={Number(benchmark.results.matching_engine && benchmark.results.matching_engine.throughput_orders_per_second || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })} />
          <BenchmarkValue label="JSON MESSAGES / SEC" value={Number(benchmark.results.parser_comparison && benchmark.results.parser_comparison.json && benchmark.results.parser_comparison.json.operations_per_second || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })} />
          <BenchmarkValue label="BINARY MESSAGES / SEC" value={Number(benchmark.results.parser_comparison && benchmark.results.parser_comparison.binary_memoryview_struct && benchmark.results.parser_comparison.binary_memoryview_struct.operations_per_second || 0).toLocaleString(undefined, { maximumFractionDigits: 0 })} />
        </> : <span className="benchmark-empty">No benchmark has been recorded.</span>}
      </div>
      <button className="button button-outline benchmark-button" onClick={onRun} disabled={busy || !connected}><Icon name="pulse" />Run benchmark</button>
    </section>
  </details>;
}

function BenchmarkValue({ label, value }) {
  return <div className="benchmark-value"><span>{label}</span><b>{value}</b></div>;
}
