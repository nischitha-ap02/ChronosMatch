import { useEffect, useState } from "react";
import { apiRequest } from "./api.js";
import { HelpPage, HomePage, LoginPage, SignupPage } from "./Pages.jsx";
import TradingDashboard from "./TradingDashboard.jsx";

const customerPages = {
  "/app": "dashboard",
  "/trade": "trade",
  "/market": "market",
  "/orders": "orders",
  "/trades": "trades",
  "/profile": "profile",
};

function App() {
  const path = window.location.pathname;
  const [user, setUser] = useState(null);
  const protectedPath = Object.prototype.hasOwnProperty.call(customerPages, path);
  const [checkingSession, setCheckingSession] = useState(protectedPath);

  useEffect(() => {
    if (!protectedPath) return;
    apiRequest("/api/auth/me")
      .then(setUser)
      .catch(() => {
        window.location.replace("/login?next=" + encodeURIComponent(path));
      })
      .finally(() => setCheckingSession(false));
  }, [path, protectedPath]);

  if (path === "/login") return <LoginPage />;
  if (path === "/signup") return <SignupPage />;
  if (path === "/help") return <HelpPage />;
  if (protectedPath) {
    if (checkingSession) return <div className="page-loading" role="status">Opening your simulator...</div>;
    return user ? <TradingDashboard user={user} page={customerPages[path]} /> : null;
  }
  return <HomePage />;
}

export default App;
