import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
  createChart,
} from "lightweight-charts";
import { apiRequest } from "./api.js";
import Navbar from "./Navbar.jsx";
import "./terminal.css";

const TIMEFRAMES = [
  ["1m", "1min"], ["5m", "5min"], ["15m", "15min"], ["30m", "30min"],
  ["1h", "1h"], ["4h", "4h"], ["1D", "1day"], ["1W", "1week"], ["1M", "1month"],
];
const DEFAULT_SYMBOL = "RELIANCE";
const REFRESH_MS = 30_000;

function parseCandleTime(value) {
  if (typeof value !== "string") return null;
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return value;
  const normalized = value.includes("T") ? value : value.replace(" ", "T");
  const date = new Date(/(?:Z|[+-]\d{2}:?\d{2})$/.test(normalized) ? normalized : `${normalized}Z`);
  return Number.isNaN(date.getTime()) ? null : Math.floor(date.getTime() / 1000);
}

function normalizeCandles(items) {
  const byTime = new Map();
  for (const item of items || []) {
    const time = parseCandleTime(item.time);
    if (time == null) continue;
    const candle = {
      time,
      open: Number(item.open),
      high: Number(item.high),
      low: Number(item.low),
      close: Number(item.close),
      volume: Number(item.volume || 0),
    };
    if (![candle.open, candle.high, candle.low, candle.close, candle.volume].every(Number.isFinite)) continue;
    if (Math.min(candle.open, candle.high, candle.low, candle.close) <= 0) continue;
    if (candle.high < Math.max(candle.open, candle.close, candle.low)) continue;
    if (candle.low > Math.min(candle.open, candle.close, candle.high)) continue;
    byTime.set(String(time), candle);
  }
  return [...byTime.values()].sort((a, b) => (typeof a.time === "number" ? a.time - b.time : a.time.localeCompare(b.time)));
}

function movingAverage(values, period) {
  const result = Array(values.length).fill(null);
  if (values.length < period) return result;
  let sum = 0;
  for (let i = 0; i < values.length; i += 1) {
    sum += values[i];
    if (i >= period) sum -= values[i - period];
    if (i >= period - 1) result[i] = sum / period;
  }
  return result;
}

function exponentialAverage(values, period) {
  const result = Array(values.length).fill(null);
  if (values.length < period) return result;
  const seed = values.slice(0, period).reduce((sum, value) => sum + value, 0) / period;
  result[period - 1] = seed;
  const multiplier = 2 / (period + 1);
  for (let i = period; i < values.length; i += 1) {
    result[i] = (values[i] - result[i - 1]) * multiplier + result[i - 1];
  }
  return result;
}

function relativeStrength(values, period = 14) {
  const result = Array(values.length).fill(null);
  if (values.length <= period) return result;
  let gains = 0;
  let losses = 0;
  for (let i = 1; i <= period; i += 1) {
    const change = values[i] - values[i - 1];
    gains += Math.max(change, 0);
    losses += Math.max(-change, 0);
  }
  let averageGain = gains / period;
  let averageLoss = losses / period;
  const calc = () => averageLoss === 0 ? (averageGain === 0 ? 50 : 100) : 100 - 100 / (1 + averageGain / averageLoss);
  result[period] = calc();
  for (let i = period + 1; i < values.length; i += 1) {
    const change = values[i] - values[i - 1];
    averageGain = (averageGain * (period - 1) + Math.max(change, 0)) / period;
    averageLoss = (averageLoss * (period - 1) + Math.max(-change, 0)) / period;
    result[i] = calc();
  }
  return result;
}

function buildIndicators(candles) {
  const closes = candles.map((item) => item.close);
  const sma20 = movingAverage(closes, 20);
  const ema20 = exponentialAverage(closes, 20);
  const bbUpper = Array(closes.length).fill(null);
  const bbLower = Array(closes.length).fill(null);
  for (let i = 19; i < closes.length; i += 1) {
    const window = closes.slice(i - 19, i + 1);
    const average = sma20[i];
    const variance = window.reduce((sum, value) => sum + ((value - average) ** 2), 0) / 20;
    const deviation = Math.sqrt(variance) * 2;
    bbUpper[i] = average + deviation;
    bbLower[i] = average - deviation;
  }
  const ema12 = exponentialAverage(closes, 12);
  const ema26 = exponentialAverage(closes, 26);
  const macd = closes.map((_, index) => ema12[index] == null || ema26[index] == null ? null : ema12[index] - ema26[index]);
  const macdStart = macd.findIndex((value) => value != null);
  const macdValues = macd.slice(macdStart).filter((value) => value != null);
  const signalPart = exponentialAverage(macdValues, 9);
  const signal = Array(closes.length).fill(null);
  if (macdStart >= 0) signalPart.forEach((value, index) => { signal[macdStart + index] = value; });
  const histogram = macd.map((value, index) => value == null || signal[index] == null ? null : value - signal[index]);
  return { sma20, ema20, bbUpper, bbLower, rsi14: relativeStrength(closes), macd, signal, histogram };
}

function toLineData(candles, values) {
  return candles.flatMap((candle, index) => values[index] == null ? [] : [{ time: candle.time, value: values[index] }]);
}

function formatPrice(value, currency) {
  if (value == null || !Number.isFinite(Number(value))) return "—";
  return new Intl.NumberFormat(undefined, { style: "currency", currency: currency || "USD", maximumFractionDigits: 2 }).format(Number(value));
}

function formatNumber(value, digits = 2) {
  return value == null || !Number.isFinite(Number(value)) ? "—" : Number(value).toLocaleString(undefined, { maximumFractionDigits: digits });
}

