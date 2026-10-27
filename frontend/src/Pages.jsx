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
      const allowedDestinations = ["/app", "/trade", "/market", "/orders", "/trades", "/profile"];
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

export function HelpPage() {
  return (
    <div className="site-shell">
      <a className="help-skip-link" href="#help-content">Skip to help content</a>
      <PublicHeader active="help" />
      <main className="help-main" id="help-content" aria-labelledby="help-title">
        <header className="help-intro" id="help-top">
          <span className="hero-kicker"><i /> CUSTOMER GUIDE</span>
          <h1 id="help-title">ChronosMatch help</h1>
          <p>ChronosMatch is an educational trading simulator. It is not a real stock exchange, brokerage, or financial service. Orders use fictional data, and price ticks are abstract units rather than currency or real market quotes.</p>
          <div className="help-actions help-intro-actions">
            <a className="site-button" href="/login">Sign in</a>
            <a className="site-button site-button-secondary" href="/signup">Create an account</a>
          </div>
        </header>

        <nav className="help-toc" aria-label="Help topics">
          <h2>On this page</h2>
          <a href="#sign-in-navigation">Sign in and navigate</a>
          <a href="#buy-limit-orders">Place a BUY order</a>
          <a href="#sell-limit-orders">Place a SELL order</a>
          <a href="#understand-order-book">Understand the order book</a>
          <a href="#order-statuses">Order statuses</a>
          <a href="#orders-and-trades">Orders and trades</a>
          <a href="#profile-and-analytics">Profile and dashboard metrics</a>
          <a href="#common-questions">FAQs</a>
          <a href="#troubleshooting">Troubleshooting</a>
        </nav>

        <section className="help-card" id="sign-in-navigation" aria-labelledby="sign-in-heading">
          <span className="help-step">01 · GETTING STARTED</span>
          <h2 id="sign-in-heading">Sign in and find your way around</h2>
          <ol className="help-steps">
            <li>From the home page, choose <a href="/login">Sign in</a> if you already have a local account, or <a href="/signup">Create an account</a> to register.</li>
            <li>After sign-in or sign-up succeeds, ChronosMatch opens the simulator dashboard at <code>/app</code>.</li>
            <li>If you open the simulator while signed out, you are sent to the sign-in page first. After signing in, you return to the simulator.</li>
            <li>Use the symbol selector to choose a practice market. The logo returns home; Help opens this guide; Sign out ends your session and returns you home.</li>
          </ol>
          <p className="help-note-inline">Accounts on one local installation share the same practice order book. Submitted orders and personal activity history are associated with the signed-in account that placed them.</p>
        </section>

        <section className="help-card" id="buy-limit-orders" aria-labelledby="buy-heading">
          <span className="help-step">02 · BUY</span>
          <h2 id="buy-heading">Place a BUY limit order</h2>
          <p>A BUY limit order sets the highest price in ticks you are willing to pay. It does not promise that a trade will happen.</p>
          <ol className="help-steps">
            <li>Open the <a href="/app">simulator</a> and choose a symbol from the selector.</li>
            <li>Select <b>Buy</b> in the order form.</li>
            <li>Enter a positive whole-number price in ticks and a positive whole-number quantity.</li>
            <li>Select <b>Submit buy order</b>. If the best ask is at or below your limit, the order can match immediately. Trades execute at the resting sell order's price.</li>
            <li>If no ask is low enough, your order stays active on the buy side of the book. If only part matches, the unfilled remainder stays active.</li>
          </ol>
          <div className="help-example"><b>Fictional example:</b> the best ask is 100 ticks for 4 units. A BUY limit for 2 units at 101 ticks crosses it, so 2 units trade at 100 ticks. The seller has 2 units left.</div>
        </section>

        <section className="help-card" id="sell-limit-orders" aria-labelledby="sell-heading">
          <span className="help-step">03 · SELL</span>
          <h2 id="sell-heading">Place a SELL limit order</h2>
          <p>A SELL limit order sets the lowest price in ticks you are willing to accept. It does not promise that a trade will happen.</p>
          <ol className="help-steps">
            <li>Open the <a href="/app">simulator</a> and choose a symbol from the selector.</li>
            <li>Select <b>Sell</b> in the order form.</li>
            <li>Enter a positive whole-number price in ticks and a positive whole-number quantity.</li>
            <li>Select <b>Submit sell order</b>. If the best bid is at or above your limit, the order can match immediately. Trades execute at the resting buy order's price.</li>
            <li>If no bid is high enough, your order stays active on the sell side of the book. If only part matches, the unfilled remainder stays active.</li>
          </ol>
          <div className="help-example"><b>Fictional example:</b> the best bid is 100 ticks for 3 units. A SELL limit for 2 units at 99 ticks crosses it, so 2 units trade at 100 ticks. The buyer has 1 unit left.</div>
        </section>

        <section className="help-card" id="understand-order-book" aria-labelledby="book-heading">
          <span className="help-step">04 · ORDER BOOK</span>
          <h2 id="book-heading">Understand bids, asks, and matching</h2>
          <ul className="help-facts">
            <li><b>Bid:</b> a buy order. The <b>best bid</b> is the highest active buy price.</li>
            <li><b>Ask:</b> a sell order. The <b>best ask</b> is the lowest active sell price.</li>
            <li><b>Price priority:</b> the best eligible price is considered first: lowest ask for a buyer, highest bid for a seller.</li>
            <li><b>Time priority:</b> at the same price, the order that arrived first is matched first (FIFO).</li>
            <li><b>Trade match:</b> a buy can match when its limit is at least the best ask; a sell can match when its limit is at most the best bid. The simulator records each fill at the resting order's price.</li>
          </ul>
          <div className="help-table-wrap">
            <table className="help-data-table" aria-label="Fictional order book example">
              <caption>Fictional DEMO book before a trade (price ticks)</caption>
              <thead><tr><th scope="col">Side</th><th scope="col">Price</th><th scope="col">Quantity</th><th scope="col">Meaning</th></tr></thead>
              <tbody>
                <tr><th scope="row">Ask</th><td>102</td><td>5</td><td>Lowest sell offer: best ask</td></tr>
                <tr><th scope="row">Bid</th><td>100</td><td>3</td><td>Highest buy offer: best bid</td></tr>
              </tbody>
            </table>
          </div>
          <p className="help-note-inline">A BUY limit at 101 does not match the 102 ask; it rests as a bid. A BUY limit at 102 can match the resting ask at 102. Each symbol has its own separate book.</p>
        </section>

        <section className="help-card" id="order-statuses" aria-labelledby="statuses-heading">
          <span className="help-step">05 · ORDER LIFECYCLE</span>
          <h2 id="statuses-heading">Order statuses</h2>
          <div className="help-table-wrap">
            <table className="help-data-table" aria-label="Order status definitions">
              <thead><tr><th scope="col">Status</th><th scope="col">What it means</th><th scope="col">Can it still be canceled?</th></tr></thead>
              <tbody>
                <tr><th scope="row">Open</th><td>Accepted and waiting in the book; none has filled yet.</td><td>Yes.</td></tr>
                <tr><th scope="row">Partially filled</th><td>Some units traded; the remaining quantity is still active.</td><td>Yes, for the remaining quantity.</td></tr>
                <tr><th scope="row">Filled</th><td>The full order quantity traded.</td><td>No; it is no longer active.</td></tr>
                <tr><th scope="row">Canceled</th><td>The active remainder was canceled.</td><td>No; it is already canceled.</td></tr>
              </tbody>
            </table>
          </div>
          <p className="help-note-inline"><b>Rejected:</b> the application does not save a rejected order status. If input is invalid or a request cannot be accepted, it shows an error and no accepted order is added to the book.</p>
        </section>

        <section className="help-card" id="orders-and-trades" aria-labelledby="orders-heading">
          <span className="help-step">06 · REVIEW ACTIVITY</span>
          <h2 id="orders-heading">View orders, cancel, and review trades</h2>
          <ol className="help-steps">
            <li>Open <a href="/orders">My orders</a> and choose the symbol you want to review. This page lists the order history associated with your signed-in account and lets you filter by status.</li>
            <li>Choose <b>Cancel</b> beside your open or partially filled order. For a partially filled order, only its remaining quantity is canceled.</li>
            <li>Filled and canceled orders remain in your history but cannot be canceled again. The shared book shows currently resting market liquidity.</li>
            <li>Open <a href="/trades">My trades</a> for executions involving your orders. Use <a href="/market">Market</a> to see recent market-wide executions for the selected symbol.</li>
            <li>Use <b>Refresh</b> to request the current view immediately. Market and account pages also refresh automatically.</li>
          </ol>
        </section>

        <section className="help-card" id="profile-and-analytics" aria-labelledby="profile-heading">
          <span className="help-step">07 · YOUR ACCOUNT AND SUMMARY</span>
          <h2 id="profile-heading">Customer profile and analytics</h2>
          <div className="help-columns">
            <div><h3>Account profile</h3><p>Open <a href="/profile">Profile &amp; analytics</a> to view the display name and email used by your local simulator account. Use <b>Sign out</b> in the portal header to end the session; sign out returns you to the home page.</p></div>
            <div><h3>Activity analytics</h3><p>The profile page shows persisted totals for your orders by status, trades involving your orders, and executed quantity. The dashboard and Market page show the selected symbol’s best bid and best ask. The simulator does not calculate cash balance or profit and loss.</p></div>
          </div>
        </section>

        <section className="help-card" id="common-questions" aria-labelledby="faq-heading">
          <span className="help-step">08 · FAQs</span>
          <h2 id="faq-heading">Common questions</h2>
          <div className="help-faq">
            <details><summary>Why is my order still open?</summary><p>It has not found an eligible order on the other side at your limit price. It remains active in the shared practice book until it matches or you cancel it.</p></details>
            <details><summary>What happens when an order is partially filled?</summary><p>The matched quantity is recorded as a trade. The remaining quantity stays active and can still match later or be canceled.</p></details>
            <details><summary>Why did my order submission fail?</summary><p>Check that you are signed in, selected a supported symbol, and entered a positive whole-number price and quantity. Read the message shown above the dashboard; a failed request is not an accepted order.</p></details>
            <details><summary>Why can’t I cancel an order?</summary><p>Only active open or partially filled orders can be canceled. A filled or already canceled order is no longer active. If it was partially filled, cancellation applies only to the unfilled remainder.</p></details>
            <details><summary>Can I see another account’s private history?</summary><p>No. The market book and market-wide trade feed are shared, while My orders, My trades, cancellation, and the profile totals are limited to activity attributed to your signed-in account. Older records created before account attribution may not appear in personal history.</p></details>
          </div>
        </section>

        <section className="help-card" id="troubleshooting" aria-labelledby="troubleshooting-heading">
          <span className="help-step">09 · TROUBLESHOOTING</span>
          <h2 id="troubleshooting-heading">If something does not look right</h2>
          <ul className="help-facts">
            <li><b>Sign-in returns you to the login page:</b> sign in again; your session may have expired.</li>
            <li><b>The order form shows an error:</b> check the selected symbol and make sure price and quantity are positive whole numbers.</li>
            <li><b>No trade appears:</b> compare your limit price with the best price on the opposite side. A non-crossing order normally stays open.</li>
            <li><b>Your order is not in My orders:</b> confirm the selected symbol and account. Existing records from before account-specific history was added may not be attributed to an account.</li>
            <li><b>The connection indicator is unavailable:</b> use Refresh and try again. If it persists, sign out and back in; the service may be temporarily unavailable.</li>
          </ul>
        </section>

        <div className="help-actions help-bottom-actions">
          <a className="site-button" href="/app">Open simulator</a>
          <a className="site-button site-button-secondary" href="/">Back home</a>
          <a className="help-back-top" href="#help-top">Back to top</a>
        </div>
      </main>
      <SiteFooter />
    </div>
  );
}
