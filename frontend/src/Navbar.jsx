import { useEffect, useState } from "react";
import { apiRequest } from "./api.js";

export default function Navbar({ user, active = "terminal", currency = "INR", onCurrencyChange, onNavigate }) {
  const [account, setAccount] = useState(null);
  const [marketStatus, setMarketStatus] = useState({ nse: "CLOSED", nasdaq: "CLOSED" });
  const [profileOpen, setProfileOpen] = useState(false);

  useEffect(() => {
    let activeEffect = true;
    const fetchSummary = async () => {
      try {
        const [acc, nseState, usState] = await Promise.allSettled([
          apiRequest(`/api/paper/account?currency=${currency}`),
          apiRequest("/api/market/state/NSE"),
          apiRequest("/api/market/state/NASDAQ"),
        ]);
        if (!activeEffect) return;
        if (acc.status === "fulfilled") setAccount(acc.value);
        setMarketStatus({
          nse: nseState.status === "fulfilled" ? nseState.value.market_status : "CLOSED",
          nasdaq: usState.status === "fulfilled" ? usState.value.market_status : "CLOSED",
        });
      } catch {
        // silent refresh
      }
    };
    void fetchSummary();
    const interval = setInterval(fetchSummary, 30_000);
    return () => {
      activeEffect = false;
      clearInterval(interval);
    };
  }, [currency]);

  const handleLinkClick = (e, path) => {
    e.preventDefault();
    if (onNavigate) {
      onNavigate(path);
    } else {
      window.location.assign(path);
    }
  };

  const handleLogout = async () => {
    try {
      await apiRequest("/api/auth/logout", { method: "POST" });
    } catch {
      // ignore
    } finally {
      window.location.assign("/login");
    }
  };

  const navItems = [
    { key: "market", label: "Market Overview", path: "/market", icon: "📊" },
    { key: "terminal", label: "Trading Terminal", path: "/terminal", icon: "📈" },
    { key: "watchlist", label: "Watchlist", path: "/watchlist", icon: "⭐" },
    { key: "portfolio", label: "Portfolio", path: "/portfolio", icon: "💼" },
    { key: "positions", label: "Positions", path: "/positions", icon: "🎯" },
    { key: "orders", label: "Orders", path: "/orders", icon: "📋" },
    { key: "history", label: "History", path: "/history", icon: "📜" },
    { key: "analytics", label: "Analytics", path: "/analytics", icon: "📉" },
    { key: "help", label: "Help", path: "/help", icon: "ℹ️" },
  ];

  const formatMoney = (val) => {
    if (val == null || !Number.isFinite(Number(val))) return "—";
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency,
      maximumFractionDigits: 0,
    }).format(Number(val));
  };

  const pnl = account?.unrealized_pnl || 0;
  const pnlTone = pnl > 0 ? "positive" : pnl < 0 ? "negative" : "neutral";

  return (
    <header className="cm-pro-navbar">
      <div className="cm-nav-left">
        <a href="/terminal" onClick={(e) => handleLinkClick(e, "/terminal")} className="cm-nav-brand">
          <div className="cm-brand-icon">C</div>
          <div className="cm-brand-text">
            <span>Chronos<span className="cm-accent">Match</span></span>
            <small>PRO FINANCIAL TERMINAL</small>
          </div>
        </a>

        <nav className="cm-nav-links" aria-label="Primary navigation">
          {navItems.map((item) => (
            <a
              key={item.key}
              href={item.path}
              onClick={(e) => handleLinkClick(e, item.path)}
              className={`cm-nav-link ${active === item.key ? "active" : ""}`}
            >
              <span className="cm-nav-icon">{item.icon}</span>
              <span>{item.label}</span>
            </a>
          ))}
        </nav>
      </div>

      <div className="cm-nav-right">
        {/* Market Status Pills */}
        <div className="cm-market-pill-group">
          <div className={`cm-status-chip ${marketStatus.nse === "OPEN" ? "open" : "closed"}`} title="NSE (India) Market State">
            <span className="cm-status-dot" />
            <span className="cm-status-tag">NSE</span>
            <span className="cm-status-val">{marketStatus.nse}</span>
          </div>
          <div className={`cm-status-chip ${marketStatus.nasdaq === "OPEN" ? "open" : "closed"}`} title="NASDAQ (US) Market State">
            <span className="cm-status-dot" />
            <span className="cm-status-tag">US</span>
            <span className="cm-status-val">{marketStatus.nasdaq}</span>
          </div>
        </div>

        {/* Currency Switcher */}
        <div className="cm-currency-toggle" title="Switch paper trading account currency">
          <button
            type="button"
            className={currency === "INR" ? "active" : ""}
            onClick={() => onCurrencyChange && onCurrencyChange("INR")}
          >
            ₹ INR
          </button>
          <button
            type="button"
            className={currency === "USD" ? "active" : ""}
            onClick={() => onCurrencyChange && onCurrencyChange("USD")}
          >
            $ USD
          </button>
        </div>

        {/* Paper Equity & Funds Quick Chip */}
        <div className="cm-paper-chip">
          <div className="cm-paper-chip-label">
            <span className="cm-virtual-badge">VIRTUAL</span>
            <span>NET EQUITY</span>
          </div>
          <div className="cm-paper-chip-value">
            <strong>{formatMoney(account?.total_equity ?? 1000000)}</strong>
            <small className={`cm-pnl-pill ${pnlTone}`}>
              {pnl >= 0 ? "+" : ""}{formatMoney(pnl)}
            </small>
          </div>
        </div>

        {/* User Profile Menu */}
        <div className="cm-user-menu-container">
          <button
            type="button"
            className="cm-user-avatar-btn"
            onClick={() => setProfileOpen((prev) => !prev)}
            aria-expanded={profileOpen}
          >
            <div className="cm-avatar-initials">
              {(user?.display_name || "T")[0].toUpperCase()}
            </div>
            <span className="cm-username">{user?.display_name || "Trader"}</span>
            <span className="cm-dropdown-arrow">▼</span>
          </button>

          {profileOpen && (
            <div className="cm-profile-dropdown">
              <div className="cm-dropdown-header">
                <strong>{user?.display_name || "Trader"}</strong>
                <small>{user?.email}</small>
                <div className="cm-dropdown-badge">Paper Trading Account</div>
              </div>
              <div className="cm-dropdown-divider" />
              <a
                href="/profile"
                onClick={(e) => {
                  setProfileOpen(false);
                  handleLinkClick(e, "/profile");
                }}
                className="cm-dropdown-item"
              >
                ⚙️ Profile &amp; Settings
              </a>
              <a
                href="/portfolio"
                onClick={(e) => {
                  setProfileOpen(false);
                  handleLinkClick(e, "/portfolio");
                }}
                className="cm-dropdown-item"
              >
                💼 My Portfolio
              </a>
              <a
                href="/help"
                onClick={(e) => {
                  setProfileOpen(false);
                  handleLinkClick(e, "/help");
                }}
                className="cm-dropdown-item"
              >
                ❓ Trading Guide &amp; Docs
              </a>
              <div className="cm-dropdown-divider" />
              <button type="button" onClick={handleLogout} className="cm-dropdown-item cm-logout-item">
                🚪 Sign Out
              </button>
            </div>
          )}
        </div>
      </div>
    </header>
  );
}