function formatTimestamp(value) {
  if (!value) return "Timestamp unavailable";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Timestamp unavailable" : date.toLocaleString();
}

function Sparkline({ values, color = "#48c8a0", fixedRange = null, referenceLines = [] }) {
  const valid = values.filter((value) => value != null && Number.isFinite(value));
  if (valid.length < 2) return <div className="terminal-spark-empty">Insufficient history</div>;
  const min = fixedRange ? fixedRange[0] : Math.min(...valid);
  const max = fixedRange ? fixedRange[1] : Math.max(...valid);
  const range = max - min || 1;
  const yFor = (value) => 76 - ((value - min) / range) * 66;
  const points = values.map((value, index) => value == null ? null : `${(index / Math.max(1, values.length - 1)) * 520},${yFor(value)}`).filter(Boolean);
  return (
    <svg className="terminal-sparkline" viewBox="0 0 520 84" preserveAspectRatio="none" role="img" aria-label="Indicator history chart">
      {referenceLines.length ? referenceLines.map((value) => (
        <line key={value} x1="0" y1={yFor(value)} x2="520" y2={yFor(value)} stroke="#394754" strokeDasharray="4 5" />
      )) : <line x1="0" y1="42" x2="520" y2="42" stroke="#273542" strokeDasharray="4 5" />}
      <polyline points={points.join(" ")} fill="none" stroke={color} strokeWidth="2.2" strokeLinejoin="round" strokeLinecap="round" />
    </svg>
  );
}

