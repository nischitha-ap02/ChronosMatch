import { useEffect, useMemo, useState } from "react";
import { apiRequest } from "./api.js";

const sections = [
  ["overview", "Overview"],
  ["customers", "Customers"],
  ["orders", "Orders"],
  ["trades", "Trades"],
  ["paper", "Paper trading"],
  ["datasets", "Datasets"],
  ["analytics", "Analytics & reports"],
  ["audit", "Audit history"],
  ["settings", "Settings"],
];
const PAGE_SIZE = 20;

export default function AdminConsole() {
  const [admin, setAdmin] = useState(null);
  const [summary, setSummary] = useState(null);
  const [section, setSection] = useState("overview");
  const [data, setData] = useState(null);
  const [detail, setDetail] = useState(null);
  const [search, setSearch] = useState("");
  const [filters, setFilters] = useState({});
  const [page, setPage] = useState(1);
  const [file, setFile] = useState(null);
  const [refreshKey, setRefreshKey] = useState(0);
  const [ready, setReady] = useState(false);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let active = true;
    (async () => {
      try {
        const identity = await apiRequest("/api/admin/auth/me");
        if (identity.role !== "ADMIN") throw new Error("Administrator access is required.");
        const overview = await apiRequest("/api/admin/summary");
        if (!active) return;
        setAdmin(identity);
        setSummary(overview);
        setReady(true);
        setError("");
      } catch (cause) {
        if (cause.message?.toLowerCase().includes("sign in") || cause.message?.includes("401")) {
          window.location.replace("/admin/login");
          return;
        }
        if (active) setError(cause.message || "Administrator access could not be verified.");
      } finally {
        if (active) setLoading(false);
      }
    })();
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!ready) return undefined;
    let active = true;
    setRefreshing(true);
    const params = new URLSearchParams({ page: String(page), page_size: String(PAGE_SIZE) });
    if (search.trim() && ["customers", "orders", "trades"].includes(section)) params.set("search", search.trim());
    if (section === "customers" && filters.activity) params.set("activity", filters.activity);
    if (section === "orders" || section === "trades") {
      for (const key of ["symbol", "side", "status", "customer_id"]) {
        if (filters[key]) params.set(key, filters[key]);
      }
      if (filters.date_from) params.set("date_from", `${filters.date_from}T00:00:00Z`);
      if (filters.date_to) params.set("date_to", `${filters.date_to}T23:59:59.999Z`);
    }
    if (section === "audit") {
      for (const key of ["action", "actor_id", "target_id"]) if (filters[key]) params.set(key, filters[key]);
    }
    const routes = {
      customers: "/api/admin/customers",
      orders: "/api/admin/orders",
      trades: "/api/admin/trades",
      datasets: "/api/admin/datasets",
      analytics: "/api/admin/analytics",
      audit: "/api/admin/audit",
      settings: "/api/admin/settings",
    };
    const path = routes[section];
    if (section === "paper") {
      Promise.all([
        apiRequest("/api/admin/paper/summary"),
        apiRequest(`/api/admin/paper/accounts?page=${page}&page_size=${PAGE_SIZE}`),
        apiRequest(`/api/admin/paper/orders?page=${page}&page_size=${PAGE_SIZE}`),
        apiRequest("/api/admin/paper/settings"),
        apiRequest("/api/admin/market-data/status"),
      ]).then(([paperSummary, accounts, paperOrders, paperSettings, marketDataStatus]) => {
        if (active) { setData({ paperSummary, accounts, paperOrders, paperSettings, marketDataStatus }); setError(""); }
      }).catch((cause) => { if (active) setError(cause.message || "Paper trading administration could not be loaded."); })
        .finally(() => { if (active) setRefreshing(false); });
    } else if (!path) {
      Promise.all([apiRequest("/api/admin/summary"), apiRequest("/api/admin/analytics")])
        .then(([overview, analytics]) => {
          if (active) { setSummary(overview); setData(analytics); setError(""); }
        })
        .catch((cause) => { if (active) setError(cause.message || "Overview could not be loaded."); })
        .finally(() => { if (active) setRefreshing(false); });
    } else {
      apiRequest(`${path}?${params.toString()}`)
        .then((result) => { if (active) { setData(result); setError(""); } })
        .catch((cause) => { if (active) setError(cause.message || `${section} could not be loaded.`); })
        .finally(() => { if (active) setRefreshing(false); });
    }
    return () => { active = false; };
  }, [ready, section, page, search, filters, refreshKey]);

  const updateFilter = (key, value) => {
    setPage(1);
    setFilters((current) => ({ ...current, [key]: value }));
  };
  const changeSection = (next) => {
    setSection(next);
    setSearch("");
    setFilters({});
    setPage(1);
    setDetail(null);
    setError("");
    setNotice("");
  };
  const refresh = () => setRefreshKey((value) => value + 1);
  const signOut = async () => {
    try {
      await apiRequest("/api/admin/auth/logout", { method: "POST" });
      window.location.assign("/admin/login");
    } catch (cause) { setError(cause.message || "Could not sign out."); }
  };
  const inspect = async (path) => {
    try { setDetail(await apiRequest(path)); setError(""); }
    catch (cause) { setError(cause.message || "Details could not be loaded."); }
  };
  const cancelOrder = async (orderId) => {
    if (!window.confirm(`Cancel active order ${orderId}? This uses the matching engine's normal cancellation rule.`)) return;
    try {
      await apiRequest(`/api/admin/orders/${encodeURIComponent(orderId)}/cancel`, {
        method: "POST", body: JSON.stringify({ confirmation: `CANCEL ${orderId}` }),
      });
      setNotice(`Order ${orderId} was canceled.`);
      setDetail(null);
      refresh();
    } catch (cause) { setError(cause.message || "Order cancellation failed."); }
  };
  const uploadDataset = async (event) => {
    event.preventDefault();
    const form = event.currentTarget;
    if (!file) { setError("Choose a CSV or JSON dataset first."); return; }
    const body = new FormData();
    body.set("file", file);
    try {
      const saved = await apiRequest("/api/admin/datasets", { method: "POST", body });
      setFile(null);
      form.reset();
      setNotice(`${saved.name} imported for safe preview (${saved.record_count} records). It has not been added to the trading engine.`);
      setError("");
      refresh();
    } catch (cause) { setError(cause.message || "Dataset import failed."); }
  };
  const deleteDataset = async (dataset) => {
    const confirmation = window.prompt(`Type DELETE DATASET ${dataset.dataset_id} to permanently remove this imported dataset.`);
    if (confirmation !== `DELETE DATASET ${dataset.dataset_id}`) return;
    try {
      await apiRequest(`/api/admin/datasets/${encodeURIComponent(dataset.dataset_id)}`, {
        method: "DELETE", body: JSON.stringify({ confirmation }),
      });
      setNotice(`${dataset.name} was deleted.`);
      setDetail(null);
      refresh();
    } catch (cause) { setError(cause.message || "Dataset deletion failed."); }
  };
  const changeCustomerStatus = async (customer, action) => {
    const verb = action === "suspend" ? "Suspend" : "Activate";
    const warning = action === "suspend"
      ? ` ${customer.display_name} will be signed out and will not be able to sign in or place orders.`
      : ` ${customer.display_name} will be able to sign in again.`;
    if (!window.confirm(`${verb} ${customer.email}?${warning}`)) return;
    try {
      await apiRequest(`/api/admin/customers/${encodeURIComponent(customer.user_id)}/${action}`, { method: "POST" });
      setNotice(`${customer.display_name} was ${action === "suspend" ? "suspended" : "activated"}.`);
      setError("");
      refresh();
    } catch (cause) { setError(cause.message || "The customer status could not be changed."); }
  };
  const resetSimulator = async () => {
    if (!window.confirm("This removes all simulator orders, trades, and benchmark runs from the local database. Customer accounts, datasets, and audit entries are retained. Continue?")) return;
    const confirmation = window.prompt('Type RESET to clear simulator history.');
    if (confirmation !== "RESET") return;
    try {
      await apiRequest("/api/reset", { method: "POST", body: JSON.stringify({ confirmation }) });
      setNotice("Simulator orders, trades, and benchmark runs were reset.");
      setDetail(null);
      refresh();
    } catch (cause) { setError(cause.message || "Simulator reset failed."); }
  };
  const updatePaperStartingBalances = async (values) => {
    try {
      const result = await apiRequest("/api/admin/paper/settings", { method: "PATCH", body: JSON.stringify(values) });
      setNotice(`New-account defaults updated: INR ${Number(result.starting_balances.INR).toLocaleString()} · USD ${Number(result.starting_balances.USD).toLocaleString()}. Existing accounts are unchanged.`);
      setError("");
      refresh();
    } catch (cause) { setError(cause.message || "Paper account defaults could not be updated."); }
  };
  const resetPaperAccount = async (account) => {
    const expected = `RESET PAPER ACCOUNT ${account.user_id} ${account.currency}`;
    if (!window.confirm(`Reset ${account.display_name}'s ${account.currency} paper account? Open positions and reserved funds will be cleared. Existing order and transaction records remain preserved.`)) return;
    const confirmation = window.prompt(`Type exactly: ${expected}`);
    if (confirmation !== expected) return;
    try {
      await apiRequest(`/api/admin/paper/accounts/${encodeURIComponent(account.user_id)}/${account.currency}/reset`, { method: "POST", body: JSON.stringify({ confirmation }) });
      setNotice(`${account.display_name}'s ${account.currency} paper account was reset; action recorded in administrator audit history.`);
      refresh();
    } catch (cause) { setError(cause.message || "Paper account reset failed."); }
  };

  if (loading) return <main className="admin-loading" role="status">Checking administrator session…</main>;

  const paged = data?.items ? data : null;
  const pages = paged ? Math.max(1, Math.ceil(paged.total / paged.page_size)) : 1;

  return (
    <main className="app-shell admin-shell">
      <header className="topbar admin-topbar">
        <a href="/admin" className="brand-lockup brand-link">
          <div className="brand-mark"><span aria-hidden="true">C</span></div>
          <div><div className="brand-name">Chronos<span>Match</span></div><div className="brand-caption">ADMIN WORKSPACE</div></div>
        </a>
        <div className="top-actions">
          {admin && <span className="account-name">{admin.display_name} · ADMIN</span>}
          <button className="button button-quiet" onClick={refresh} disabled={refreshing}>{refreshing ? "Refreshing…" : "Refresh data"}</button>
          <button className="button button-outline" onClick={() => void signOut()}>Admin sign out</button>
        </div>
      </header>
      <nav className="admin-tabs" aria-label="Administrator sections" role="tablist">
        {sections.map(([id, label]) => (
          <button key={id} type="button" role="tab" aria-selected={section === id} className={section === id ? "selected" : ""} onClick={() => changeSection(id)}>{label}</button>
        ))}
      </nav>
      <section className="admin-heading">
        <div><p className="eyebrow">PROTECTED ADMIN AREA · LOCAL SIMULATOR</p><h1>{sections.find(([id]) => id === section)?.[1]}</h1><p>Administrative views use persisted simulator data. Matching continues in the in-memory engine.</p></div>
        <span className={`admin-health ${summary?.database_connected ? "is-online" : "is-offline"}`}><i aria-hidden="true" />{summary?.database_connected ? "MongoDB connected" : "MongoDB unavailable"}</span>
      </section>
      {error && <div className="alert alert-error" role="alert">{error}<button onClick={() => setError("")} aria-label="Dismiss error">×</button></div>}
      {notice && <div className="alert admin-success" role="status">{notice}<button onClick={() => setNotice("")} aria-label="Dismiss message">×</button></div>}
      {section === "overview" && <Overview summary={summary} analytics={data} onSection={changeSection} />}
      {section === "customers" && <Customers data={paged} search={search} setSearch={setSearch} filters={filters} updateFilter={updateFilter} page={page} setPage={setPage} pages={pages} onInspect={(id) => void inspect(`/api/admin/customers/${encodeURIComponent(id)}`)} onStatusChange={changeCustomerStatus} />}
      {section === "orders" && <Orders data={paged} search={search} setSearch={setSearch} filters={filters} updateFilter={updateFilter} page={page} setPage={setPage} pages={pages} onInspect={(id) => void inspect(`/api/admin/orders/${encodeURIComponent(id)}`)} onCancel={cancelOrder} />}
      {section === "trades" && <Trades data={paged} search={search} setSearch={setSearch} filters={filters} updateFilter={updateFilter} page={page} setPage={setPage} pages={pages} onInspect={(id) => void inspect(`/api/admin/trades/${encodeURIComponent(id)}`)} />}
      {section === "paper" && <PaperManagement data={data} onSaveBalances={updatePaperStartingBalances} onResetAccount={resetPaperAccount} />}
      {section === "datasets" && <Datasets data={paged} file={file} setFile={setFile} onUpload={uploadDataset} onPreview={(id) => void inspect(`/api/admin/datasets/${encodeURIComponent(id)}`)} onDelete={deleteDataset} page={page} setPage={setPage} pages={pages} />}
      {section === "analytics" && <Analytics data={data} />}
      {section === "audit" && <Audit data={paged} filters={filters} updateFilter={updateFilter} page={page} setPage={setPage} pages={pages} />}
      {section === "settings" && <Settings data={data} onReset={resetSimulator} />}
      {detail && <DetailPanel detail={detail} onClose={() => setDetail(null)} onCancel={section === "orders" && ["open", "partially_filled"].includes(detail.order?.status) ? () => cancelOrder(detail.order.order_id) : null} onDelete={section === "datasets" ? () => deleteDataset(detail) : null} />}
      {paged && <Pagination page={page} pages={pages} total={paged.total} setPage={setPage} />}
      <footer className="footer"><span>LOCAL ADMINISTRATION · EDUCATIONAL SIMULATOR</span><span><a href="/">Public home</a> · <a href="/help">Customer help</a></span></footer>
    </main>
  );
}

