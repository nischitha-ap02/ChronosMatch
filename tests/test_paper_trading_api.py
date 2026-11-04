from contextlib import contextmanager
from datetime import datetime, timezone

from fastapi.testclient import TestClient

from app.auth import hash_password
from app.web import create_app


class StubQuoteProvider:
    def __init__(self, price=100):
        self.price = price

    def quote(self, instrument):
        return {
            "symbol": instrument.symbol,
            "name": instrument.name,
            "exchange": instrument.exchange,
            "currency": instrument.currency,
            "price": self.price,
            "change": 0.0,
            "change_percent": 0.0,
            "volume": 1000.0,
            "source_timestamp": datetime.now(timezone.utc).isoformat(),
            "provider": "Test provider",
            "data_mode": "realtime",
            "data_status": "realtime",
        }


@contextmanager
def make_customer_client(repository):
    app = create_app(repository=repository, supported_symbols={"DEMO", "AAPL"})
    with TestClient(app) as client:
        signup = client.post(
            "/api/auth/signup",
            json={"display_name": "Paper Trader", "email": "paper@example.com", "password": "local-pass-123"},
        )
        assert signup.status_code == 201
        client.app.state.market_data_provider = StubQuoteProvider(100)
        yield client


def test_paper_endpoints_require_customer_authentication(mongo_repository):
    app = create_app(repository=mongo_repository, supported_symbols={"DEMO", "AAPL"})
    with TestClient(app) as client:
        assert client.get("/api/paper/account").status_code == 401
        assert client.get("/api/paper/orders").status_code == 401
        assert client.get("/api/paper/transactions").status_code == 401


def test_market_long_and_idempotent_close_flow_is_persisted(mongo_repository):
    with make_customer_client(mongo_repository) as client:
        opening = client.post(
            "/api/paper/orders",
            json={
                "symbol": "RELIANCE", "action": "OPEN_LONG", "order_type": "MARKET",
                "quantity": 2, "idempotency_key": "api-market-order-key-0001",
            },
        )
        assert opening.status_code == 201
        assert opening.json()["status"] == "FILLED"
        account = client.get("/api/paper/account", params={"currency": "INR"}).json()
        assert account["available_cash"] == 999_800
        assert account["total_equity"] == 1_000_000
        position_id = account["positions"][0]["position_id"]

        client.app.state.market_data_provider.price = 110
        close_body = {"quantity": 2, "idempotency_key": "api-close-order-key-0001"}
        first_close = client.post(f"/api/paper/positions/{position_id}/close", json=close_body)
        retry_close = client.post(f"/api/paper/positions/{position_id}/close", json=close_body)
        assert first_close.status_code == 200
        assert retry_close.status_code == 200
        assert first_close.json()["order_id"] == retry_close.json()["order_id"]
        assert first_close.json()["realized_pnl"] == 20
        final_account = client.get("/api/paper/account", params={"currency": "INR"}).json()
        assert final_account["positions"] == []
        assert final_account["realized_pnl"] == 20


def test_limit_order_waits_for_quote_cross_and_is_customer_scoped(mongo_repository):
    with make_customer_client(mongo_repository) as client:
        client.app.state.market_data_provider.price = 101
        result = client.post(
            "/api/paper/orders",
            json={
                "symbol": "RELIANCE", "action": "OPEN_LONG", "order_type": "LIMIT",
                "quantity": 3, "limit_price": 100, "idempotency_key": "api-limit-order-key-0001",
            },
        )
        assert result.status_code == 201
        assert result.json()["status"] == "OPEN"
        account = client.get("/api/paper/account", params={"currency": "INR"}).json()
        assert account["reserved_cash"] == 300

        client.app.state.market_data_provider.price = 99
        quote = client.get("/api/market/quote/RELIANCE")
        assert quote.status_code == 200
        orders = client.get("/api/paper/orders").json()
        filled = next(order for order in orders if order["order_id"] == result.json()["order_id"])
        assert filled["status"] == "FILLED"
        assert filled["fill_price"] == 100
        account = client.get("/api/paper/account", params={"currency": "INR"}).json()
        assert account["reserved_cash"] == 0
        assert account["positions"][0]["mark_price"] == 99


