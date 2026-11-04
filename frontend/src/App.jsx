import { useEffect, useState } from "react";
import { apiRequest } from "./api.js";
import { AdminLoginPage, HelpPage, HomePage, LoginPage, SignupPage } from "./Pages.jsx";
import MarketOverviewPage from "./MarketOverviewPage.jsx";
import TradingTerminal from "./TradingTerminal.jsx";
import StockDetailsPage from "./StockDetailsPage.jsx";
import PositionsPage from "./PositionsPage.jsx";
import ProfilePage from "./ProfilePage.jsx";
import AdminConsole from "./AdminConsole.jsx";
import { AnalyticsPage, PaperActivityPage, PortfolioPage, WatchlistPage } from "./PortfolioPages.jsx";

const customerPaths = new Set([
  "/app",
  "/market",
  "/terminal",
  "/trade",
  "/stock",
  "/watchlist",
  "/portfolio",
  "/positions",
  "/orders",
  "/paper-orders",
  "/trades",
  "/history",
  "/paper-history",
  "/analytics",
  "/profile",
]);

function App() {
  const [currentPath, setCurrentPath] = useState(window.location.pathname);
  const [user, setUser] = useState(null);
  const [checkingSession, setCheckingSession] = useState(true);

  // Client-side Navigation helper
  const navigateTo = (path) => {
    window.history.pushState({}, "", path);
    setCurrentPath(window.location.pathname);
  };

  useEffect(() => {
    const handlePopState = () => {
      setCurrentPath(window.location.pathname);
    };
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  useEffect(() => {
    apiRequest("/api/auth/me")
      .then((userData) => {
        setUser(userData);
      })
      .catch(() => {
        setUser(null);
      })
      .finally(() => {
        setCheckingSession(false);
      });
  }, []);

  // Public / Auth Pages
  if (currentPath === "/login") return <LoginPage onNavigate={navigateTo} />;
  if (currentPath === "/signup") return <SignupPage onNavigate={navigateTo} />;
  if (currentPath === "/admin/login") return <AdminLoginPage onNavigate={navigateTo} />;
  if (currentPath === "/admin") return <AdminConsole onNavigate={navigateTo} />;
  if (currentPath === "/help") return <HelpPage onNavigate={navigateTo} />;

  // Protected customer pages
  const isCustomerRoute = customerPaths.has(currentPath);

  if (checkingSession && (isCustomerRoute || currentPath === "/")) {
    return <div className="page-loading" role="status">Initializing ChronosMatch Financial Terminal...</div>;
  }

  if (isCustomerRoute && !user) {
    window.location.replace("/login?next=" + encodeURIComponent(currentPath));
    return null;
  }

  if (user) {
    if (currentPath === "/" || currentPath === "/market" || currentPath === "/app") {
      return <MarketOverviewPage user={user} onNavigate={navigateTo} />;
    }
    if (currentPath === "/terminal" || currentPath === "/trade") {
      return <TradingTerminal user={user} onNavigate={navigateTo} />;
    }
    if (currentPath === "/stock") {
      return <StockDetailsPage user={user} onNavigate={navigateTo} />;
    }
    if (currentPath === "/watchlist") {
      return <WatchlistPage user={user} onNavigate={navigateTo} />;
    }
    if (currentPath === "/portfolio") {
      return <PortfolioPage user={user} onNavigate={navigateTo} />;
    }
    if (currentPath === "/positions") {
      return <PositionsPage user={user} onNavigate={navigateTo} />;
    }
    if (currentPath === "/orders" || currentPath === "/paper-orders") {
      return <PaperActivityPage user={user} mode="orders" onNavigate={navigateTo} />;
    }
    if (currentPath === "/trades" || currentPath === "/history" || currentPath === "/paper-history") {
      return <PaperActivityPage user={user} mode="history" onNavigate={navigateTo} />;
    }
    if (currentPath === "/analytics") {
      return <AnalyticsPage user={user} onNavigate={navigateTo} />;
    }
    if (currentPath === "/profile") {
      return <ProfilePage user={user} onNavigate={navigateTo} />;
    }
  }

  return <HomePage onNavigate={navigateTo} />;
}

export default App;