function Overview({ summary, analytics, onSection }) {
  const cards = [
    ["CUSTOMERS", summary?.customer_accounts], ["ORDERS", summary?.total_orders],
    ["ACTIVE ORDERS", summary?.active_orders], ["TRADES", summary?.total_trades],
    ["FILLED ORDERS", summary?.filled_orders], ["CANCELED ORDERS", summary?.canceled_orders],
  ];
  return <>
    <section className="metric-grid admin-metric-grid" aria-label="Persisted simulator totals">
      {cards.map(([label, value]) => <MetricCard key={label} label={label} value={value ?? "—"} />)}
    </section>
    <div className="admin-overview-grid">
      <section className="panel admin-panel"><p className="eyebrow">SYSTEM STATUS</p><h2>Local service checks</h2>
        <StatusRow label="MongoDB persistence" ok={summary?.database_connected} detail={summary?.database_connected ? "Connected" : "Unavailable"} />
        <StatusRow label="Matching engine" ok={summary?.engine_ready} detail={summary?.engine_ready ? "Ready · in-memory books" : "Unavailable"} />
        <p className="admin-muted">Symbols: {summary?.supported_symbols?.join(", ") || "—"}</p>
      </section>
      <section className="panel admin-panel"><p className="eyebrow">RECENT MARKET COUNTS</p><h2>Orders by status</h2>
        <KeyValueList values={analytics?.orders_by_status} empty="No order records yet." />
      </section>
    </div>
    <section className="admin-shortcuts" aria-label="Administrative shortcuts">
      {["customers", "orders", "trades", "paper", "datasets", "analytics", "audit", "settings"].map((id) => <button key={id} className="button button-quiet" onClick={() => onSection(id)}>{sections.find(([key]) => key === id)?.[1]} →</button>)}
    </section>
    <section className="panel admin-note"><p className="eyebrow">ACCOUNT CONTROL</p><h2>Suspend or re-activate customers</h2><p>Open the Customers section to suspend an account. A suspended customer is signed out at once and cannot sign in or place orders until you activate the account again. Their existing orders are not changed; cancel them from the Orders section if needed. Every change is written to the audit log. Customer registration cannot grant administrator privileges.</p></section>
  </>;
}