def test_market_order_is_blocked_when_provider_is_not_configured(mongo_repository):
    with make_customer_client(mongo_repository) as client:
        client.app.state.market_data_provider = None
        result = client.post(
            "/api/paper/orders",
            json={
                "symbol": "RELIANCE", "action": "OPEN_LONG", "order_type": "MARKET",
                "quantity": 1, "idempotency_key": "api-market-order-key-0002",
            },
        )
        assert result.status_code == 503
        account = client.get("/api/paper/account", params={"currency": "INR"}).json()
        assert account["available_cash"] == account["initial_balance"]


def test_watchlist_is_authenticated_customer_scoped_and_idempotent(mongo_repository):
    with make_customer_client(mongo_repository) as client:
        assert client.get("/api/watchlist").status_code == 200
        assert client.get("/api/watchlist").json()["items"] == []
        first = client.post("/api/watchlist/items", json={"symbol": "RELIANCE"})
        second = client.post("/api/watchlist/items", json={"symbol": "RELIANCE"})
        assert first.status_code == 200
        assert second.status_code == 200
        assert len(second.json()["items"]) == 1
        assert second.json()["items"][0]["exchange"] == "NSE"
        assert client.delete("/api/watchlist/items/RELIANCE").json()["items"] == []


def test_portfolio_analytics_endpoint_uses_persisted_paper_ledger(mongo_repository):
    with make_customer_client(mongo_repository) as client:
        opening = client.post("/api/paper/orders", json={
            "symbol": "RELIANCE", "action": "OPEN_LONG", "order_type": "MARKET",
            "quantity": 2, "idempotency_key": "api-analytics-order-0001",
        })
        assert opening.status_code == 201
        client.app.state.market_data_provider.price = 110
        account = client.get("/api/paper/account", params={"currency": "INR"}).json()
        position_id = account["positions"][0]["position_id"]
        close = client.post(f"/api/paper/positions/{position_id}/close", json={
            "quantity": 2, "idempotency_key": "api-analytics-close-0001",
        })
        assert close.status_code == 200
        analytics = client.get("/api/paper/analytics", params={"currency": "INR"})
        assert analytics.status_code == 200
        assert analytics.json()["trade_count"] == 2
        assert analytics.json()["account"]["realized_pnl"] == 20
        assert analytics.json()["equity_curve"]


def test_admin_paper_configuration_is_audited_and_only_changes_future_accounts(mongo_repository):
    with make_customer_client(mongo_repository) as customer_client:
        customer_id = customer_client.get("/api/auth/me").json()["user_id"]
        mongo_repository.provision_initial_admin(
            "Paper Admin", "paper-admin@example.com", hash_password("admin-pass-123")
        )
        with TestClient(customer_client.app) as admin_client:
            login = admin_client.post("/api/admin/auth/login", json={"email": "paper-admin@example.com", "password": "admin-pass-123"})
            assert login.status_code == 200
            updated = admin_client.patch("/api/admin/paper/settings", json={"inr": 2000000, "usd": 200000})
            assert updated.status_code == 200
            assert updated.json()["starting_balances"]["INR"] == 2000000
            assert mongo_repository.get_application_setting("paper_starting_balances")["INR"] == 2000000
            assert mongo_repository.admin_list_audit(action="paper.settings.update", actor_id=None, target_id=None, page=1, page_size=20)["total"] == 1
            accounts = admin_client.get("/api/admin/paper/accounts")
            assert accounts.status_code == 200
            existing = next(item for item in accounts.json()["items"] if item["user_id"] == customer_id and item["currency"] == "INR")
            assert existing["initial_balance"] == 1000000


def test_admin_market_data_status_reports_configuration_without_claiming_entitlement(mongo_repository):
    app = create_app(repository=mongo_repository, supported_symbols={"DEMO", "AAPL"})
    with TestClient(app) as client:
        assert client.get("/api/admin/market-data/status").status_code == 401
        admin_hash = hash_password("local-admin-pass-123")
        mongo_repository.provision_initial_admin("Local Admin", "admin@example.com", admin_hash)
        login = client.post("/api/admin/auth/login", json={"email": "admin@example.com", "password": "local-admin-pass-123"})
        assert login.status_code == 200
        status = client.get("/api/admin/market-data/status")
        assert status.status_code == 200
        assert status.json()["configured"] is False
        assert status.json()["entitlement_verified"] is False
        assert status.json()["websocket_streaming"] is False
