import { useEffect, useState } from "react";
import { apiRequest } from "./api.js";
import Navbar from "./Navbar.jsx";

export default function ProfilePage({ user, onNavigate }) {
  const [profile, setProfile] = useState(user);
  const [displayName, setDisplayName] = useState(user?.display_name || "");
  const [email, setEmail] = useState(user?.email || "");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [inrAccount, setInrAccount] = useState(null);
  const [usdAccount, setUsdAccount] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    apiRequest("/api/auth/me").then((u) => {
      setProfile(u);
      setDisplayName(u.display_name || "");
      setEmail(u.email || "");
    }).catch(() => {});

    Promise.allSettled([
      apiRequest("/api/paper/account?currency=INR"),
      apiRequest("/api/paper/account?currency=USD"),
    ]).then(([inr, usd]) => {
      if (inr.status === "fulfilled") setInrAccount(inr.value);
      if (usd.status === "fulfilled") setUsdAccount(usd.value);
    });
  }, []);

  const handleUpdate = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const payload = {
        display_name: displayName,
        email,
      };
      if (newPassword.trim()) {
        payload.current_password = currentPassword;
        payload.new_password = newPassword;
      }
      const updated = await apiRequest("/api/auth/me", {
        method: "PATCH",
        body: JSON.stringify(payload),
      });
      setProfile(updated);
      setNotice("Profile updated successfully.");
      setCurrentPassword("");
      setNewPassword("");
    } catch (err) {
      setError(err.message || "Failed to update profile.");
    } finally {
      setBusy(false);
    }
  };

  const formatPrice = (val, curr) => {
    if (val == null || !Number.isFinite(Number(val))) return "—";
    return new Intl.NumberFormat(undefined, {
      style: "currency",
      currency: curr,
      maximumFractionDigits: 2,
    }).format(Number(val));
  };

  return (
    <div className="cm-page-shell">
      <Navbar user={profile} active="profile" onNavigate={onNavigate} />

      <main className="cm-overview-content">
        <section className="cm-overview-hero">
          <div className="cm-hero-text">
            <div className="cm-badge-row">
              <span className="cm-section-pill">TRADER ACCOUNT</span>
              <span className="cm-provider-pill">PAPER SIMULATOR IDENTITY</span>
            </div>
            <h1>Profile &amp; Account Settings</h1>
            <p>
              Manage your trader profile, review your virtual starting balances across INR and USD currency books, and configure security credentials.
            </p>
          </div>
        </section>

        {error && <div className="cm-alert error">{error}</div>}
        {notice && <div className="cm-alert success">{notice}</div>}

        <div className="cm-profile-layout-grid">
          {/* Account Overview Cards */}
          <div className="cm-profile-left">
            <section className="cm-screener-panel">
              <div className="cm-screener-toolbar">
                <h2>Virtual Currency Accounts</h2>
              </div>
              <div className="cm-profile-accounts-grid">
                <div className="cm-account-card inr">
                  <div className="cm-acc-card-top">
                    <span>🇮🇳 INDIAN RUPEE BOOK</span>
                    <span className="cm-market-badge open">ACTIVE</span>
                  </div>
                  <div className="cm-acc-card-main">
                    <small>Virtual Net Equity</small>
                    <strong>{formatPrice(inrAccount?.total_equity ?? 1000000, "INR")}</strong>
                  </div>
                  <div className="cm-acc-card-stats">
                    <div>
                      <span>Cash Available</span>
                      <b>{formatPrice(inrAccount?.available_cash ?? 1000000, "INR")}</b>
                    </div>
                    <div>
                      <span>Initial Balance</span>
                      <b>{formatPrice(inrAccount?.initial_balance ?? 1000000, "INR")}</b>
                    </div>
                  </div>
                </div>

                <div className="cm-account-card usd">
                  <div className="cm-acc-card-top">
                    <span>🇺🇸 US DOLLAR BOOK</span>
                    <span className="cm-market-badge open">ACTIVE</span>
                  </div>
                  <div className="cm-acc-card-main">
                    <small>Virtual Net Equity</small>
                    <strong>{formatPrice(usdAccount?.total_equity ?? 100000, "USD")}</strong>
                  </div>
                  <div className="cm-acc-card-stats">
                    <div>
                      <span>Cash Available</span>
                      <b>{formatPrice(usdAccount?.available_cash ?? 100000, "USD")}</b>
                    </div>
                    <div>
                      <span>Initial Balance</span>
                      <b>{formatPrice(usdAccount?.initial_balance ?? 100000, "USD")}</b>
                    </div>
                  </div>
                </div>
              </div>
            </section>

            {/* Trading Simulation Rules Card */}
            <section className="cm-screener-panel" style={{ marginTop: 24 }}>
              <div className="cm-screener-toolbar">
                <h2>Simulation Fill Rules &amp; Margin Policies</h2>
              </div>
              <div className="cm-rules-content">
                <div className="cm-rule-item">
                  <strong>Market Order Execution:</strong>
                  <p>
                    Executed immediately at the latest reference price reported by the external market data feed (Twelve Data or verified offline snapshot).
                  </p>
                </div>
                <div className="cm-rule-item">
                  <strong>Limit Order Resting Policy:</strong>
                  <p>
                    Limit orders remain pending on the backend ledger and fill when an external provider quote crosses or touches the requested limit price.
                  </p>
                </div>
                <div className="cm-rule-item">
                  <strong>Short Position Collateral:</strong>
                  <p>
                    Opening a short position reserves 150% of the notional value as collateral in the virtual account. When the short is closed or covered, collateral is released and net P&amp;L is realized.
                  </p>
                </div>
                <div className="cm-rule-item">
                  <strong>No Brokerage or Real-Money Execution:</strong>
                  <p>
                    ChronosMatch is an educational trading terminal. All funds, balances, orders, and positions are simulated. No connection to real exchanges or brokerages exists.
                  </p>
                </div>
              </div>
            </section>
          </div>

          {/* Right Column: Edit Profile Form */}
          <div className="cm-profile-right">
            <section className="cm-screener-panel">
              <div className="cm-screener-toolbar">
                <h2>Edit Profile Information</h2>
              </div>
              <form className="cm-profile-form" onSubmit={handleUpdate}>
                <div className="cm-form-group">
                  <label>Trader Display Name</label>
                  <input
                    type="text"
                    required
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                  />
                </div>

                <div className="cm-form-group">
                  <label>Email Address</label>
                  <input
                    type="email"
                    required
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                  />
                </div>

                <div className="cm-form-divider" />
                <h3>Change Password (Optional)</h3>

                <div className="cm-form-group">
                  <label>Current Password</label>
                  <input
                    type="password"
                    placeholder="Enter current password to authorize changes"
                    value={currentPassword}
                    onChange={(e) => setCurrentPassword(e.target.value)}
                  />
                </div>

                <div className="cm-form-group">
                  <label>New Password</label>
                  <input
                    type="password"
                    placeholder="At least 8 characters"
                    value={newPassword}
                    onChange={(e) => setNewPassword(e.target.value)}
                  />
                </div>

                <button
                  type="submit"
                  className="cm-trade-btn"
                  style={{ width: "100%", marginTop: 12 }}
                  disabled={busy}
                >
                  {busy ? "Saving Changes..." : "Save Profile Settings"}
                </button>
              </form>
            </section>
          </div>
        </div>
      </main>
    </div>
  );
}