function Customers({ data, search, setSearch, filters, updateFilter, page, setPage, pages, onInspect, onStatusChange }) {
  return <>
    <FilterBar>
      <label>Search customers<input value={search} onChange={(e) => { setPage(1); setSearch(e.target.value); }} placeholder="Name, email, or customer ID" /></label>
      <SelectFilter label="Account activity" value={filters.activity || ""} onChange={(v) => updateFilter("activity", v)} options={[["orders", "Has orders"], ["trades", "Has trades"], ["active_orders", "Has active orders"], ["no_activity", "No trading activity"]]} />
    </FilterBar>
    <DataTable columns={["Customer", "Email", "Status", "Created", "Orders", "Trades", "Actions"]} empty="No customers matched these filters." rows={(data?.items || []).map((c) => [<><strong>{c.display_name}</strong><small className="mono">{c.user_id}</small></>, c.email, <StatusBadge value={(c.status || "ACTIVE").toLowerCase()} />, formatDate(c.created_at), c.order_count, c.trade_count, <div className="table-actions"><button className="table-action" onClick={() => onInspect(c.user_id)}>Account activity</button>{c.status === "SUSPENDED" ? <button className="table-action" onClick={() => onStatusChange(c, "activate")}>Activate</button> : <button className="table-action danger" onClick={() => onStatusChange(c, "suspend")}>Suspend</button>}</div>])} />
  </>;
}

