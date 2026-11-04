import { useEffect, useMemo, useState } from "react";
import { apiRequest } from "./api.js";
import Navbar from "./Navbar.jsx";

export default function MarketOverviewPage({ user, onNavigate }) {
  const [catalog, setCatalog] = useState([]);
  const [quotes, setQuotes] = useState({});
  const [watchlist, setWatchlist] = useState([]);
  const [search, setSearch] = useState("");
  const [exchangeFilter, setExchangeFilter] = useState("ALL");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [currency, setCurrency] = useState("INR");

  const loadData = async () => {
    try {
      setLoading(true);
      const [symbols, wl, allQuotes] = await Promise.all([
        apiRequest("/api/market/symbols"),
        apiRequest("/api/watchlist").catch(() => ({ items: [] })),
        apiRequest("/api/market/quotes").catch(() => ({})),
      ]);
      setCatalog(symbols || []);
      setWatchlist((wl.items || []).map((item) => item.symbol));
      setQuotes(allQuotes || {});
      setError("");
    } catch (err) {
      setError(err.message || "Failed to load market overview data.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void loadData();
    const interval = setInterval(loadData, 30_000);
    return () => clearInterval(interval);
  }, []);

  const toggleWatchlist = async (sym) => {
    try {
      if (watchlist.includes(sym)) {
        await apiRequest(`/api/watchlist/items/${encodeURIComponent(sym)}`, { method: "DELETE" });
        setWatchlist((prev) => prev.filter((s) => s !== sym));
      } else {
        await apiRequest("/api/watchlist/items", { method: "POST", body: JSON.stringify({ symbol: sym }) });
        setWatchlist((prev) => [...prev, sym]);
      }
    } catch {
      // ignore
    }
  };

  const enrichedStocks = useMemo(() => {
    return catalog.map((item) => {
      const q = quotes[item.symbol] || {};
      const price = q.price != null ? Number(q.price) : null;
      const change = q.change != null ? Number(q.change) : 0;
      const changePct = q.change_percent != null ? Number(q.change_percent) : 0;
      const volume = q.volume != null ? Number(q.volume) : 0;
      return {
        ...item,
        price,
        change,
        changePct,
        volume,
        sourceTimestamp: q.source_timestamp,
        dataMode: q.data_mode || "unknown",
        provider: q.provider || "Twelve Data",
        isWatched: watchlist.includes(item.symbol),
      };
    });
  }, [catalog, quotes, watchlist]);

  const filteredStocks = useMemo(() => {
    return enrichedStocks.filter((s) => {
      if (exchangeFilter === "NSE" && s.exchange !== "NSE") return false;
      if (exchangeFilter === "NASDAQ" && s.exchange !== "NASDAQ") return false;
      if (exchangeFilter === "WATCHLIST" && !s.isWatched) return false;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        return s.symbol.toLowerCase().includes(q) || s.name.toLowerCase().includes(q);
      }
      return true;
    });
  }, [enrichedStocks, exchangeFilter, search]);

  const gainers = useMemo(() => {
    return [...enrichedStocks].filter((s) => s.changePct > 0).sort((a, b) => b.changePct - a.changePct).slice(0, 4);
  }, [enrichedStocks]);

  const losers = useMemo(() => {
    return [...enrichedStocks].filter((s) => s.changePct < 0).sort((a, b) => a.changePct - b.changePct).slice(0, 4);
  }, [enrichedStocks]);

  const mostActive = useMemo(() => {
    return [...enrichedStocks].sort((a, b) => (b.volume || 0) - (a.volume || 0)).slice(0, 4);
  }, [enrichedStocks]);

  const formatPrice = (val, curr) => {
    if (val == null || !Number.isFinite(val)) return "—";
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: curr || "USD",
      maximumFractionDigits: 2,
    }).format(val);
  };

  const formatVol = (val) => {
    if (!val) return "—";
    if (val >= 1_000_000) return `${(val / 1_000_000).toFixed(2)}M`;
    if (val >= 1_000) return `${(val / 1_000).toFixed(1)}K`;
    return String(val);
  };

  return (
    <div className="cm-page-shell">
      <Navbar user={user} active="market" currency={currency} onCurrencyChange={setCurrency} onNavigate={onNavigate} />

      <main className="cm-overview-content">
        {/* Market Banner Header */}
        <section className="cm-overview-hero">
          <div className="cm-hero-text">
            <div className="cm-badge-row">
              <span className="cm-section-pill">LIVE MARKET PULSE</span>
              <span className="cm-provider-pill">DATA POWERED BY TWELVE DATA &amp; CHRONOSMATCH</span>
            </div>
            <h1>Global Equities &amp; Stock Screener</h1>
            <p>
              Monitor real-world Indian (NSE) and US (NASDAQ) equities in real-time. Analyze performance, discover trends, and execute simulated paper trades with institutional precision.
            </p>
          </div>

          <div className="cm-market-indices-grid">
            <div className="cm-index-card">
              <div className="cm-index-top">
                <span className="cm-index-flag">🇮🇳</span>
                <div>
                  <strong>NSE / NIFTY EQUITIES</strong>
                  <small>National Stock Exchange of India</small>
                </div>
                <span className="cm-market-badge open">MONITORED</span>
              </div>
              <div className="cm-index-body">
                <div className="cm-index-stat">
                  <span>Tracked Stocks</span>
                  <strong>8 Bluechips</strong>
                </div>
                <div className="cm-index-stat">
                  <span>Base Currency</span>
                  <strong>INR (₹)</strong>
                </div>
              </div>
            </div>

            <div className="cm-index-card">
              <div className="cm-index-top">
                <span className="cm-index-flag">🇺🇸</span>
                <div>
                  <strong>NASDAQ / US EQUITIES</strong>
                  <small>US Equities &amp; Mega-Cap Tech</small>
                </div>
                <span className="cm-market-badge open">MONITORED</span>
              </div>
              <div className="cm-index-body">
                <div className="cm-index-stat">
                  <span>Tracked Stocks</span>
                  <strong>7 Titans</strong>
                </div>
                <div className="cm-index-stat">
                  <span>Base Currency</span>
                  <strong>USD ($)</strong>
                </div>
              </div>
            </div>
          </div>
        </section>

        {error && <div className="cm-alert error">{error}</div>}

        {/* Market Movers Cards */}
        <section className="cm-movers-section">
          {/* Top Gainers */}
          <div className="cm-mover-card">
            <div className="cm-mover-header">
              <span className="cm-mover-icon positive">▲</span>
              <h3>Top Gainers</h3>
              <span className="cm-mover-tag">24H PERFORMANCE</span>
            </div>
            <div className="cm-mover-list">
              {gainers.map((s) => (
                <div
                  key={s.symbol}
                  className="cm-mover-row"
                  onClick={() => onNavigate ? onNavigate(`/terminal?symbol=${s.symbol}`) : window.location.assign(`/terminal?symbol=${s.symbol}`)}
                >
                  <div className="cm-mover-sym">
                    <strong>{s.symbol}</strong>
                    <small>{s.exchange}</small>
                  </div>
                  <div className="cm-mover-price">
                    <span>{formatPrice(s.price, s.currency)}</span>
                    <strong className="positive">+{s.changePct.toFixed(2)}%</strong>
                  </div>
                </div>
              ))}
              {!gainers.length && <div className="cm-empty-mini">No gainers in latest snapshot</div>}
            </div>
          </div>

          {/* Top Losers */}
          <div className="cm-mover-card">
            <div className="cm-mover-header">
              <span className="cm-mover-icon negative">▼</span>
              <h3>Top Decliners</h3>
              <span className="cm-mover-tag">24H PERFORMANCE</span>
            </div>
            <div className="cm-mover-list">
              {losers.map((s) => (
                <div
                  key={s.symbol}
                  className="cm-mover-row"
                  onClick={() => onNavigate ? onNavigate(`/terminal?symbol=${s.symbol}`) : window.location.assign(`/terminal?symbol=${s.symbol}`)}
                >
                  <div className="cm-mover-sym">
                    <strong>{s.symbol}</strong>
                    <small>{s.exchange}</small>
                  </div>
                  <div className="cm-mover-price">
                    <span>{formatPrice(s.price, s.currency)}</span>
                    <strong className="negative">{s.changePct.toFixed(2)}%</strong>
                  </div>
                </div>
              ))}
              {!losers.length && <div className="cm-empty-mini">No decliners in latest snapshot</div>}
            </div>
          </div>

          {/* Most Active */}
          <div className="cm-mover-card">
            <div className="cm-mover-header">
              <span className="cm-mover-icon volume">⚡</span>
              <h3>Most Active</h3>
              <span className="cm-mover-tag">VOLUME LEADERS</span>
            </div>
            <div className="cm-mover-list">
              {mostActive.map((s) => (
                <div
                  key={s.symbol}
                  className="cm-mover-row"
                  onClick={() => onNavigate ? onNavigate(`/terminal?symbol=${s.symbol}`) : window.location.assign(`/terminal?symbol=${s.symbol}`)}
                >
                  <div className="cm-mover-sym">
                    <strong>{s.symbol}</strong>
                    <small>{s.exchange}</small>
                  </div>
                  <div className="cm-mover-price">
                    <span>{formatPrice(s.price, s.currency)}</span>
                    <small>Vol {formatVol(s.volume)}</small>
                  </div>
                </div>
              ))}
              {!mostActive.length && <div className="cm-empty-mini">No volume data available</div>}
            </div>
          </div>
        </section>

        {/* Master Stock Screener Table */}
        <section className="cm-screener-panel">
          <div className="cm-screener-toolbar">
            <div className="cm-filter-tabs">
              <button
                type="button"
                className={exchangeFilter === "ALL" ? "active" : ""}
                onClick={() => setExchangeFilter("ALL")}
              >
                All Instruments ({catalog.length})
              </button>
              <button
                type="button"
                className={exchangeFilter === "NSE" ? "active" : ""}
                onClick={() => setExchangeFilter("NSE")}
              >
                🇮🇳 NSE India (8)
              </button>
              <button
                type="button"
                className={exchangeFilter === "NASDAQ" ? "active" : ""}
                onClick={() => setExchangeFilter("NASDAQ")}
              >
                🇺🇸 US Tech &amp; Mega-Caps (7)
              </button>
              <button
                type="button"
                className={exchangeFilter === "WATCHLIST" ? "active" : ""}
                onClick={() => setExchangeFilter("WATCHLIST")}
              >
                ⭐ Watchlist ({watchlist.length})
              </button>
            </div>

            <div className="cm-screener-search">
              <span className="cm-search-icon">🔍</span>
              <input
                type="text"
                placeholder="Search stock symbol, company name..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
              />
              {search && (
                <button type="button" className="cm-clear-btn" onClick={() => setSearch("")}>
                  ×
                </button>
              )}
            </div>
          </div>

          <div className="cm-table-container">
            <table className="cm-screener-table">
              <thead>
                <tr>
                  <th style={{ width: 44 }}>★</th>
                  <th>Symbol</th>
                  <th>Company Name</th>
                  <th>Exchange</th>
                  <th>Currency</th>
                  <th style={{ textAlign: "right" }}>Last Price</th>
                  <th style={{ textAlign: "right" }}>24h Change</th>
                  <th style={{ textAlign: "right" }}>24h %</th>
                  <th style={{ textAlign: "right" }}>Volume</th>
                  <th style={{ textAlign: "center" }}>Data Mode</th>
                  <th style={{ textAlign: "center" }}>Actions</th>
                </tr>
              </thead>
              <tbody>
                {filteredStocks.map((s) => {
                  const isUp = s.changePct > 0;
                  const isDown = s.changePct < 0;
                  const toneClass = isUp ? "positive" : isDown ? "negative" : "neutral";

                  return (
                    <tr key={s.symbol}>
                      <td style={{ textAlign: "center" }}>
                        <button
                          type="button"
                          className={`cm-star-btn ${s.isWatched ? "active" : ""}`}
                          onClick={() => toggleWatchlist(s.symbol)}
                          title={s.isWatched ? "Remove from watchlist" : "Add to watchlist"}
                        >
                          {s.isWatched ? "★" : "☆"}
                        </button>
                      </td>
                      <td>
                        <strong className="cm-sym-tag">{s.symbol}</strong>
                      </td>
                      <td>
                        <span className="cm-name-cell">{s.name}</span>
                      </td>
                      <td>
                        <span className={`cm-exchange-badge ${s.exchange.toLowerCase()}`}>
                          {s.exchange}
                        </span>
                      </td>
                      <td>
                        <span className="cm-currency-tag">{s.currency}</span>
                      </td>
                      <td style={{ textAlign: "right" }}>
                        <strong className="cm-price-cell">{formatPrice(s.price, s.currency)}</strong>
                      </td>
                      <td style={{ textAlign: "right" }} className={toneClass}>
                        {s.change ? `${s.change >= 0 ? "+" : ""}${formatPrice(s.change, s.currency)}` : "—"}
                      </td>
                      <td style={{ textAlign: "right" }}>
                        <span className={`cm-pill-change ${toneClass}`}>
                          {s.changePct ? `${s.changePct >= 0 ? "+" : ""}${s.changePct.toFixed(2)}%` : "0.00%"}
                        </span>
                      </td>
                      <td style={{ textAlign: "right" }}>
                        <span className="cm-vol-cell">{formatVol(s.volume)}</span>
                      </td>
                      <td style={{ textAlign: "center" }}>
                        <span className="cm-mode-pill" title={`Source: ${s.provider}`}>
                          {s.dataMode}
                        </span>
                      </td>
                      <td style={{ textAlign: "center" }}>
                        <div className="cm-row-actions">
                          <button
                            type="button"
                            className="cm-trade-btn"
                            onClick={() => onNavigate ? onNavigate(`/terminal?symbol=${s.symbol}`) : window.location.assign(`/terminal?symbol=${s.symbol}`)}
                          >
                            Trade ↗
                          </button>
                          <button
                            type="button"
                            className="cm-details-btn"
                            onClick={() => onNavigate ? onNavigate(`/stock?symbol=${s.symbol}`) : window.location.assign(`/stock?symbol=${s.symbol}`)}
                          >
                            Details
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}

                {!filteredStocks.length && (
                  <tr>
                    <td colSpan="11" className="cm-table-empty">
                      {loading ? "Refreshing market quotes..." : "No stocks matched your filter or search query."}
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>

          <div className="cm-screener-footer">
            <span>Showing {filteredStocks.length} of {catalog.length} instruments</span>
            <span>External market data subject to provider delay &amp; entitlement status</span>
          </div>
        </section>
      </main>
    </div>
  );
}
