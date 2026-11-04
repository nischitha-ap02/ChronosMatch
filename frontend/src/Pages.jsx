import { useState } from "react";
import { apiRequest } from "./api.js";

function Brand({ light = false }) {
  return (
    <a className={`site-brand ${light ? "site-brand-light" : ""}`} href="/">
      <span className="site-brand-mark">C</span>
      <span>Chronos<span className="brand-accent">Match</span></span>
    </a>
  );
}

function PublicHeader({ active = "" }) {
  return (
    <header className="site-header">
      <Brand />
      <nav className="site-nav" aria-label="Main navigation">
        <a className={active === "home" ? "active" : ""} href="/">Home</a>
        <a className={active === "help" ? "active" : ""} href="/help">Help &amp; guide</a>
      </nav>
      <div className="site-header-actions">
        <a className="site-signin site-help-mobile" href="/help">Help</a>
        <a className="site-signin" href="/login">Sign in</a>
        <a className="site-button site-button-small" href="/signup">Create account</a>
      </div>
    </header>
  );
}

function SiteFooter() {
  return <footer className="site-footer"><span>ChronosMatch</span><span>Local educational simulator · Dummy orders only</span></footer>;
}

export function HomePage() {
  return (
    <div className="site-shell">
      <PublicHeader active="home" />
      <main>
        <section className="home-hero">
          <div className="hero-copy">
            <span className="hero-kicker"><i /> A LOCAL TRADING SIMULATOR</span>
            <h1>Learn how an order book works.</h1>
            <p>Practice with a simple, transparent simulator. Place sample limit orders, watch them match, and explore price-time priority at your own pace.</p>
            <div className="hero-actions">
              <a className="site-button" href="/signup">Get started <span aria-hidden="true">→</span></a>
              <a className="site-button site-button-secondary" href="/help">See how it works</a>
            </div>
            <div className="hero-note"><span>✓</span> Local only <span>·</span> Practice data <span>·</span> No real money</div>
          </div>
          <div className="hero-visual" aria-label="Illustration of the simulator order flow">
            <div className="visual-window-bar"><i /><i /><i /><span>HOW A LIMIT ORDER WORKS</span></div>
            <div className="visual-title"><div><span>LOCAL PRACTICE</span><b>Order flow</b></div><span className="visual-live">EDUCATIONAL</span></div>
            <div className="flow-step"><span>01</span><div><b>Choose a side</b><small>Submit a buy or sell limit</small></div></div>
            <div className="flow-step"><span>02</span><div><b>Check price priority</b><small>Best eligible price is considered first</small></div></div>
            <div className="flow-step"><span>03</span><div><b>Apply FIFO</b><small>Older orders at that price match first</small></div></div>
            <div className="flow-step"><span>04</span><div><b>Record the outcome</b><small>Filled quantity trades; remainder can rest</small></div></div>
            <div className="visual-foot"><span className="mini-dot" /> Live prices appear after you sign in</div>
          </div>
        </section>

        <section className="how-section">
          <div className="section-heading"><span>START SIMPLE</span><h2>Three steps to explore</h2><p>Everything runs on your computer with synthetic orders.</p></div>
          <div className="feature-grid">
            <article className="feature-card"><span className="feature-number">01</span><h3>Create a local account</h3><p>Sign in to your private local app session. Your password is stored as a one-way hash.</p></article>
            <article className="feature-card"><span className="feature-number">02</span><h3>Place a limit order</h3><p>Choose buy or sell, enter a price in integer ticks, and select a whole-number quantity.</p></article>
            <article className="feature-card"><span className="feature-number">03</span><h3>Watch the book update</h3><p>See resting orders, partial fills, cancellations, and completed trades as they happen.</p></article>
          </div>
        </section>
        <section className="home-callout"><div><span>CURIOUS ABOUT THE RULES?</span><h2>Read the quick guide before your first order.</h2></div><a className="site-button site-button-secondary" href="/help">Open the guide <span aria-hidden="true">→</span></a></section>
      </main>
      <SiteFooter />
    </div>
  );
}