function Orders({ data, search, setSearch, filters, updateFilter, page, setPage, pages, onInspect, onCancel }) {
  return <>
    <FilterBar>
      <label>Search<input value={search} onChange={(e) => { setPage(1); setSearch(e.target.value); }} placeholder="Order ID or symbol" /></label>
      <label>Symbol<input value={filters.symbol || ""} onChange={(e) => updateFilter("symbol", e.target.value.toUpperCase())} placeholder="Any" /></label>
      <SelectFilter label="Side" value={filters.side || ""} onChange={(v) => updateFilter("side", v)} options={[["buy", "Buy"], ["sell", "Sell"]]} />
      <SelectFilter label="Status" value={filters.status || ""} onChange={(v) => updateFilter("status", v)} options={[["open", "Open"], ["partially_filled", "Partially filled"], ["filled", "Filled"], ["canceled", "Canceled"]]} />
      <label>Customer ID<input value={filters.customer_id || ""} onChange={(e) => updateFilter("customer_id", e.target.value)} placeholder="Optional" /></label>
      <label>From<input type="date" value={filters.date_from || ""} onChange={(e) => updateFilter("date_from", e.target.value)} /></label>
      <label>To<input type="date" value={filters.date_to || ""} onChange={(e) => updateFilter("date_to", e.target.value)} /></label>
    </FilterBar>
    <DataTable columns={["Order", "Symbol", "Side", "Price (ticks)", "Quantity", "Status", "Customer", "Actions"]} empty="No orders matched these filters." rows={(data?.items || []).map((o) => [<><strong className="mono">{o.order_id}</strong><small>{formatDate(o.created_at)}</small></>, o.symbol, o.side, o.order_type === "market" ? "MKT" : o.price_ticks, `${o.filled_quantity} / ${o.original_quantity} · ${o.remaining_quantity} left`, <StatusBadge value={o.status} />, <small className="mono">{o.owner_id || "legacy"}</small>, <div className="table-actions"><button className="table-action" onClick={() => onInspect(o.order_id)}>Inspect</button>{["open", "partially_filled"].includes(o.status) && <button className="table-action danger" onClick={() => onCancel(o.order_id)}>Cancel</button>}</div>])} />
  </>;
}

