import { useCallback, useEffect, useState } from "react";
import { apiRequest } from "./api.js";
import Navbar from "./Navbar.jsx";

export default function PositionsPage({ user, onNavigate }) {
  const [currency, setCurrency] = useState("INR");
  const [account, setAccount] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busyPos, setBusyPos] = useState("");

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      const acc = await apiRequest(`/api/paper/account?currency=${currency}`);
      setAccount(acc);
      setError("");
    } catch (err) {
      setError(err.message || "Could not load open positions.");
    } finally {
      setLoading(false);
    }
  }, [currency]);

  useEffect(() => {
    void loadData();
    const timer = setInterval(loadData, 20_000);
    return () => clearInterval(timer);
  }, [loadData]);

  const closePosition = async (pos) => {
    const raw = window.prompt(`Enter quantity to close (1 to ${pos.quantity}):`, String(pos.quantity));
    if (raw == null) return;
    const qty = Number(raw);
    if (!Number.isSafeInteger(qty) || qty < 1 || qty > pos.quantity) {
      setError("Please enter a valid whole-number quantity to close.");
      return;
    }
    setBusyPos(pos.position_id);
    setError("");
    setNotice("");
    try {
      const res = await apiRequest(`/api/paper/positions/${encodeURIComponent(pos.position_id)}/close`, {
        method: "POST",
        body: JSON.stringify({ quantity: qty, idempotency_key: window.crypto.randomUUID() }),
      });
      setNotice(`Closed ${qty} units of ${pos.symbol} at ${formatPrice(res.fill_price, currency)}. Realized P&L: ${formatPrice(res.realized_pnl, currency)}.`);
      await loadData();
    } catch (err) {
      setError(err.message || "Failed to close position.");
    } finally {
      setBusyPos("");
    }
  };

  const formatPrice = (val, curr) => {
    if (val == null || !Number.isFinite(Number(val))) return "—";
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: curr || currency,
      maximumFractionDigits: 2,
    }).format(Number(val));
  };

  const positions = account?.positions || [];
  const longValue = positions.filter((p) => p.direction === "LONG").reduce((sum, p) => sum + (p.market_value || 0), 0);
  const shortLiability = positions.filter((p) => p.direction === "SHORT").reduce((sum, p) => sum + (p.market_value || 0), 0);
  const totalUnrealizedPnl = account?.unrealized_pnl || 0;
  const pnlTone = totalUnrealizedPnl > 0 ? "positive" : totalUnrealizedPnl < 0 ? "negative" : "neutral";

  return (
    <div className="cm-page-shell">
      <Navbar user={user} active="positions" currency={currency} onCurrencyChange={setCurrency} onNavigate={onNavigate} />

      <main className="cm-overview-content">
        <section className="cm-overview-hero">
          <div className="cm-hero-text">
            <div className="cm-badge-row">
              <span className="cm-section-pill">EXPOSURE &amp; RISK</span>
              <span className="cm-provider-pill">VIRTUAL MARGIN TRADING</span>
            </div>
            <h1>Active Paper Positions</h1>
            <p>
              Inspect and manage your simulated long and short positions across Indian and US stock markets. Unrealized profit and loss is updated using external provider prices.
            </p>
          </div>

          <div className="cm-positions-summary-cards">
            <div className="cm-metric-card">
              <span>Total Unrealized P&amp;L</span>
              <strong className={pnlTone}>
                {totalUnrealizedPnl >= 0 ? "+" : ""}{formatPrice(totalUnrealizedPnl, currency)}
              </strong>
              <small>Mark-to-market live valuation</small>
            </div>
            <div className="cm-metric-card">
              <span>Long Asset Value</span>
              <strong>{formatPrice(longValue, currency)}</strong>
              <small>{positions.filter((p) => p.direction === "LONG").length} Long Positions</small>
            </div>
            <div className="cm-metric-card">
              <span>Short Liability</span>
              <strong>{formatPrice(shortLiability, currency)}</strong>
              <small>{positions.filter((p) => p.direction === "SHORT").length} Short Positions</small>
            </div>
            <div className="cm-metric-card">
              <span>Short Collateral Held</span>
              <strong>{formatPrice(account?.collateral, currency)}</strong>
              <small>150% Simulated Borrowing Margin</small>
            </div>
          </div>
        </section>

        {error && <div className="cm-alert error">{error}</div>}
        {notice && <div className="cm-alert success">{notice}</div>}

        <section className="cm-screener-panel">
          <div className="cm-screener-toolbar">
            <h2>Open Positions ({positions.length})</h2>
            <div className="cm-toolbar-actions">
              <button
                type="button"
                className="cm-refresh-btn"
                onClick={loadData}
                disabled={loading}
              >
                {loading ? "Refreshing..." : "↻ Refresh Positions"}
              </button>
            </div>
          </div>

          <div className="cm-table-container">
            <table className="cm-screener-table">
              <thead>
                <tr>
                  <th>Symbol</th>
                  <th>Direction</th>
                  <th>Quantity</th>
                  <th>Entry Price</th>
                  <th>Mark Price</th>
                  <th>Market Value</th>
                  <th>Unrealized P&amp;L</th>
                  <th>Trade</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                {positions.map((pos) => {
                  const isProfit = (pos.unrealized_pnl || 0) >= 0;
                  return (
                    <tr key={pos.position_id}>
                      <td>
                        <strong className="cm-sym-tag">{pos.symbol}</strong>
                      </td>
                      <td>
                        <span className={`cm-dir-badge ${pos.direction.toLowerCase()}`}>
                          {pos.direction}
                        </span>
                      </td>
                      <td>{pos.quantity}</td>
                      <td>{formatPrice(pos.average_entry_price, currency)}</td>
                      <td>{formatPrice(pos.mark_price, currency)}</td>
                      <td>{formatPrice(pos.market_value, currency)}</td>
                      <td className={isProfit ? "positive" : "negative"}>
                        <strong>
                          {isProfit ? "+" : ""}{formatPrice(pos.unrealized_pnl, currency)}
                        </strong>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="cm-trade-btn"
                          onClick={() => onNavigate ? onNavigate(`/terminal?symbol=${pos.symbol}`) : window.location.assign(`/terminal?symbol=${pos.symbol}`)}
                        >
                          Chart ↗
                        </button>
                      </td>
                      <td>
                        <button
                          type="button"
                          className="cm-close-pos-btn"
                          disabled={busyPos === pos.position_id}
                          onClick={() => closePosition(pos)}
                        >
                          {busyPos === pos.position_id ? "Closing..." : "Close Position"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
                {!positions.length && (
                  <tr>
                    <td colSpan="9" className="cm-table-empty">
                      You currently have no open positions in your {currency} paper account.
                      <br />
                      <a
                        href="/terminal"
                        onClick={(e) => {
                          e.preventDefault();
                          if (onNavigate) onNavigate("/terminal");
                          else window.location.assign("/terminal");
                        }}
                        style={{ color: "#38bdf8", marginTop: 8, display: "inline-block" }}
                      >
                        Open Trading Terminal to execute a simulated order →
                      </a>
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </section>
      </main>
    </div>
  );
}
