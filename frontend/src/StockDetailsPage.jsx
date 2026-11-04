import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "./api.js";
import Navbar from "./Navbar.jsx";

export default function StockDetailsPage({ user, onNavigate }) {
  const [catalog, setCatalog] = useState([]);
  const [symbol, setSymbol] = useState(() => {
    const requested = new URLSearchParams(window.location.search).get("symbol")?.toUpperCase();
    return requested || "RELIANCE";
  });
  const [quote, setQuote] = useState(null);
  const [candles, setCandles] = useState([]);
  const [paperAccount, setPaperAccount] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [direction, setDirection] = useState("LONG");
  const [quantity, setQuantity] = useState("10");
  const [orderKind, setOrderKind] = useState("MARKET");
  const [limitPrice, setLimitPrice] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState("");

  const selectedInst = catalog.find((c) => c.symbol === symbol);
  const currency = selectedInst?.currency || quote?.currency || "INR";

  useEffect(() => {
    apiRequest("/api/market/symbols").then(setCatalog).catch(() => {});
  }, []);

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      const [q, c, acc] = await Promise.allSettled([
        apiRequest(`/api/market/quote/${encodeURIComponent(symbol)}`),
        apiRequest(`/api/market/candles/${encodeURIComponent(symbol)}?interval=1day&outputsize=60`),
        apiRequest(`/api/paper/account?currency=${currency}`),
      ]);
      if (q.status === "fulfilled") {
        setQuote(q.value);
        if (q.value?.price && !limitPrice) setLimitPrice(String(q.value.price));
      }
      if (c.status === "fulfilled") setCandles(c.value.candles || []);
      if (acc.status === "fulfilled") setPaperAccount(acc.value);
      setError("");
    } catch (err) {
      setError(err.message || "Failed to load stock details.");
    } finally {
      setLoading(false);
    }
  }, [symbol, currency, limitPrice]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const submitTrade = async () => {
    const qty = Number(quantity);
    if (!Number.isSafeInteger(qty) || qty <= 0) {
      setError("Please enter a valid whole-number quantity.");
      return;
    }
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const res = await apiRequest("/api/paper/orders", {
        method: "POST",
        body: JSON.stringify({
          symbol,
          action: direction === "LONG" ? "OPEN_LONG" : "OPEN_SHORT",
          order_type: orderKind,
          quantity: qty,
          ...(orderKind === "LIMIT" ? { limit_price: Number(limitPrice) } : {}),
          idempotency_key: window.crypto.randomUUID(),
        }),
      });
      if (res.status === "REJECTED") {
        setError(`Trade Rejected: ${res.rejection_reason || "Risk limits exceeded."}`);
      } else {
        setNotice(
          res.status === "FILLED"
            ? `Successfully filled ${res.quantity} shares of ${res.symbol} at ${formatPrice(res.fill_price)} (Virtual Execution).`
            : `Limit order placed (${res.order_id.slice(0, 8)}).`
        );
        const updatedAcc = await apiRequest(`/api/paper/account?currency=${currency}`);
        setPaperAccount(updatedAcc);
      }
    } catch (err) {
      setError(err.message || "Trade submission failed.");
    } finally {
      setBusy(false);
    }
  };

  const formatPrice = (val) => {
    if (val == null || !Number.isFinite(Number(val))) return "—";
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      maximumFractionDigits: 2,
    }).format(Number(val));
  };

  const isUp = (quote?.change_percent || 0) >= 0;

  return (
    <div className="cm-page-shell">
      <Navbar user={user} active="market" currency={currency} onNavigate={onNavigate} />

      <main className="cm-overview-content">
        {/* Header Breadcrumb & Selector */}
        <div className="cm-stock-detail-header">
          <div className="cm-stock-nav-wrap">
            <label>Select Instrument:</label>
            <select value={symbol} onChange={(e) => setSymbol(e.target.value)}>
              {catalog.map((c) => (
                <option key={c.symbol} value={c.symbol}>
                  {c.symbol} · {c.name} ({c.exchange})
                </option>
              ))}
            </select>
          </div>

          <button
            type="button"
            className="cm-trade-btn"
            onClick={() => onNavigate ? onNavigate(`/terminal?symbol=${symbol}`) : window.location.assign(`/terminal?symbol=${symbol}`)}
          >
            Open in Full Trading Terminal ↗
          </button>
        </div>

        {error && <div className="cm-alert error">{error}</div>}
        {notice && <div className="cm-alert success">{notice}</div>}

        <div className="cm-stock-detail-grid">
          {/* Left / Center: Details & Stats */}
          <div className="cm-stock-main-column">
            <section className="cm-stock-identity-card">
              <div className="cm-stock-title-row">
                <div>
                  <div className="cm-stock-title-flex">
                    <h1>{selectedInst?.name || symbol}</h1>
                    <span className="cm-sym-tag">{symbol}</span>
                    <span className={`cm-exchange-badge ${selectedInst?.exchange?.toLowerCase() || ""}`}>
                      {selectedInst?.exchange}
                    </span>
                  </div>
                  <p className="cm-text-muted">Equities Market · Denominated in {currency}</p>
                </div>

                <div className="cm-stock-price-block">
                  <div className="cm-big-price">{formatPrice(quote?.price)}</div>
                  <div className={`cm-stock-chg-pill ${isUp ? "positive" : "negative"}`}>
                    {isUp ? "+" : ""}{formatPrice(quote?.change)} ({quote ? Number(quote.change_percent).toFixed(2) : "0.00"}%)
                  </div>
                </div>
              </div>

              {/* Key Statistics Grid */}
              <div className="cm-stats-grid">
                <div className="cm-stat-item">
                  <span>Exchange</span>
                  <strong>{selectedInst?.exchange || "—"}</strong>
                </div>
                <div className="cm-stat-item">
                  <span>Currency</span>
                  <strong>{currency}</strong>
                </div>
                <div className="cm-stat-item">
                  <span>Day High</span>
                  <strong>{candles.length ? formatPrice(Math.max(...candles.map((c) => Number(c.high)))) : "—"}</strong>
                </div>
                <div className="cm-stat-item">
                  <span>Day Low</span>
                  <strong>{candles.length ? formatPrice(Math.min(...candles.map((c) => Number(c.low)))) : "—"}</strong>
                </div>
                <div className="cm-stat-item">
                  <span>Volume</span>
                  <strong>{quote?.volume ? Number(quote.volume).toLocaleString() : "—"}</strong>
                </div>
                <div className="cm-stat-item">
                  <span>Data Source</span>
                  <strong>{quote?.provider || "Twelve Data"}</strong>
                </div>
              </div>
            </section>

            {/* Quick Chart Card */}
            <section className="cm-stock-chart-preview">
              <div className="cm-chart-preview-header">
                <h3>Historical Daily Price Range (60 Sessions)</h3>
                <span className="cm-text-muted">Candles rendered from verified historical records</span>
              </div>
              <div className="cm-candlestick-spark-strip">
                {candles.slice(-30).map((c, i) => {
                  const isGreen = Number(c.close) >= Number(c.open);
                  const range = Number(c.high) - Number(c.low) || 1;
                  const bodyHeight = Math.max(2, (Math.abs(Number(c.close) - Number(c.open)) / range) * 80);
                  return (
                    <div key={i} className="cm-spark-candle" title={`${c.time}: O=${c.open} H=${c.high} L=${c.low} C=${c.close}`}>
                      <div className={`cm-spark-wick ${isGreen ? "up" : "down"}`} />
                      <div
                        className={`cm-spark-body ${isGreen ? "up" : "down"}`}
                        style={{ height: `${bodyHeight}%` }}
                      />
                    </div>
                  );
                })}
              </div>
            </section>
          </div>

          {/* Right: Quick Trade Panel */}
          <aside className="cm-stock-trade-sidebar">
            <div className="cm-order-panel-header">
              <span className="cm-panel-title">QUICK PAPER TRADE</span>
              <span className="cm-sim-pill">VIRTUAL</span>
            </div>

            <div className="cm-account-strip">
              <div className="cm-acc-metric">
                <span>Available Cash</span>
                <strong>{formatPrice(paperAccount?.available_cash)}</strong>
              </div>
              <div className="cm-acc-metric">
                <span>Total Equity</span>
                <strong>{formatPrice(paperAccount?.total_equity)}</strong>
              </div>
            </div>

            <div className="cm-order-dir-tabs">
              <button
                type="button"
                className={`cm-dir-btn long ${direction === "LONG" ? "active" : ""}`}
                onClick={() => setDirection("LONG")}
              >
                BUY / LONG
              </button>
              <button
                type="button"
                className={`cm-dir-btn short ${direction === "SHORT" ? "active" : ""}`}
                onClick={() => setDirection("SHORT")}
              >
                SELL / SHORT
              </button>
            </div>

            <div className="cm-form-group">
              <label>Order Type</label>
              <div className="cm-order-type-tabs">
                <button
                  type="button"
                  className={orderKind === "MARKET" ? "active" : ""}
                  onClick={() => setOrderKind("MARKET")}
                >
                  Market
                </button>
                <button
                  type="button"
                  className={orderKind === "LIMIT" ? "active" : ""}
                  onClick={() => setOrderKind("LIMIT")}
                >
                  Limit
                </button>
              </div>
            </div>

            {orderKind === "LIMIT" && (
              <div className="cm-form-group">
                <label>Limit Price ({currency})</label>
                <input
                  type="number"
                  step="0.05"
                  value={limitPrice}
                  onChange={(e) => setLimitPrice(e.target.value)}
                />
              </div>
            )}

            <div className="cm-form-group">
              <label>Quantity</label>
              <input
                type="number"
                step="1"
                min="1"
                value={quantity}
                onChange={(e) => setQuantity(e.target.value)}
              />
            </div>

            <div className="cm-calc-summary">
              <div className="cm-calc-row">
                <span>Est. Notional:</span>
                <strong>{formatPrice((quote?.price || 0) * Number(quantity))}</strong>
              </div>
            </div>

            <button
              type="button"
              className={`cm-order-submit-btn ${direction.toLowerCase()}`}
              onClick={submitTrade}
              disabled={busy}
            >
              {busy ? "Submitting..." : `Submit Paper ${direction}`}
            </button>
          </aside>
        </div>
      </main>
    </div>
  );
}