function Trades({ data, search, setSearch, filters, updateFilter, onInspect }) {
  return <>
    <FilterBar>
      <label>Search<input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Trade or order ID" /></label>
      <label>Symbol<input value={filters.symbol || ""} onChange={(e) => updateFilter("symbol", e.target.value.toUpperCase())} placeholder="Any" /></label>
      <SelectFilter label="Taker side" value={filters.side || ""} onChange={(v) => updateFilter("side", v)} options={[["buy", "Buy"], ["sell", "Sell"]]} />
      <label>Customer ID<input value={filters.customer_id || ""} onChange={(e) => updateFilter("customer_id", e.target.value)} placeholder="Optional" /></label>
      <label>From<input type="date" value={filters.date_from || ""} onChange={(e) => updateFilter("date_from", e.target.value)} /></label>
      <label>To<input type="date" value={filters.date_to || ""} onChange={(e) => updateFilter("date_to", e.target.value)} /></label>
    </FilterBar>
    <DataTable columns={["Trade", "Symbol", "Price ticks", "Quantity", "Taker side", "Timestamp", "Order references", ""]} empty="No trades matched these filters." rows={(data?.items || []).map((t) => [<strong className="mono">{t.trade_id}</strong>, t.symbol, t.price_ticks, t.quantity, t.taker_side, formatDate(t.timestamp), <small className="mono">{t.maker_order_id}<br />{t.taker_order_id}</small>, <button className="table-action" onClick={() => onInspect(t.trade_id)}>Inspect</button>])} />
  </>;
}

function Datasets({ data, file, setFile, onUpload, onPreview, onDelete }) {
  return <>
    <section className="panel dataset-import"><div><p className="eyebrow">SAFE DATASET LIBRARY</p><h2>Import for preview and reporting</h2><p>CSV and JSON files are validated and stored as inert records in a separate MongoDB collection. They are never executed or loaded into the matching engine.</p></div>
      <form onSubmit={onUpload}><label htmlFor="admin-dataset-file">CSV or JSON · max 1 MiB</label><input id="admin-dataset-file" type="file" accept=".csv,.json,application/json,text/csv" onChange={(e) => setFile(e.target.files?.[0] || null)} /><button className="button button-primary" disabled={!file}>Validate and import</button></form>
    </section>
    <DataTable columns={["Dataset", "Format", "Records", "Fields", "Size", "Imported", "Actions"]} empty="No datasets have been imported." rows={(data?.items || []).map((d) => [<><strong>{d.name}</strong><small className="mono">{d.dataset_id}</small></>, d.format.toUpperCase(), d.record_count, d.fields?.join(", "), formatBytes(d.size_bytes), formatDate(d.created_at), <div className="table-actions"><button className="table-action" onClick={() => onPreview(d.dataset_id)}>Preview</button><button className="table-action danger" onClick={() => onDelete(d)}>Delete</button></div>])} />
  </>;
}

