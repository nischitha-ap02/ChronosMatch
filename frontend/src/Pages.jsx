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
          <div className="hero-visual" aria-label="Illustration of buy and sell orders in a book">
            <div className="visual-window-bar"><i /><i /><i /><span>DEMO · ORDER BOOK</span></div>
            <div className="visual-title"><div><span>DEMO</span><b>Practice market</b></div><span className="visual-live"><i /> LIVE</span></div>
            <div className="visual-labels"><span>PRICE</span><span>BUY SIZE</span><span>SELL SIZE</span></div>
            <div className="visual-row sell"><i style={{ width: "39%" }} /><span>10,120</span><span>—</span><b>4</b></div>
            <div className="visual-row sell"><i style={{ width: "57%" }} /><span>10,110</span><span>—</span><b>7</b></div>
            <div className="visual-mid"><span>SPREAD</span><b>10 ticks</b></div>
            <div className="visual-row buy"><i style={{ width: "61%" }} /><span>10,100</span><b>9</b><span>—</span></div>
            <div className="visual-row buy"><i style={{ width: "33%" }} /><span>10,090</span><b>3</b><span>—</span></div>
            <div className="visual-foot"><span className="mini-dot" /> FIFO queues at each price level</div>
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
      window.location.assign(requestedDestination === "/app" ? requestedDestination : "/app");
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

export function HelpPage() {
  return (
    <div className="site-shell">
      <PublicHeader active="help" />
      <main className="help-main">
        <div className="help-intro"><span className="hero-kicker"><i /> QUICK START</span><h1>Help &amp; guide</h1><p>A short guide to starting ChronosMatch and making your first practice order.</p></div>
        <section className="help-card"><span className="help-step">01 · START THE APP</span><h2>Run three local services</h2><p>Open three terminals in the project folder. Keep each one open while you use the app.</p>
          <div className="help-commands">
            <div><b>MongoDB</b><code>mongod --dbpath .\data\mongodb --bind_ip 127.0.0.1 --port 27017</code></div>
            <div><b>FastAPI</b><code>python -m uvicorn app.web:app --host 127.0.0.1 --port 8000</code></div>
            <div><b>React / Vite</b><code>cd frontend<br />npm install<br />npm run dev</code></div>
          </div>
          <p className="help-tip">Open <a href="http://127.0.0.1:5173">http://127.0.0.1:5173</a>. If Node or npm is not recognized, install Node.js LTS and reopen your terminal.</p>
        </section>
        <section className="help-card"><span className="help-step">02 · PLACE AN ORDER</span><h2>Try a small limit order</h2><ol className="guide-list"><li>Sign in or create a local account.</li><li>Choose a symbol such as <b>DEMO</b>, then select Buy or Sell.</li><li>Enter an integer price tick and a positive whole-number quantity.</li><li>Submit the order. If it crosses the opposite side, it trades; any remainder stays open.</li><li>Cancel an order while it is still active.</li></ol></section>
        <section className="help-card rule-card"><span className="help-step">MATCHING RULES</span><h2>What the simulator does</h2><div className="rule-grid"><p><b>Best price first</b><br />Highest buy and lowest sell have priority.</p><p><b>First in, first out</b><br />At the same price, earlier orders match first.</p><p><b>Resting-order price</b><br />Trades use the price of the order already in the book.</p><p><b>Partial fills</b><br />Matched quantity decreases; the remainder stays open.</p></div></section>
        <section className="help-note"><b>Local learning app</b><p>This is a dummy-order simulator, not a brokerage or exchange. Registered users on this local installation share the same practice order book. Use synthetic data only.</p></section>
        <div className="help-actions"><a className="site-button" href="/app">Open simulator <span aria-hidden="true">→</span></a><a className="site-button site-button-secondary" href="/">Back home</a></div>
      </main>
      <SiteFooter />
    </div>
  );
}