export default function TradingTerminal({ user, onNavigate }) {
  const chartContainer = useRef(null);
  const chartInstance = useRef(null);
  const latestRequest = useRef(0);
  const lastCandleKey = useRef("");
  const lastQuoteSymbol = useRef("");

  const [catalog, setCatalog] = useState([]);
  const [quotes, setQuotes] = useState({});
  const [search, setSearch] = useState("");
  const [stockTab, setStockTab] = useState("ALL");
  const [symbol, setSymbol] = useState(() => {
    const requested = new URLSearchParams(window.location.search).get("symbol")?.toUpperCase();
    return requested && /^[A-Z0-9.]{1,12}$/.test(requested) ? requested : DEFAULT_SYMBOL;
  });
  const [timeframe, setTimeframe] = useState("1day");
  const [quote, setQuote] = useState(null);
  const [marketState, setMarketState] = useState(null);
  const [candles, setCandles] = useState([]);
  const [quoteError, setQuoteError] = useState("");
  const [candleError, setCandleError] = useState("");
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [updatedAt, setUpdatedAt] = useState(null);

  // Indicators
  const [showSma, setShowSma] = useState(true);
  const [showEma, setShowEma] = useState(true);
  const [showBands, setShowBands] = useState(false);

  // Order Ticket
  const [direction, setDirection] = useState("LONG");
  const [quantity, setQuantity] = useState("10");
  const [orderKind, setOrderKind] = useState("MARKET");
  const [limitPrice, setLimitPrice] = useState("");
  const [paperBusy, setPaperBusy] = useState(false);
  const [paperMessage, setPaperMessage] = useState("");
  const [paperError, setPaperError] = useState("");

  // Bottom Panel Docking
  const [bottomTab, setBottomTab] = useState("positions"); // positions, orders, trades, history, account
  const [paperAccount, setPaperAccount] = useState(null);
  const [paperOrders, setPaperOrders] = useState([]);
  const [paperTransactions, setPaperTransactions] = useState([]);
  const [watchlistSymbols, setWatchlistSymbols] = useState([]);
  const [watchlistBusy, setWatchlistBusy] = useState(false);

  const selectedInstrument = catalog.find((item) => item.symbol === symbol);
  const selectedCurrency = quote?.currency || selectedInstrument?.currency || "INR";

  // Load Catalog & Quotes
  useEffect(() => {
    let active = true;
    Promise.allSettled([
      apiRequest("/api/market/symbols"),
      apiRequest("/api/market/quotes"),
      apiRequest("/api/watchlist"),
    ]).then(([syms, qts, wl]) => {
      if (!active) return;
      if (syms.status === "fulfilled") setCatalog(syms.value || []);
      if (qts.status === "fulfilled") setQuotes(qts.value || {});
      if (wl.status === "fulfilled") setWatchlistSymbols((wl.value.items || []).map((item) => item.symbol));
    });
    return () => { active = false; };
  }, []);

  const toggleWatchlist = async (sym = symbol) => {
    setWatchlistBusy(true);
    try {
      const saved = watchlistSymbols.includes(sym)
        ? await apiRequest(`/api/watchlist/items/${encodeURIComponent(sym)}`, { method: "DELETE" })
        : await apiRequest("/api/watchlist/items", { method: "POST", body: JSON.stringify({ symbol: sym }) });
      setWatchlistSymbols((saved.items || []).map((item) => item.symbol));
    } catch {
      // ignore
    } finally {
      setWatchlistBusy(false);
    }
  };

  // Load Market Data for selected symbol
  const loadMarketData = useCallback(async (quiet = false) => {
    if (!quiet) setRefreshing(true);
    const requestId = ++latestRequest.current;
    const candleKey = `${symbol}:${timeframe}`;
    if (lastCandleKey.current !== candleKey) {
      setLoading(true);
      setCandles([]);
      lastCandleKey.current = candleKey;
    }
    if (lastQuoteSymbol.current !== symbol) {
      setQuote(null);
      lastQuoteSymbol.current = symbol;
    }
    setQuoteError("");
    setCandleError("");
    const encoded = encodeURIComponent(symbol);
    const tasks = await Promise.allSettled([
      apiRequest(`/api/market/quote/${encoded}`),
      apiRequest(`/api/market/candles/${encoded}?interval=${encodeURIComponent(timeframe)}&outputsize=500`),
    ]);
    if (requestId !== latestRequest.current) return;
    if (tasks[0].status === "fulfilled") {
      setQuote(tasks[0].value);
      if (tasks[0].value?.price && !limitPrice) {
        setLimitPrice(String(tasks[0].value.price));
      }
    } else {
      setQuote(null);
      setQuoteError(tasks[0].reason.message || "Quote unavailable from provider.");
    }
    if (tasks[1].status === "fulfilled") {
      const normalized = normalizeCandles(tasks[1].value.candles);
      setCandles(normalized);
      if (!normalized.length) setCandleError("No valid candles returned for this timeframe.");
    } else {
      setCandles([]);
      setCandleError(tasks[1].reason.message || "Historical candles are unavailable.");
    }
    setUpdatedAt(new Date());
    setLoading(false);
    setRefreshing(false);
  }, [symbol, timeframe, limitPrice]);

  useEffect(() => { void loadMarketData(); }, [loadMarketData]);

  // Periodic Quote Refresh
  useEffect(() => {
    let active = true;
    const timer = setInterval(() => {
      if (document.visibilityState === "visible") {
        apiRequest(`/api/market/quote/${encodeURIComponent(symbol)}`)
          .then((value) => {
            if (active) {
              setQuote(value);
              setQuoteError("");
              setUpdatedAt(new Date());
            }
          })
          .catch(() => {});
      }
    }, REFRESH_MS);
    return () => { active = false; clearInterval(timer); };
  }, [symbol]);

  // Exchange Market State
  useEffect(() => {
    const exchange = selectedInstrument?.exchange;
    if (!exchange) return undefined;
    let active = true;
    apiRequest(`/api/market/state/${encodeURIComponent(exchange)}`)
      .then((val) => { if (active) setMarketState(val); })
      .catch(() => { if (active) setMarketState(null); });
    return () => { active = false; };
  }, [selectedInstrument?.exchange]);

  // Paper Trading Data
  const loadPaperData = useCallback(async (curr = selectedCurrency) => {
    const [acc, ords, txs] = await Promise.allSettled([
      apiRequest(`/api/paper/account?currency=${encodeURIComponent(curr)}`),
      apiRequest("/api/paper/orders?limit=100"),
      apiRequest("/api/paper/transactions?limit=100"),
    ]);
    if (acc.status === "fulfilled") setPaperAccount(acc.value);
    if (ords.status === "fulfilled") setPaperOrders(ords.value || []);
    if (txs.status === "fulfilled") setPaperTransactions(txs.value || []);
  }, [selectedCurrency]);

  useEffect(() => { void loadPaperData(selectedCurrency); }, [loadPaperData, selectedCurrency]);

  // Technical Indicators
  const indicators = useMemo(() => buildIndicators(candles), [candles]);

  // Lightweight Charts Render
  useEffect(() => {
    const element = chartContainer.current;
    if (!element || !candles.length) return undefined;

    // cleanup previous chart if any
    if (chartInstance.current) {
      chartInstance.current.remove();
      chartInstance.current = null;
    }

    const chart = createChart(element, {
      width: Math.max(element.clientWidth, 320),
      height: 460,
      layout: {
        background: { type: "solid", color: "#0c121d" },
        textColor: "#879cb5",
        fontFamily: "Inter, Consolas, sans-serif",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: "rgba(30, 41, 59, 0.65)" },
        horzLines: { color: "rgba(30, 41, 59, 0.65)" },
      },
      crosshair: {
        mode: 0,
        vertLine: { color: "#38bdf8", labelBackgroundColor: "#1e293b" },
        horzLine: { color: "#38bdf8", labelBackgroundColor: "#1e293b" },
      },
      rightPriceScale: {
        borderColor: "#1e293b",
        scaleMargins: { top: 0.08, bottom: 0.22 },
      },
      timeScale: {
        borderColor: "#1e293b",
        timeVisible: timeframe !== "1day" && timeframe !== "1week" && timeframe !== "1month",
        secondsVisible: false,
        rightOffset: 6,
      },
      handleScroll: { mouseWheel: true, pressedMouseMove: true, horzTouchDrag: true, vertTouchDrag: true },
      handleScale: { axisPressedMouseMove: true, mouseWheel: true, pinch: true },
    });
    chartInstance.current = chart;

    // Candlesticks
    const candleSeries = chart.addSeries(CandlestickSeries, {
      upColor: "#10b981",
      downColor: "#f43f5e",
      borderUpColor: "#10b981",
      borderDownColor: "#f43f5e",
      wickUpColor: "#10b981",
      wickDownColor: "#f43f5e",
      priceLineVisible: true,
    });
    candleSeries.setData(candles.map(({ time, open, high, low, close }) => ({ time, open, high, low, close })));

    // Volume histogram
    const volumeSeries = chart.addSeries(HistogramSeries, {
      priceFormat: { type: "volume" },
      priceScaleId: "volume",
    });
    volumeSeries.setData(candles.map((item) => ({
      time: item.time,
      value: item.volume,
      color: item.close >= item.open ? "rgba(16, 185, 129, 0.35)" : "rgba(244, 63, 94, 0.35)",
    })));
    chart.priceScale("volume").applyOptions({
      scaleMargins: { top: 0.82, bottom: 0 },
      borderVisible: false,
    });

    // Overlays
    if (showSma) {
      chart.addSeries(LineSeries, { color: "#facc15", lineWidth: 2, priceLineVisible: false, lastValueVisible: false })
        .setData(toLineData(candles, indicators.sma20));
    }
    if (showEma) {
      chart.addSeries(LineSeries, { color: "#38bdf8", lineWidth: 2, priceLineVisible: false, lastValueVisible: false })
        .setData(toLineData(candles, indicators.ema20));
    }
    if (showBands) {
      chart.addSeries(LineSeries, { color: "#c084fc", lineWidth: 1, lineStyle: 2, priceLineVisible: false, lastValueVisible: false })
        .setData(toLineData(candles, indicators.bbUpper));
      chart.addSeries(LineSeries, { color: "#c084fc", lineWidth: 1, lineStyle: 2, priceLineVisible: false, lastValueVisible: false })
        .setData(toLineData(candles, indicators.bbLower));
    }

    chart.timeScale().fitContent();

    const resizeObserver = new ResizeObserver((entries) => {
      const width = Math.floor(entries[0]?.contentRect.width || element.clientWidth);
      if (width > 0 && chartInstance.current) {
        chartInstance.current.applyOptions({ width });
      }
    });
    resizeObserver.observe(element);

    return () => {
      resizeObserver.disconnect();
      chart.remove();
      chartInstance.current = null;
    };
  }, [candles, timeframe, indicators, showSma, showEma, showBands]);

  // Order Ticket Submission
  async function submitPaperOrder() {
    const amount = Number(quantity);
    const limit = Number(limitPrice);
    if (!Number.isSafeInteger(amount) || amount <= 0) {
      setPaperError("Enter a valid whole-number quantity.");
      return;
    }
    if (orderKind === "LIMIT" && (!Number.isFinite(limit) || limit <= 0)) {
      setPaperError("Enter a valid positive limit price.");
      return;
    }
    setPaperBusy(true);
    setPaperError("");
    setPaperMessage("");
    try {
      const result = await apiRequest("/api/paper/orders", {
        method: "POST",
        body: JSON.stringify({
          symbol,
          action: direction === "LONG" ? "OPEN_LONG" : "OPEN_SHORT",
          order_type: orderKind,
          quantity: amount,
          ...(orderKind === "LIMIT" ? { limit_price: limit } : {}),
          idempotency_key: window.crypto.randomUUID(),
        }),
      });
      if (result.status === "REJECTED") {
        setPaperError(`Order Rejected: ${result.rejection_reason || "Risk or collateral check failed."}`);
      } else {
        setPaperMessage(
          result.status === "FILLED"
            ? `Filled ${result.quantity} ${result.symbol} at ${formatPrice(result.fill_price, selectedCurrency)} (Virtual Execution).`
            : `Limit order placed (${result.order_id.slice(0, 8)}). Waiting for eligible price cross.`
        );
      }
      await loadPaperData(selectedCurrency);
    } catch (err) {
      setPaperError(err.message || "Failed to submit paper trade.");
    } finally {
      setPaperBusy(false);
    }
  }

  async function cancelPaperOrder(orderId) {
    setPaperBusy(true);
    try {
      await apiRequest(`/api/paper/orders/${encodeURIComponent(orderId)}/cancel`, { method: "POST", body: "{}" });
      setPaperMessage("Pending limit order cancelled. Reserved funds released.");
      await loadPaperData(selectedCurrency);
    } catch (err) {
      setPaperError(err.message || "Could not cancel order.");
    } finally {
      setPaperBusy(false);
    }
  }

  async function closePaperPosition(position) {
    const raw = window.prompt(`Enter quantity to close (1 to ${position.quantity}):`, String(position.quantity));
    if (raw == null) return;
    const qty = Number(raw);
    if (!Number.isSafeInteger(qty) || qty < 1 || qty > position.quantity) {
      setPaperError("Enter a valid close quantity.");
      return;
    }
    setPaperBusy(true);
    setPaperError("");
    setPaperMessage("");
    try {
      const result = await apiRequest(`/api/paper/positions/${encodeURIComponent(position.position_id)}/close`, {
        method: "POST",
        body: JSON.stringify({ quantity: qty, idempotency_key: window.crypto.randomUUID() }),
      });
      setPaperMessage(`Position closed at ${formatPrice(result.fill_price, selectedCurrency)}. Realized P&L: ${formatPrice(result.realized_pnl, selectedCurrency)}.`);
      await loadPaperData(selectedCurrency);
    } catch (err) {
      setPaperError(err.message || "Position close failed.");
    } finally {
      setPaperBusy(false);
    }
  }

  // Quick Sizing Buttons
  const handleQuickSize = (percentage) => {
    if (!quote?.price || quote.price <= 0) return;
    const available = paperAccount?.available_cash || 0;
    const maxQty = Math.floor((available * (percentage / 100)) / (direction === "SHORT" ? quote.price * 1.5 : quote.price));
    setQuantity(String(Math.max(1, maxQty)));
  };

  // Stock Filtering in Left Sidebar
  const filteredCatalog = useMemo(() => {
    return catalog.filter((item) => {
      if (stockTab === "NSE" && item.exchange !== "NSE") return false;
      if (stockTab === "NASDAQ" && item.exchange !== "NASDAQ") return false;
      if (stockTab === "WATCHLIST" && !watchlistSymbols.includes(item.symbol)) return false;
      if (search.trim()) {
        const q = search.trim().toLowerCase();
        return item.symbol.toLowerCase().includes(q) || item.name.toLowerCase().includes(q);
      }
      return true;
    });
  }, [catalog, stockTab, search, watchlistSymbols]);

  const latestCandle = candles[candles.length - 1];
  const changeTone = quote?.change > 0 ? "positive" : quote?.change < 0 ? "negative" : "neutral";
  const parsedQty = Number(quantity);
  const notionalEstimate = quote && Number.isFinite(parsedQty) && parsedQty > 0
    ? (orderKind === "LIMIT" && Number(limitPrice) > 0 ? Number(limitPrice) * parsedQty : quote.price * parsedQty)
    : 0;
  const requiredCollateral = direction === "SHORT" ? notionalEstimate * 1.5 : notionalEstimate;

  return (
    <div className="cm-page-shell">
      <Navbar user={user} active="terminal" currency={selectedCurrency} onNavigate={onNavigate} />

      <main className="cm-terminal-layout">
        {/* LEFT PANEL: Stock Screener / Watchlist */}
        <aside className="cm-term-left-panel">
          <div className="cm-term-tabs">
            <button
              type="button"
              className={stockTab === "ALL" ? "active" : ""}
              onClick={() => setStockTab("ALL")}
            >
              All ({catalog.length})
            </button>
            <button
              type="button"
              className={stockTab === "NSE" ? "active" : ""}
              onClick={() => setStockTab("NSE")}
            >
              NSE (8)
            </button>
            <button
              type="button"
              className={stockTab === "NASDAQ" ? "active" : ""}
              onClick={() => setStockTab("NASDAQ")}
            >
              US (7)
            </button>
            <button
              type="button"
              className={stockTab === "WATCHLIST" ? "active" : ""}
              onClick={() => setStockTab("WATCHLIST")}
            >
              ⭐ ({watchlistSymbols.length})
            </button>
          </div>

          <div className="cm-term-search-box">
            <span>🔍</span>
            <input
              type="text"
              placeholder="Search ticker, company..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>

          <div className="cm-term-stock-list">
            {filteredCatalog.map((item) => {
              const q = quotes[item.symbol];
              const isSelected = symbol === item.symbol;
              const isUp = (q?.change_percent || 0) >= 0;
              const isWatched = watchlistSymbols.includes(item.symbol);

              return (
                <div
                  key={item.symbol}
                  className={`cm-term-stock-row ${isSelected ? "selected" : ""}`}
                  onClick={() => {
                    setSymbol(item.symbol);
                    if (q?.price) setLimitPrice(String(q.price));
                  }}
                >
                  <button
                    type="button"
                    className={`cm-row-star ${isWatched ? "active" : ""}`}
                    onClick={(e) => {
                      e.stopPropagation();
                      toggleWatchlist(item.symbol);
                    }}
                  >
                    {isWatched ? "★" : "☆"}
                  </button>

                  <div className="cm-stock-sym-col">
                    <strong className="cm-stock-ticker">{item.symbol}</strong>
                    <small className="cm-stock-name">{item.name}</small>
                  </div>

                  <div className="cm-stock-price-col">
                    <span className="cm-stock-price">{q ? formatPrice(q.price, item.currency) : "—"}</span>
                    <span className={`cm-stock-chg-pill ${isUp ? "positive" : "negative"}`}>
                      {q ? `${isUp ? "+" : ""}${Number(q.change_percent || 0).toFixed(2)}%` : "0.00%"}
                    </span>
                  </div>
                </div>
              );
            })}
            {!filteredCatalog.length && (
              <div className="cm-term-empty">No stocks match your query.</div>
            )}
          </div>
        </aside>

        {/* CENTER PANEL: Chart & Indicators */}
        <section className="cm-term-center-panel">
          {/* Ticker Header Bar */}
          <div className="cm-ticker-bar">
            <div className="cm-ticker-identity">
              <div className="cm-ticker-flag">{selectedInstrument?.exchange === "NSE" ? "🇮🇳" : "🇺🇸"}</div>
              <div>
                <div className="cm-ticker-title">
                  <h1>{symbol}</h1>
                  <span className="cm-tag exchange">{selectedInstrument?.exchange || "—"}</span>
                  <span className="cm-tag currency">{selectedCurrency}</span>
                  <button
                    type="button"
                    className={`cm-watch-btn ${watchlistSymbols.includes(symbol) ? "saved" : ""}`}
                    onClick={() => toggleWatchlist(symbol)}
                    disabled={watchlistBusy}
                  >
                    {watchlistSymbols.includes(symbol) ? "★ In Watchlist" : "☆ + Watchlist"}
                  </button>
                </div>
                <p className="cm-ticker-company">{selectedInstrument?.name || "Company profile"} · Supported Equities</p>
              </div>
            </div>

            <div className="cm-ticker-quote-block">
              <div className="cm-big-price">{formatPrice(quote?.price, selectedCurrency)}</div>
              <div className={`cm-price-delta ${changeTone}`}>
                {quote ? `${quote.change >= 0 ? "+" : ""}${formatPrice(quote.change, selectedCurrency)} (${formatNumber(quote.change_percent)}%)` : "Quote awaiting"}
              </div>
            </div>

            <div className="cm-ticker-meta-block">
              <div className="cm-meta-row">
                <span>Market:</span>
                <strong className={`cm-status-tag-text ${marketState?.is_market_open ? "open" : "closed"}`}>
                  {marketState?.market_status || "CLOSED"}
                </strong>
              </div>
              <div className="cm-meta-row">
                <span>Feed:</span>
                <strong>{quote?.data_mode || "delayed / eod"}</strong>
              </div>
              <div className="cm-meta-row">
                <span>Source:</span>
                <small>{formatTimestamp(quote?.source_timestamp)}</small>
              </div>
            </div>
          </div>

          {/* Chart Controls & Timeframes */}
          <div className="cm-chart-controls-bar">
            <div className="cm-tf-btn-group">
              {TIMEFRAMES.map(([label, val]) => (
                <button
                  key={val}
                  type="button"
                  className={timeframe === val ? "active" : ""}
                  onClick={() => setTimeframe(val)}
                >
                  {label}
                </button>
              ))}
            </div>

            <div className="cm-ind-toggles">
              <label>
                <input type="checkbox" checked={showSma} onChange={(e) => setShowSma(e.target.checked)} />
                <span className="color-dot sma" /> SMA (20)
              </label>
              <label>
                <input type="checkbox" checked={showEma} onChange={(e) => setShowEma(e.target.checked)} />
                <span className="color-dot ema" /> EMA (20)
              </label>
              <label>
                <input type="checkbox" checked={showBands} onChange={(e) => setShowBands(e.target.checked)} />
                <span className="color-dot bb" /> Bollinger Bands
              </label>
            </div>

            <button
              type="button"
              className="cm-refresh-btn"
              onClick={() => void loadMarketData()}
              disabled={refreshing}
            >
              {refreshing ? "Refreshing…" : "↻ Refresh"}
            </button>
          </div>

          {/* Lightweight Candlestick Canvas */}
          <div className="cm-chart-canvas-wrap">
            {loading && <div className="cm-chart-loading">Rendering financial candlestick chart...</div>}
            {!loading && !candles.length && (
              <div className="cm-chart-empty">
                <strong>Chart data unavailable</strong>
                <p>{candleError || "No historical OHLCV candles returned by provider."}</p>
              </div>
            )}
            <div className={`cm-chart-element ${candles.length ? "active" : ""}`} ref={chartContainer} />
          </div>

          {/* Candle Hover Bar */}
          {latestCandle && (
            <div className="cm-candle-status-strip">
              <span><b>O</b> {formatNumber(latestCandle.open)}</span>
              <span><b>H</b> {formatNumber(latestCandle.high)}</span>
              <span><b>L</b> {formatNumber(latestCandle.low)}</span>
              <span><b>C</b> {formatNumber(latestCandle.close)}</span>
              <span><b>Vol</b> {formatNumber(latestCandle.volume, 0)}</span>
              <span className="cm-latest-time">Bar: {String(latestCandle.time)}</span>
            </div>
          )}

          {/* Sub-Indicators: RSI & MACD */}
          <div className="cm-sub-indicators-grid">
            <div className="cm-sub-card">
              <div className="cm-sub-header">
                <span>RSI (14) · Relative Strength</span>
                <strong>{formatNumber(indicators.rsi14.at(-1))}</strong>
              </div>
              <Sparkline values={indicators.rsi14} color="#a855f7" fixedRange={[0, 100]} referenceLines={[30, 70]} />
              <div className="cm-sub-meta">Overbought: 70 · Oversold: 30</div>
            </div>

            <div className="cm-sub-card">
              <div className="cm-sub-header">
                <span>MACD (12, 26, 9)</span>
                <strong>{formatNumber(indicators.macd.at(-1))}</strong>
              </div>
              <Sparkline values={indicators.macd} color="#38bdf8" />
              <div className="cm-sub-meta">
                Signal: {formatNumber(indicators.signal.at(-1))} · Hist: {formatNumber(indicators.histogram.at(-1))}
              </div>
            </div>
          </div>
        </section>

        {/* RIGHT PANEL: Paper Order Ticket */}
        <aside className="cm-term-order-panel">
          <div className="cm-order-panel-header">
            <span className="cm-panel-title">ORDER TICKET</span>
            <span className="cm-sim-pill">PAPER TRADING ONLY</span>
          </div>

          {/* Account Snapshot */}
          <div className="cm-account-strip">
            <div className="cm-acc-metric">
              <span>Available Cash</span>
              <strong>{formatPrice(paperAccount?.available_cash, selectedCurrency)}</strong>
            </div>
            <div className="cm-acc-metric">
              <span>Total Equity</span>
              <strong>{formatPrice(paperAccount?.total_equity, selectedCurrency)}</strong>
            </div>
          </div>

          {/* Long / Short Selector */}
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

          {/* Order Type */}
          <div className="cm-form-group">
            <label>Order Type</label>
            <div className="cm-order-type-tabs">
              <button
                type="button"
                className={orderKind === "MARKET" ? "active" : ""}
                onClick={() => setOrderKind("MARKET")}
              >
                Market Order
              </button>
              <button
                type="button"
                className={orderKind === "LIMIT" ? "active" : ""}
                onClick={() => setOrderKind("LIMIT")}
              >
                Limit Order
              </button>
            </div>
          </div>

          {/* Limit Price Input */}
          {orderKind === "LIMIT" && (
            <div className="cm-form-group">
              <div className="cm-label-row">
                <label>Limit Price ({selectedCurrency})</label>
                {quote?.price && (
                  <button
                    type="button"
                    className="cm-fill-price-btn"
                    onClick={() => setLimitPrice(String(quote.price))}
                  >
                    Use Market ({quote.price})
                  </button>
                )}
              </div>
              <input
                type="number"
                step="0.05"
                min="0.01"
                placeholder="Enter limit price"
                value={limitPrice}
                onChange={(e) => setLimitPrice(e.target.value)}
              />
            </div>
          )}

          {/* Quantity Input */}
          <div className="cm-form-group">
            <label>Quantity (Shares / Units)</label>
            <input
              type="number"
              step="1"
              min="1"
              max="1000000"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
            />
            {/* Quick Sizing Chips */}
            <div className="cm-quick-size-row">
              <button type="button" onClick={() => handleQuickSize(25)}>25%</button>
              <button type="button" onClick={() => handleQuickSize(50)}>50%</button>
              <button type="button" onClick={() => handleQuickSize(75)}>75%</button>
              <button type="button" onClick={() => handleQuickSize(100)}>MAX</button>
            </div>
          </div>

          {/* Notional & Margin Calculation */}
          <div className="cm-calc-summary">
            <div className="cm-calc-row">
              <span>Estimated Notional:</span>
              <strong>{formatPrice(notionalEstimate, selectedCurrency)}</strong>
            </div>
            {direction === "SHORT" && (
              <div className="cm-calc-row highlight">
                <span>Short Margin (150%):</span>
                <strong>{formatPrice(requiredCollateral, selectedCurrency)}</strong>
              </div>
            )}
            <div className="cm-calc-row">
              <span>Cash Remaining:</span>
              <span>{formatPrice((paperAccount?.available_cash || 0) - requiredCollateral, selectedCurrency)}</span>
            </div>
          </div>

          {/* Banners */}
          {paperError && <div className="cm-alert error">{paperError}</div>}
          {paperMessage && <div className="cm-alert success">{paperMessage}</div>}

          {/* Submit Button */}
          <button
            type="button"
            className={`cm-order-submit-btn ${direction.toLowerCase()}`}
            onClick={submitPaperOrder}
            disabled={
              paperBusy ||
              !Number.isSafeInteger(parsedQty) ||
              parsedQty <= 0 ||
              (orderKind === "LIMIT" && (!Number.isFinite(Number(limitPrice)) || Number(limitPrice) <= 0))
            }
          >
            {paperBusy
              ? "Executing..."
              : `${direction === "LONG" ? "BUY" : "SHORT"} ${parsedQty} ${symbol} (PAPER)`}
          </button>

          <div className="cm-order-disclaimer">
            <span>🛡️ Simulated Trading Environment</span>
            <p>
              Executions occur instantly against server market reference prices. Shorts reserve 150% collateral. No real broker orders or cash transactions are executed.
            </p>
          </div>
        </aside>
      </main>

      {/* BOTTOM PANEL: Docked Trading Desk */}
      <section className="cm-bottom-dock">
        <div className="cm-dock-tabs">
          <button
            type="button"
            className={bottomTab === "positions" ? "active" : ""}
            onClick={() => setBottomTab("positions")}
          >
            Open Positions ({paperAccount?.positions?.length || 0})
          </button>
          <button
            type="button"
            className={bottomTab === "orders" ? "active" : ""}
            onClick={() => setBottomTab("orders")}
          >
            Working Orders ({paperOrders.filter((o) => o.status === "OPEN").length})
          </button>
          <button
            type="button"
            className={bottomTab === "trades" ? "active" : ""}
            onClick={() => setBottomTab("trades")}
          >
            Executions ({paperTransactions.length})
          </button>
          <button
            type="button"
            className={bottomTab === "history" ? "active" : ""}
            onClick={() => setBottomTab("history")}
          >
            Order History ({paperOrders.length})
          </button>
          <button
            type="button"
            className={bottomTab === "account" ? "active" : ""}
            onClick={() => setBottomTab("account")}
          >
            Account &amp; Collateral
          </button>
        </div>

        <div className="cm-dock-content">
          {/* TAB 1: Open Positions */}
          {bottomTab === "positions" && (
            <div className="cm-table-scroll">
              <table className="cm-dock-table">
                <thead>
                  <tr>
                    <th>Symbol</th>
                    <th>Direction</th>
                    <th>Quantity</th>
                    <th>Entry Price</th>
                    <th>Current Mark</th>
                    <th>Market Value</th>
                    <th>Unrealized P&amp;L</th>
                    <th>Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {(paperAccount?.positions || []).map((pos) => {
                    const isUp = (pos.unrealized_pnl || 0) >= 0;
                    return (
                      <tr key={pos.position_id}>
                        <td>
                          <strong>{pos.symbol}</strong>
                        </td>
                        <td>
                          <span className={`cm-dir-badge ${pos.direction.toLowerCase()}`}>
                            {pos.direction}
                          </span>
                        </td>
                        <td>{formatNumber(pos.quantity, 0)}</td>
                        <td>{formatPrice(pos.average_entry_price, selectedCurrency)}</td>
                        <td>{formatPrice(pos.mark_price, selectedCurrency)}</td>
                        <td>{formatPrice(pos.market_value, selectedCurrency)}</td>
                        <td className={isUp ? "positive" : "negative"}>
                          <strong>
                            {isUp ? "+" : ""}{formatPrice(pos.unrealized_pnl, selectedCurrency)}
                          </strong>
                        </td>
                        <td>
                          <button
                            type="button"
                            className="cm-close-pos-btn"
                            disabled={paperBusy}
                            onClick={() => closePaperPosition(pos)}
                          >
                            Close Position
                          </button>
                        </td>
                      </tr>
                    );
                  })}
                  {!paperAccount?.positions?.length && (
                    <tr>
                      <td colSpan="8" className="cm-dock-empty">
                        No active open positions in your {selectedCurrency} paper trading account.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}

          {/* TAB 2: Working Orders */}
          {bottomTab === "orders" && (
            <div className="cm-table-scroll">
              <table className="cm-dock-table">
                <thead>
                  <tr>
                    <th>Order ID</th>
                    <th>Created</th>
                    <th>Symbol</th>
                    <th>Action</th>
                    <th>Type</th>
                    <th>Quantity</th>
                    <th>Limit Price</th>
                    <th>Status</th>
                    <th>Action</th>
                  </tr>
                </thead>
                <tbody>
                  {paperOrders.filter((o) => o.status === "OPEN").map((ord) => (
                    <tr key={ord.order_id}>
                      <td><span className="cm-id-mono">{ord.order_id.slice(0, 8)}...</span></td>
                      <td>{formatTimestamp(ord.created_at)}</td>
                      <td><strong>{ord.symbol}</strong></td>
                      <td><span className="cm-action-tag">{ord.action.replaceAll("_", " ")}</span></td>
                      <td>{ord.order_type}</td>
                      <td>{formatNumber(ord.quantity, 0)}</td>
                      <td>{formatPrice(ord.limit_price, ord.currency)}</td>
                      <td><span className="cm-status-pill open">{ord.status}</span></td>
                      <td>
                        <button
                          type="button"
                          className="cm-cancel-ord-btn"
                          disabled={paperBusy}
                          onClick={() => cancelPaperOrder(ord.order_id)}
                        >
                          Cancel
                        </button>
                      </td>
                    </tr>
                  ))}
                  {!paperOrders.some((o) => o.status === "OPEN") && (
                    <tr>
                      <td colSpan="9" className="cm-dock-empty">No pending limit orders resting in book.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}

          {/* TAB 3: Executions */}
          {bottomTab === "trades" && (
            <div className="cm-table-scroll">
              <table className="cm-dock-table">
                <thead>
                  <tr>
                    <th>Execution Time</th>
                    <th>Symbol</th>
                    <th>Action</th>
                    <th>Quantity</th>
                    <th>Fill Price</th>
                    <th>Total Notional</th>
                    <th>Realized P&amp;L</th>
                  </tr>
                </thead>
                <tbody>
                  {paperTransactions.map((tx) => {
                    const isProfit = (tx.realized_pnl || 0) >= 0;
                    return (
                      <tr key={tx.transaction_id}>
                        <td>{formatTimestamp(tx.created_at)}</td>
                        <td><strong>{tx.symbol}</strong></td>
                        <td><span className="cm-action-tag">{tx.action.replaceAll("_", " ")}</span></td>
                        <td>{formatNumber(tx.quantity, 0)}</td>
                        <td>{formatPrice(tx.price, tx.currency)}</td>
                        <td>{formatPrice(tx.notional, tx.currency)}</td>
                        <td className={tx.realized_pnl !== 0 ? (isProfit ? "positive" : "negative") : ""}>
                          {tx.realized_pnl !== 0 ? `${isProfit ? "+" : ""}${formatPrice(tx.realized_pnl, tx.currency)}` : "—"}
                        </td>
                      </tr>
                    );
                  })}
                  {!paperTransactions.length && (
                    <tr>
                      <td colSpan="7" className="cm-dock-empty">No executions recorded in this account yet.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}

          {/* TAB 4: Order History */}
          {bottomTab === "history" && (
            <div className="cm-table-scroll">
              <table className="cm-dock-table">
                <thead>
                  <tr>
                    <th>Order ID</th>
                    <th>Time</th>
                    <th>Symbol</th>
                    <th>Action</th>
                    <th>Type</th>
                    <th>Quantity</th>
                    <th>Price</th>
                    <th>Status</th>
                    <th>Rejection Reason</th>
                  </tr>
                </thead>
                <tbody>
                  {paperOrders.map((ord) => (
                    <tr key={ord.order_id}>
                      <td><span className="cm-id-mono">{ord.order_id.slice(0, 8)}...</span></td>
                      <td>{formatTimestamp(ord.created_at)}</td>
                      <td><strong>{ord.symbol}</strong></td>
                      <td>{ord.action.replaceAll("_", " ")}</td>
                      <td>{ord.order_type}</td>
                      <td>{formatNumber(ord.quantity, 0)}</td>
                      <td>{formatPrice(ord.fill_price ?? ord.limit_price, ord.currency)}</td>
                      <td>
                        <span className={`cm-status-pill ${ord.status.toLowerCase()}`}>
                          {ord.status}
                        </span>
                      </td>
                      <td><small className="cm-reject-text">{ord.rejection_reason || "—"}</small></td>
                    </tr>
                  ))}
                  {!paperOrders.length && (
                    <tr>
                      <td colSpan="9" className="cm-dock-empty">No order history available.</td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          )}

          {/* TAB 5: Account & Collateral */}
          {bottomTab === "account" && (
            <div className="cm-dock-account-grid">
              <div className="cm-dock-acc-card">
                <span>Initial Balance</span>
                <strong>{formatPrice(paperAccount?.initial_balance, selectedCurrency)}</strong>
              </div>
              <div className="cm-dock-acc-card">
                <span>Available Cash</span>
                <strong>{formatPrice(paperAccount?.available_cash, selectedCurrency)}</strong>
              </div>
              <div className="cm-dock-acc-card">
                <span>Reserved Funds</span>
                <strong>{formatPrice(paperAccount?.reserved_cash, selectedCurrency)}</strong>
              </div>
              <div className="cm-dock-acc-card">
                <span>Short Collateral (150%)</span>
                <strong>{formatPrice(paperAccount?.collateral, selectedCurrency)}</strong>
              </div>
              <div className="cm-dock-acc-card">
                <span>Realized P&amp;L</span>
                <strong className={(paperAccount?.realized_pnl || 0) >= 0 ? "positive" : "negative"}>
                  {formatPrice(paperAccount?.realized_pnl, selectedCurrency)}
                </strong>
              </div>
              <div className="cm-dock-acc-card highlight">
                <span>Total Net Equity</span>
                <strong>{formatPrice(paperAccount?.total_equity, selectedCurrency)}</strong>
              </div>
            </div>
          )}
        </div>
      </section>
    </div>
  );
}