function Analytics({ data }) {
  const totalOrders = Object.values(data?.orders_by_status || {}).reduce((a, b) => a + b, 0);
  const totalTrades = Object.values(data?.trades_by_symbol || {}).reduce((a, item) => a + item.trade_count, 0);
  return <>
    <section className="metric-grid admin-metric-grid">
      <MetricCard label="AGGREGATE ORDERS" value={totalOrders} /><MetricCard label="EXECUTED TRADES" value={totalTrades} /><MetricCard label="TRADED QUANTITY" value={data?.total_traded_quantity ?? 0} />
    </section>
    <div className="admin-overview-grid">
      <section className="panel admin-panel"><p className="eyebrow">ORDERS</p><h2>By status</h2><KeyValueList values={data?.orders_by_status} empty="No order records yet." /></section>
      <section className="panel admin-panel"><p className="eyebrow">ORDERS</p><h2>By symbol</h2><KeyValueList values={data?.orders_by_symbol} empty="No order records yet." /></section>
    </div>
    <section className="panel admin-panel"><p className="eyebrow">EXECUTIONS</p><h2>Trades by symbol</h2>
      {Object.keys(data?.trades_by_symbol || {}).length ? <DataTable columns={["Symbol", "Trades", "Traded quantity"]} rows={Object.entries(data.trades_by_symbol).map(([symbol, value]) => [symbol, value.trade_count, value.traded_quantity])} /> : <EmptyState text="No trade records yet." />}
    </section>
    <p className="admin-muted">Counts are calculated from persisted MongoDB order and trade records; no sample metrics are inserted.</p>
  </>;
}

function PaperManagement({ data, onSaveBalances, onResetAccount }) {
  const [inr, setInr] = useState(1000000);
  const [usd, setUsd] = useState(100000);
  useEffect(() => {
    if (data?.paperSettings?.starting_balances) {
      setInr(data.paperSettings.starting_balances.INR);
      setUsd(data.paperSettings.starting_balances.USD);
    }
  }, [data?.paperSettings]);
  const summary = data?.paperSummary;
  const accounts = data?.accounts?.items || [];
  const orders = data?.paperOrders?.items || [];
  return <>
    <section className="metric-grid admin-metric-grid">
      <MetricCard label="PAPER ACCOUNTS" value={summary?.paper_accounts ?? "—"} />
      <MetricCard label="PAPER ORDERS" value={summary?.paper_orders ?? "—"} />
      <MetricCard label="FILLED ORDERS" value={summary?.filled_orders ?? "—"} />
      <MetricCard label="OPEN POSITIONS" value={summary?.active_positions ?? "—"} />
      <MetricCard label="OPEN LIMITS" value={summary?.open_orders ?? "—"} />
      <MetricCard label="REJECTED ORDERS" value={summary?.rejected_orders ?? "—"} />
    </section>
    <section className="panel admin-panel">
      <p className="eyebrow">MARKET DATA PROVIDER</p><h2>Provider configuration</h2>
      <div className="admin-overview-grid">
        <div><StatusRow label="Provider configured" ok={!!data?.marketDataStatus?.configured} detail={data?.marketDataStatus?.provider || "No API key configured"} /></div>
        <div><StatusRow label="Global data mode" ok={false} detail={`${data?.marketDataStatus?.data_mode || "unknown"} · exchange entitlement not verified`} /></div>
        <div><StatusRow label="Transport" ok={false} detail="REST polling · WebSocket streaming disabled" /></div>
      </div>
      <div className="admin-market-modes">{(data?.marketDataStatus?.exchanges || []).map((exchange) => <StatusRow key={exchange} label={`${exchange} configured mode`} ok={false} detail={`${data?.marketDataStatus?.exchange_data_modes?.[exchange] || data?.marketDataStatus?.data_mode || "unknown"} · not independently verified`} />)}</div>
      <p className="admin-muted">Credentials remain in the backend environment. This view reports configuration only; it does not claim an external provider connection has been tested.</p>
    </section>
    <section className="panel admin-panel paper-defaults-panel">
      <p className="eyebrow">NEW CUSTOMER ACCOUNT POLICY</p><h2>Virtual starting balances</h2>
      <p className="admin-muted">These defaults apply only when a new paper currency account is first created. Existing customer balances are never changed by this setting.</p>
      <form className="paper-defaults-form" onSubmit={(event) => { event.preventDefault(); onSaveBalances({ inr: Number(inr), usd: Number(usd) }); }}>
        <label>INR starting balance<input type="number" min="1" step="0.01" value={inr} onChange={(event) => setInr(event.target.value)} required /></label>
        <label>USD starting balance<input type="number" min="1" step="0.01" value={usd} onChange={(event) => setUsd(event.target.value)} required /></label>
        <button className="button button-primary" type="submit" disabled={!Number.isFinite(Number(inr)) || Number(inr) <= 0 || !Number.isFinite(Number(usd)) || Number(usd) <= 0}>Save defaults</button>
      </form>
      <p className="admin-muted">Persisted application setting · {data?.paperSettings?.applies_to || "New accounts only"}</p>
    </section>
    <section className="panel admin-panel"><p className="eyebrow">CUSTOMER PAPER ACCOUNTS</p><h2>Account inspection and reset</h2>
      {accounts.length ? <DataTable columns={["Customer", "Currency", "Available cash", "Equity", "Positions", "Realized P&L", "Updated", "Action"]} rows={accounts.map((account) => [<><strong>{account.display_name}</strong><small>{account.email}</small><small className="mono">{account.user_id}</small></>, account.currency, account.available_cash?.toLocaleString(), account.total_equity?.toLocaleString?.() ?? (Number(account.available_cash || 0) + Number(account.reserved_cash || 0) + Number(account.collateral || 0)).toLocaleString(), account.positions?.length || 0, account.realized_pnl?.toLocaleString(), formatDate(account.updated_at), <button className="table-action danger" onClick={() => onResetAccount(account)}>Reset account</button>])} /> : <EmptyState text="No customer paper accounts have been created yet." />}
    </section>
    <section className="panel admin-panel"><p className="eyebrow">RECENT PAPER ORDERS</p><h2>Order inspection</h2>
      {orders.length ? <DataTable columns={["Created", "Customer", "Symbol", "Action", "Type", "Quantity", "Fill / Limit", "Status"]} rows={orders.map((order) => [formatDate(order.created_at), <><strong>{order.display_name}</strong><small>{order.email}</small></>, order.symbol, order.action, order.order_type, order.quantity, (order.fill_price ?? order.limit_price)?.toLocaleString?.() ?? "—", <StatusBadge value={order.status.toLowerCase()} />])} /> : <EmptyState text="No paper orders have been placed." />}
    </section>
    <p className="admin-muted">Paper orders are simulated records only. These administrator views do not expose passwords, session tokens, or brokerage credentials.</p>
  </>;
}