function AccountPage({ mode }) {
  const isSignup = mode === "signup";
  const [displayName, setDisplayName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const body = isSignup
        ? { display_name: displayName, email, password }
        : { email, password };
      await apiRequest(`/api/auth/${isSignup ? "signup" : "login"}`, {
        method: "POST",
        body: JSON.stringify(body),
      });
      const requestedDestination = new URLSearchParams(window.location.search).get("next");
      const allowedDestinations = ["/app", "/terminal", "/trade", "/market", "/orders", "/trades", "/profile"];
      window.location.assign(allowedDestinations.includes(requestedDestination) ? requestedDestination : "/app");
    } catch (cause) {
      setError(cause.message || "We couldn’t complete that request.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-shell">
      <PublicHeader />
      <main className="auth-main">
        <a className="back-link" href="/">← Back home</a>
        <section className="auth-card">
          <div className="auth-mark">C</div>
          <span className="auth-kicker">LOCAL PRACTICE ACCOUNT</span>
          <h1>{isSignup ? "Create your account" : "Welcome back"}</h1>
          <p>{isSignup ? "Set up a local account to open your simulator." : "Sign in to continue to your simulator."}</p>
          {error && <div className="form-alert" role="alert">{error}</div>}
          <form className="account-form" onSubmit={submit}>
            {isSignup && <label>Your name<input autoComplete="name" required minLength="2" maxLength="50" value={displayName} onChange={(event) => setDisplayName(event.target.value)} placeholder="e.g. Alex Morgan" /></label>}
            <label>Email address<input type="email" autoComplete="email" required maxLength="254" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="you@example.com" /></label>
            <label>Password<input type="password" autoComplete={isSignup ? "new-password" : "current-password"} required minLength="8" maxLength="128" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="At least 8 characters" /></label>
            <button className="site-button account-submit" type="submit" disabled={busy}>{busy ? "Please wait…" : isSignup ? "Create account" : "Sign in"}<span aria-hidden="true">→</span></button>
          </form>
          <div className="auth-switch">{isSignup ? "Already have an account?" : "New to ChronosMatch?"} <a href={isSignup ? "/login" : "/signup"}>{isSignup ? "Sign in" : "Create an account"}</a></div>
          <p className="auth-local-note">Accounts and simulator data stay in your local MongoDB database.</p>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}

export function LoginPage() {
  return <AccountPage mode="login" />;
}

export function SignupPage() {
  return <AccountPage mode="signup" />;
}

export function AdminLoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const admin = await apiRequest("/api/admin/auth/login", {
        method: "POST",
        body: JSON.stringify({ email, password }),
      });
      if (admin.role !== "ADMIN") {
        throw new Error("This sign-in is for provisioned administrators only.");
      }
      window.location.assign("/admin");
    } catch (cause) {
      setError(cause.message || "Administrator sign-in failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-shell">
      <PublicHeader />
      <main className="auth-main">
        <a className="back-link" href="/">← Back home</a>
        <section className="auth-card">
          <div className="auth-mark">C</div>
          <span className="auth-kicker">PROTECTED ADMINISTRATOR ACCOUNT</span>
          <h1>Administrator sign in</h1>
          <p>Use the account provisioned for this local simulator.</p>
          {error && <div className="form-alert" role="alert">{error}</div>}
          <form className="account-form" onSubmit={submit}>
            <label>Email address<input type="email" autoComplete="username" required maxLength="254" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="Administrator email" /></label>
            <label>Password<input type="password" autoComplete="current-password" required minLength="8" maxLength="128" value={password} onChange={(event) => setPassword(event.target.value)} placeholder="Administrator password" /></label>
            <button className="site-button account-submit" type="submit" disabled={busy}>{busy ? "Please wait…" : "Sign in as administrator"}<span aria-hidden="true">→</span></button>
          </form>
          <div className="auth-switch"><a href="/login">Customer sign in</a> · <a href="/help">Help</a></div>
          <p className="auth-local-note">Customer registration cannot create an administrator account.</p>
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}

export function HelpPage() {
  return (
    <div className="site-shell">
      <a className="help-skip-link" href="#help-content">Skip to help content</a>
      <PublicHeader active="help" />
      <main className="help-main" id="help-content" aria-labelledby="help-title">
        <header className="help-intro" id="help-top">
          <span className="hero-kicker"><i /> PROFESSIONAL PLATFORM GUIDE</span>
          <h1 id="help-title">ChronosMatch Knowledge Base &amp; Guide</h1>
          <p>
            ChronosMatch is an advanced stock market monitoring, technical analysis, and paper trading web terminal. It integrates real-world market data for Indian (NSE) and US (NASDAQ) equities while simulating all orders and positions with virtual capital. No real-money trading or broker connections are used.
          </p>
          <div className="help-actions help-intro-actions">
            <a className="site-button" href="/terminal">Open Trading Terminal</a>
            <a className="site-button site-button-secondary" href="/market">Market Overview</a>
          </div>
        </header>

        <nav className="help-toc" aria-label="Help topics">
          <h2>Topics in this Guide</h2>
          <a href="#overview">1. Platform Purpose &amp; Architecture</a>
          <a href="#real-market-data">2. Real Stock Market Data &amp; Providers</a>
          <a href="#charts-and-indicators">3. Charts &amp; Technical Indicators</a>
          <a href="#paper-trading-engine">4. Paper Trading Engine &amp; Balances</a>
          <a href="#long-and-short">5. Going Long vs. Short Selling</a>
          <a href="#order-types">6. Market vs. Limit Orders</a>
          <a href="#portfolio-analytics">7. Portfolio Analytics &amp; Risk Metrics</a>
          <a href="#admin-console">8. Administrator Console</a>
          <a href="#faq">9. Frequently Asked Questions</a>
        </nav>

        <section className="help-card" id="overview">
          <span className="help-step">01 · ARCHITECTURE &amp; SCOPE</span>
          <h2>Platform Purpose &amp; Simulation Scope</h2>
          <p>
            ChronosMatch bridges the gap between real financial market feeds and simulated order execution. Customers practice market timing, charting strategies, and risk management with virtual currency without risking real funds.
          </p>
          <ul className="help-facts">
            <li><b>Real Stock Prices:</b> Quotations and OHLCV history reflect actual publicly traded companies.</li>
            <li><b>Simulated Funds:</b> New accounts start with configurable virtual funds (₹10,00,000 for INR accounts, $100,000 for USD accounts).</li>
            <li><b>Local &amp; Secure:</b> Runs locally with MongoDB persistence and role-based access control.</li>
          </ul>
        </section>

        <section className="help-card" id="real-market-data">
          <span className="help-step">02 · MARKET FEEDS</span>
          <h2>Real Stock Market Data Integration</h2>
          <p>
            The backend integrates external provider feeds (Twelve Data REST API) and maintains a verified historical snapshot cache for resilient offline and disconnected operation.
          </p>
          <div className="help-table-wrap">
            <table className="help-data-table">
              <thead>
                <tr><th>Exchange</th><th>Region</th><th>Supported Equities</th><th>Base Currency</th></tr>
              </thead>
              <tbody>
                <tr><td>NSE</td><td>India</td><td>RELIANCE, TCS, INFY, HDFCBANK, ICICIBANK, SBIN, WIPRO, ITC</td><td>INR (₹)</td></tr>
                <tr><td>NASDAQ</td><td>United States</td><td>AAPL, MSFT, TSLA, NVDA, AMZN, GOOGL, META</td><td>USD ($)</td></tr>
              </tbody>
            </table>
          </div>
          <p className="help-note-inline">
            Feed statuses (real-time, delayed 15-min, EOD, or offline cache) are honestly displayed in the terminal ticker bar. Random or fabricated market prices are never generated.
          </p>
        </section>

        <section className="help-card" id="charts-and-indicators">
          <span className="help-step">03 · TECHNICAL ANALYSIS</span>
          <h2>Professional Candlestick Charts &amp; Indicators</h2>
          <p>
            The trading terminal is powered by TradingView Lightweight Charts with crosshairs, panning, zooming, and volume histograms.
          </p>
          <ul className="help-facts">
            <li><b>Timeframes:</b> 1m, 5m, 15m, 30m, 1h, 4h, 1D, 1W, 1M.</li>
            <li><b>SMA 20:</b> 20-period Simple Moving Average (Yellow line) to identify baseline price trend.</li>
            <li><b>EMA 20:</b> 20-period Exponential Moving Average (Cyan line) weighting recent price action.</li>
            <li><b>Bollinger Bands:</b> 20-period SMA with ±2 standard deviation bands (Purple) tracking volatility.</li>
            <li><b>RSI 14:</b> Relative Strength Index oscillating between 0–100 with overbought (70) and oversold (30) reference levels.</li>
            <li><b>MACD (12, 26, 9):</b> Moving Average Convergence Divergence with signal line and histogram sparkline.</li>
          </ul>
        </section>

        <section className="help-card" id="paper-trading-engine">
          <span className="help-step">04 · SIMULATOR ENGINE</span>
          <h2>Virtual Balance &amp; Paper Trading Engine</h2>
          <p>
            The paper trading engine simulates order execution with atomic MongoDB balance updates:
          </p>
          <ul className="help-facts">
            <li><b>Starting Balance:</b> Configurable by admin (Default: ₹10,00,000 or $100,000).</li>
            <li><b>Available Cash:</b> Uncommitted virtual currency ready for new positions.</li>
            <li><b>Reserved Cash:</b> Funds held for open limit orders.</li>
            <li><b>Net Equity:</b> Cash + Long Market Value - Short Liability.</li>
          </ul>
        </section>

        <section className="help-card" id="long-and-short">
          <span className="help-step">05 · POSITION DYNAMICS</span>
          <h2>Long vs. Short Selling Mechanics</h2>
          <div className="help-columns">
            <div>
              <h3>Long (Buy) Positions</h3>
              <p>
                Expects the stock price to rise. Capital is deducted from available cash. Unrealized profit increases as the market quote climbs above the entry price.
              </p>
            </div>
            <div>
              <h3>Short (Sell) Positions</h3>
              <p>
                Expects the stock price to decline. ChronosMatch simulates borrowing shares, requiring 150% collateral in virtual cash. If the price falls, covering (closing) the position realizes a profit.
              </p>
            </div>
          </div>
        </section>

        <section className="help-card" id="order-types">
          <span className="help-step">06 · ORDER EXECUTION</span>
          <h2>Market Orders vs. Limit Orders</h2>
          <ul className="help-facts">
            <li><b>Market Order:</b> Fills immediately at the server reference market price.</li>
            <li><b>Limit Order:</b> Specifies a maximum buy price or minimum sell price. The order rests on the backend and triggers a fill when market quotes cross the limit threshold.</li>
          </ul>
        </section>

        <section className="help-card" id="portfolio-analytics">
          <span className="help-step">07 · PORTFOLIO MANAGEMENT</span>
          <h2>Portfolio Analytics &amp; Risk Metrics</h2>
          <p>
            The Portfolio and Positions pages display historical performance calculated strictly from persisted paper trade records:
          </p>
          <ul className="help-facts">
            <li><b>Equity Curve:</b> Continuous record of portfolio net worth across trading sessions.</li>
            <li><b>Realized P&amp;L:</b> Net gain or loss locked in upon closing positions.</li>
            <li><b>Unrealized P&amp;L:</b> Live mark-to-market difference between entry price and current quote.</li>
            <li><b>Long vs. Short Ratio:</b> Visual capital distribution between bullish and bearish exposures.</li>
          </ul>
        </section>

        <section className="help-card" id="admin-console">
          <span className="help-step">08 · ADMINISTRATION</span>
          <h2>Administrator Console</h2>
          <p>
            Authorized operators access <code>/admin</code> to inspect customer accounts, monitor market data provider health, configure new account starting balances, manage symbol universe mappings, and audit administrative events.
          </p>
        </section>

        <section className="help-card" id="faq">
          <span className="help-step">09 · FAQs</span>
          <h2>Frequently Asked Questions</h2>
          <div className="help-faq">
            <details>
              <summary>Is real money required to trade on ChronosMatch?</summary>
              <p>No. ChronosMatch is strictly a paper trading and market analysis simulator. All accounts receive virtual currency upon registration.</p>
            </details>
            <details>
              <summary>Where does the stock market data originate?</summary>
              <p>Market data is provided via external REST APIs (such as Twelve Data) and validated historical caches for 15 major Indian and US companies.</p>
            </details>
            <details>
              <summary>How do I reset my virtual balance?</summary>
              <p>An administrator can reset a paper trading account from the Customer Management tab in the Admin Console.</p>
            </details>
          </div>
        </section>

        <div className="help-actions help-bottom-actions">
          <a className="site-button" href="/terminal">Go to Trading Terminal</a>
          <a className="site-button site-button-secondary" href="/market">Browse Market Overview</a>
          <a className="help-back-top" href="#help-top">Back to top</a>
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}
