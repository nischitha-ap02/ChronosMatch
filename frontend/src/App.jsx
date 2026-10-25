import { useEffect, useState } from "react";
import { apiRequest } from "./api.js";
import { HelpPage, HomePage, LoginPage, SignupPage } from "./Pages.jsx";
import TradingDashboard from "./TradingDashboard.jsx";

function App() {
  const path = window.location.pathname;
  const [user, setUser] = useState(null);
  const [checkingSession, setCheckingSession] = useState(path === "/app");

  useEffect(() => {
    if (path !== "/app") return;
    apiRequest("/api/auth/me")
      .then(setUser)
      .catch(() => {
        window.location.replace("/login?next=%2Fapp");
      })
      .finally(() => setCheckingSession(false));
  }, [path]);

  if (path === "/login") return <LoginPage />;
  if (path === "/signup") return <SignupPage />;
  if (path === "/help") return <HelpPage />;
  if (path === "/app") {
    if (checkingSession) return <div className="page-loading">Opening your simulator…</div>;
    return user ? <TradingDashboard user={user} /> : null;
  }
  return <HomePage />;
}

export default App;