function Audit({ data, filters, updateFilter }) {
  return <>
    <FilterBar>
      <label>Action<input value={filters.action || ""} onChange={(e) => updateFilter("action", e.target.value)} placeholder="e.g. dataset.import" /></label>
      <label>Actor ID<input value={filters.actor_id || ""} onChange={(e) => updateFilter("actor_id", e.target.value)} /></label>
      <label>Target ID<input value={filters.target_id || ""} onChange={(e) => updateFilter("target_id", e.target.value)} /></label>
    </FilterBar>
    <DataTable columns={["When", "Actor", "Action", "Target", "Result", "Details"]} empty="No administrator actions have been recorded." rows={(data?.items || []).map((row) => [formatDate(row.created_at), <small className="mono">{row.actor_id}</small>, row.action, <><span>{row.target_type}</span><small className="mono">{row.target_id}</small></>, <StatusBadge value={row.result} />, <code className="audit-details">{JSON.stringify(row.details || {})}</code>])} />
  </>;
}

function Settings({ data, onReset }) {
  if (!data) return <EmptyState text="Loading local system settings…" />;
  return <section className="panel admin-panel settings-panel"><p className="eyebrow">CURRENT LOCAL CONFIGURATION</p><h2>Read-only system settings</h2>
    <StatusRow label="MongoDB" ok={data.database_connected} detail={`${data.database_connected ? "Connected" : "Unavailable"} · ${data.database_name}`} />
    <StatusRow label="Application mode" ok={data.local_only} detail={data.local_only ? "Local only" : "Unknown"} />
    <KeyValueList values={{ "Supported symbols": data.supported_symbols?.join(", "), "Administrator accounts": data.administrator_accounts, "Dataset limit": `${formatBytes(data.dataset_import?.max_bytes)} / ${data.dataset_import?.max_records} records`, "Account activation controls": data.account_state_controls ? "Available" : "Not in current user model" }} />
    <p className="admin-muted">Settings are read-only because application configuration comes from the local environment. Customer roles, passwords, and account state cannot be changed here.</p>
    <div className="admin-reset-control"><div><h3>Reset simulator history</h3><p>This clears persisted orders, trades, and benchmark runs. Customer accounts, imported datasets, and audit history are retained.</p></div><button className="button button-outline danger-button" onClick={onReset}>Reset simulator data</button></div>
  </section>;
}

function DetailPanel({ detail, onClose, onCancel, onDelete }) {
  const orderData = detail.order ? detail : null;
  const dataset = detail.dataset_id ? detail : null;
  return <section className="panel admin-detail" aria-live="polite">
    <header><div><p className="eyebrow">RECORD DETAILS</p><h2>{dataset ? dataset.name : orderData ? `Order ${orderData.order.order_id}` : detail.user_id ? detail.display_name : detail.trade_id || "Details"}</h2></div><button className="button button-quiet" onClick={onClose}>Close</button></header>
    {orderData ? <>
      <KeyValueList values={orderData.order} empty="Order details unavailable." />
      <h3>Fill history</h3>
      {orderData.fills?.length ? <DataTable columns={["Trade", "Price ticks", "Quantity", "Time", "Counterparty order"]} rows={orderData.fills.map((fill) => [fill.trade_id, fill.price_ticks, fill.quantity, formatDate(fill.timestamp), fill.maker_order_id === orderData.order.order_id ? fill.taker_order_id : fill.maker_order_id])} /> : <EmptyState text="This order has no executions." />}
      {onCancel && <button className="button button-outline danger-button" onClick={onCancel}>Cancel active order</button>}
    </> : dataset ? <>
      <KeyValueList values={{ format: dataset.format, records: dataset.record_count, fields: dataset.fields?.join(", "), bytes: dataset.size_bytes, created_at: formatDate(dataset.created_at), created_by: dataset.created_by }} empty="Dataset metadata unavailable." />
      <h3>First records</h3><pre className="dataset-preview">{JSON.stringify(dataset.records || [], null, 2)}</pre>
      {onDelete && <button className="button button-outline danger-button" onClick={onDelete}>Delete dataset</button>}
    </> : <KeyValueList values={detail.activity ? { ...detail, activity: JSON.stringify(detail.activity) } : detail} empty="Record details unavailable." />}
  </section>;
}

function FilterBar({ children }) { return <section className="panel admin-filters" aria-label="Search and filters">{children}</section>; }
function SelectFilter({ label, value, onChange, options }) { return <label>{label}<select value={value} onChange={(e) => onChange(e.target.value)}><option value="">Any</option>{options.map(([key, text]) => <option key={key} value={key}>{text}</option>)}</select></label>; }
function DataTable({ columns, rows = [], empty }) {
  if (!rows.length) return <section className="panel"><EmptyState text={empty || "No records found."} /></section>;
  return <div className="admin-table-wrap"><table className="admin-table"><thead><tr>{columns.map((column, i) => <th key={`${column}-${i}`}>{column}</th>)}</tr></thead><tbody>{rows.map((cells, row) => <tr key={row}>{cells.map((cell, i) => <td key={i}>{cell}</td>)}</tr>)}</tbody></table></div>;
}
function Pagination({ page, pages, total, setPage }) { return <nav className="admin-pagination" aria-label="Result pages"><span>{total} records · page {page} of {pages}</span><div><button className="button button-quiet" disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button><button className="button button-quiet" disabled={page >= pages} onClick={() => setPage(page + 1)}>Next</button></div></nav>; }
function MetricCard({ label, value }) { return <article className="metric-card"><div className="metric-label">{label}</div><div className="metric-value">{value}</div><div className="metric-sub">persisted local data</div></article>; }
function StatusRow({ label, ok, detail }) { return <div className="admin-status-row"><span><i className={ok ? "dot-ok" : "dot-error"} aria-hidden="true" />{label}</span><strong>{detail}</strong></div>; }
function KeyValueList({ values, empty }) {
  const entries = useMemo(() => Object.entries(values || {}).filter(([, value]) => value !== undefined && value !== null), [values]);
  if (!entries.length) return <EmptyState text={empty || "No data available."} />;
  return <dl className="admin-key-values">{entries.map(([key, value]) => <div key={key}><dt>{key.replaceAll("_", " ")}</dt><dd>{typeof value === "object" ? JSON.stringify(value) : String(value)}</dd></div>)}</dl>;
}
function StatusBadge({ value }) { return <span className={`admin-status-badge ${String(value).replaceAll("_", "-")}`}>{value}</span>; }
function EmptyState({ text }) { return <p className="admin-empty">{text}</p>; }
function formatDate(value) { if (!value) return "—"; const date = new Date(value); return Number.isNaN(date.getTime()) ? "—" : date.toLocaleString(); }
function formatBytes(value) { if (!Number.isFinite(Number(value))) return "—"; return Number(value) >= 1024 ? `${(Number(value) / 1024).toFixed(1)} KiB` : `${value} B`; }
