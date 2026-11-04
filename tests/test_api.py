import hashlib
import secrets
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from pymongo.errors import AutoReconnect

from app.auth import (
    ADMIN_SESSION_COOKIE,
    SESSION_COOKIE,
    hash_password,
    hash_session_token,
    verify_password,
)
from app.storage import InitialAdminAlreadyProvisioned
from app.web import create_app


@pytest.fixture
def anonymous_client(mongo_repository):
    application = create_app(repository=mongo_repository, supported_symbols={"DEMO", "AAPL"})
    with TestClient(application) as test_client:
        yield test_client


@pytest.fixture
def client(anonymous_client):
    signup = anonymous_client.post(
        "/api/auth/signup",
        json={"display_name": "Test User", "email": "test@example.com", "password": "local-pass-123"},
    )
    assert signup.status_code == 201
    return anonymous_client


def test_json_api_health_and_interactive_docs_are_available(client):
    root = client.get("/")
    health = client.get("/api/health")
    docs = client.get("/docs")

    assert root.status_code == 200
    assert root.json()["name"] == "ChronosMatch API"
    assert health.status_code == 200
    assert health.json()["connected"] is True
    assert health.json()["supported_symbols"] == ["AAPL", "DEMO"]
    assert docs.status_code == 200
    assert client.get("/static/styles.css").status_code == 404


def test_signup_login_logout_and_duplicate_email_validation(anonymous_client, mongo_repository):
    signup = anonymous_client.post(
        "/api/auth/signup",
        json={"display_name": "  Ada User  ", "email": " ADA@example.com ", "password": "long-password-1"},
    )
    assert signup.status_code == 201
    assert signup.json()["display_name"] == "Ada User"
    assert signup.json()["email"] == "ada@example.com"
    signup_cookie = signup.headers["set-cookie"].lower()
    assert "httponly" in signup_cookie
    assert "samesite=lax" in signup_cookie
    assert SESSION_COOKIE in signup_cookie
    assert signup.json()["role"] == "CUSTOMER"
    assert "password_hash" not in signup.json()
    assert anonymous_client.get("/api/auth/me").json()["user_id"] == signup.json()["user_id"]
    stored_user = mongo_repository.users.find_one({"email": "ada@example.com"})
    assert stored_user is not None
    assert stored_user["password_hash"] != "long-password-1"
    assert stored_user["password_hash"].startswith("$argon2id$")

    duplicate = anonymous_client.post(
        "/api/auth/signup",
        json={"display_name": "Another User", "email": "ada@example.com", "password": "long-password-2"},
    )
    assert duplicate.status_code == 409

    assert anonymous_client.post("/api/auth/logout").status_code == 200
    assert anonymous_client.get("/api/auth/me").status_code == 401
    wrong_password = anonymous_client.post(
        "/api/auth/login", json={"email": "ada@example.com", "password": "wrong-password"}
    )
    assert wrong_password.status_code == 401
    assert anonymous_client.get("/api/auth/me").status_code == 401
    login = anonymous_client.post(
        "/api/auth/login", json={"email": " ADA@example.com ", "password": "long-password-1"}
    )
    assert login.status_code == 200
    assert anonymous_client.get("/api/auth/me").status_code == 200


def test_simulator_data_requires_a_signed_in_user(anonymous_client):
    assert anonymous_client.get("/api/orders").status_code == 401
    assert anonymous_client.get("/api/my/orders").status_code == 401
    assert anonymous_client.get("/api/my/trades").status_code == 401
    assert anonymous_client.get("/api/my/summary").status_code == 401
    assert anonymous_client.get("/api/book/DEMO").status_code == 401
    assert anonymous_client.post(
        "/api/orders",
        json={"symbol": "DEMO", "side": "buy", "price_ticks": 100, "quantity": 1},
    ).status_code == 401


def test_signup_rejects_short_password_and_invalid_email(anonymous_client):
    short_password = anonymous_client.post(
        "/api/auth/signup",
        json={"display_name": "Test User", "email": "test@example.com", "password": "short"},
    )
    invalid_email = anonymous_client.post(
        "/api/auth/signup",
        json={"display_name": "Test User", "email": "not-an-email", "password": "long-password-1"},
    )

    assert short_password.status_code == 422
    assert '"input":"short"' not in short_password.text
    assert invalid_email.status_code == 422


def test_orders_metrics_book_trades_and_cancellation_are_real_api_state(client):
    ask = client.post(
        "/api/orders",
        json={"symbol": "DEMO", "side": "sell", "price_ticks": 100, "quantity": 5},
    )
    bid = client.post(
        "/api/orders",
        json={"symbol": "DEMO", "side": "buy", "price_ticks": 101, "quantity": 2},
    )

    assert ask.status_code == 201
    assert bid.status_code == 201
    assert bid.json()["order"]["status"] == "filled"
    assert bid.json()["trades"][0]["price_ticks"] == 100
    assert bid.json()["trades"][0]["timestamp"]

    maker_id = ask.json()["order"]["order_id"]
    open_orders = client.get("/api/orders", params={"symbol": "DEMO"}).json()
    assert len(open_orders) == 1
    assert open_orders[0]["order_id"] == maker_id
    assert open_orders[0]["remaining_quantity"] == 3
    assert client.get("/api/book/DEMO").json()["asks"][0]["total_quantity"] == 3
    metrics = client.get("/api/metrics", params={"symbol": "DEMO"}).json()
    assert metrics["submitted_orders"] == 2
    assert metrics["executed_trade_count"] == 1
    assert metrics["total_traded_quantity"] == 2
    trade = client.get("/api/trades", params={"symbol": "DEMO"}).json()[0]
    assert trade["maker_order_id"] == maker_id

    canceled = client.delete(f"/api/orders/{maker_id}")
    assert canceled.status_code == 200
    assert canceled.json()["canceled"] is True
    assert canceled.json()["order"]["remaining_quantity"] == 3
    assert client.delete(f"/api/orders/{maker_id}").status_code == 409
    assert client.delete("/api/orders/missing").status_code == 404


def test_api_rejects_invalid_and_unsupported_order_requests(client):
    invalid = client.post(
        "/api/orders",
        json={"symbol": "DEMO", "side": "buy", "price_ticks": 0, "quantity": 1},
    )
    floating_price = client.post(
        "/api/orders",
        json={"symbol": "DEMO", "side": "buy", "price_ticks": 10.5, "quantity": 1},
    )
    unsupported = client.post(
        "/api/orders",
        json={"symbol": "OTHER", "side": "buy", "price_ticks": 100, "quantity": 1},
    )

    assert invalid.status_code == 422
    assert floating_price.status_code == 422
    assert unsupported.status_code == 422
    assert client.get("/api/orders").json() == []


def test_demo_reset_and_confirmation_guard(client, mongo_repository):
    assert client.post("/api/demo", json={"confirmation": "wrong"}).status_code == 400
    demo = client.post("/api/demo", json={"confirmation": "LOAD DEMO"})
    assert demo.status_code == 200
    assert len(demo.json()["submitted_order_ids"]) == 3
    assert len(demo.json()["new_trade_ids"]) == 2
    assert len(client.get("/api/trades", params={"symbol": "DEMO"}).json()) == 2

    assert client.post("/api/reset", json={"confirmation": "RESET"}).status_code == 401
    mongo_repository.provision_initial_admin(
        "Reset Admin", "reset-admin@example.com", hash_password("admin-pass-123")
    )
    with TestClient(client.app) as admin_client:
        assert admin_client.post(
            "/api/admin/auth/login",
            json={"email": "reset-admin@example.com", "password": "admin-pass-123"},
        ).status_code == 200
        assert admin_client.post("/api/reset", json={"confirmation": "wrong"}).status_code == 400
        reset = admin_client.post("/api/reset", json={"confirmation": "RESET"})
        assert reset.status_code == 200
    assert client.get("/api/orders").json() == []
    assert client.get("/api/trades").json() == []


def test_benchmark_endpoint_persists_actual_small_run(client):
    result = client.post(
        "/api/benchmarks", json={"order_count": 10, "parser_iterations": 20}
    )

    assert result.status_code == 200
    assert result.json()["results"]["matching_engine"]["processed_orders"] == 10
    assert result.json()["results"]["synthetic"] is True
    latest = client.get("/api/benchmarks/latest")
    assert latest.status_code == 200
    assert latest.json()["run_id"] == result.json()["run_id"]


def test_binary_endpoint_parses_and_executes_then_cancels(client):
    from app.binary import encode_cancel, encode_new_order
    from app.order import NewOrder, Side

    encoded = encode_new_order(NewOrder("BIN-1", Side.SELL, 100, 2, "DEMO"))
    submitted = client.post("/api/binary/messages", content=encoded)
    assert submitted.status_code == 200
    assert submitted.json()["message_type"] == "new_order"
    assert submitted.json()["submit_result"]["order"]["order_id"] == "BIN-1"

    canceled = client.post(
        "/api/binary/messages", content=encode_cancel("DEMO", "BIN-1")
    )
    assert canceled.status_code == 200
    assert canceled.json()["cancel_result"]["canceled"] is True
    assert client.post("/api/binary/messages", content=b"short").status_code == 400


def test_database_write_failure_returns_503_and_keeps_engine_unchanged(client, mongo_repository, monkeypatch):
    def fail_write(*_args, **_kwargs):
        raise AutoReconnect("database is unreachable")

    monkeypatch.setattr(mongo_repository, "save_changes", fail_write)
    response = client.post(
        "/api/orders",
        json={"symbol": "DEMO", "side": "buy", "price_ticks": 100, "quantity": 1},
    )

    assert response.status_code == 503
    assert client.get("/api/orders").json() == []



def test_customer_history_is_private_and_tracks_both_trade_participants(client):
    first_user_id = client.get("/api/auth/me").json()["user_id"]
    first_order = client.post(
        "/api/orders",
        json={"symbol": "DEMO", "side": "sell", "price_ticks": 100, "quantity": 4},
    ).json()["order"]
    assert client.get("/api/orders/" + first_order["order_id"]).status_code == 200

    with TestClient(client.app) as second_client:
        second_signup = second_client.post(
            "/api/auth/signup",
            json={"display_name": "Second User", "email": "second@example.com", "password": "second-pass-123"},
        )
        assert second_signup.status_code == 201
        assert second_signup.json()["user_id"] != first_user_id

        second_order = second_client.post(
            "/api/orders",
            json={"symbol": "DEMO", "side": "sell", "price_ticks": 110, "quantity": 1},
        ).json()["order"]
        assert second_order["order_id"] != first_order["order_id"]

        visible_to_second = second_client.get("/api/my/orders", params={"symbol": "DEMO"}).json()
        assert [order["order_id"] for order in visible_to_second] == [second_order["order_id"]]
        assert second_client.get("/api/orders/" + first_order["order_id"]).status_code == 404
        assert second_client.delete("/api/orders/" + first_order["order_id"]).status_code == 404
        assert second_client.get("/api/my/trades").json() == []

        rejected_spoof = second_client.post(
            "/api/orders",
            json={
                "symbol": "DEMO",
                "side": "buy",
                "price_ticks": 90,
                "quantity": 1,
                "owner_id": first_user_id,
            },
        )
        assert rejected_spoof.status_code == 422

        crossing_order = second_client.post(
            "/api/orders",
            json={"symbol": "DEMO", "side": "buy", "price_ticks": 100, "quantity": 2},
        ).json()
        assert crossing_order["order"]["status"] == "filled"
        assert len(crossing_order["trades"]) == 1

        second_trades = second_client.get("/api/my/trades", params={"symbol": "DEMO"}).json()
        assert len(second_trades) == 1
        assert second_trades[0]["quantity"] == 2

        second_summary = second_client.get("/api/my/summary").json()
        assert second_summary["order_count"] == 2
        assert second_summary["filled_orders"] == 1
        assert second_summary["trade_count"] == 1

    first_orders = client.get("/api/my/orders", params={"symbol": "DEMO"}).json()
    assert [order["order_id"] for order in first_orders] == [first_order["order_id"]]
    assert first_orders[0]["status"] == "partially_filled"
    first_trades = client.get("/api/my/trades", params={"symbol": "DEMO"}).json()
    assert len(first_trades) == 1
    assert first_trades[0]["trade_id"] == second_trades[0]["trade_id"]
    assert client.get("/api/my/summary").json() == {
        "order_count": 1,
        "open_orders": 0,
        "partially_filled_orders": 1,
        "filled_orders": 0,
        "canceled_orders": 0,
        "trade_count": 1,
        "total_traded_quantity": 2,
    }

def test_customer_profile_update_is_safe_and_email_change_reauthenticates(
    client, mongo_repository
):
    identity = client.get("/api/auth/me").json()
    assert identity["role"] == "CUSTOMER"

    role_tamper = client.patch(
        "/api/auth/me",
        json={
            "display_name": "Updated Customer",
            "role": "ADMIN",
            "user_id": "other-customer",
        },
    )
    assert role_tamper.status_code == 422

    name_update = client.patch("/api/auth/me", json={"display_name": "Updated Customer"})
    assert name_update.status_code == 200
    assert name_update.json()["display_name"] == "Updated Customer"
    assert name_update.json()["role"] == "CUSTOMER"
    assert "password_hash" not in name_update.json()

    no_reauth = client.patch(
        "/api/auth/me",
        json={"email": "updated@example.com"},
    )
    assert no_reauth.status_code == 422
    wrong_reauth = client.patch(
        "/api/auth/me",
        json={"email": "updated@example.com", "current_password": "wrong-password"},
    )
    assert wrong_reauth.status_code == 401

    mongo_repository.create_user(
        "Other Customer", "taken@example.com", hash_password("other-pass-123")
    )
    duplicate_email = client.patch(
        "/api/auth/me",
        json={"email": "taken@example.com", "current_password": "local-pass-123"},
    )
    assert duplicate_email.status_code == 409

    email_update = client.patch(
        "/api/auth/me",
        json={
            "display_name": "  Updated Customer  ",
            "email": " Updated@Example.com ",
            "current_password": "local-pass-123",
        },
    )
    assert email_update.status_code == 200
    assert email_update.json()["display_name"] == "Updated Customer"
    assert email_update.json()["email"] == "updated@example.com"
    assert email_update.json()["role"] == "CUSTOMER"
    assert client.get("/api/auth/me").json()["email"] == "updated@example.com"


def test_customer_registration_cannot_choose_admin_role(anonymous_client, mongo_repository):
    response = anonymous_client.post(
        "/api/auth/signup",
        json={
            "display_name": "Role Test",
            "email": "role-test@example.com",
            "password": "local-pass-123",
            "role": "ADMIN",
        },
    )
    assert response.status_code == 422
    assert mongo_repository.users.find_one({"email": "role-test@example.com"}) is None


def test_admin_login_provisioning_protected_routes_and_logout(
    client, mongo_repository
):
    assert client.get("/api/admin/auth/me").status_code == 401
    assert client.get("/api/admin/summary").status_code == 401
    assert client.post(
        "/api/admin/auth/login",
        json={"email": "test@example.com", "password": "local-pass-123"},
    ).status_code == 401
    assert client.get("/api/auth/me").json()["role"] == "CUSTOMER"

    admin = mongo_repository.provision_initial_admin(
        "Local Admin",
        "admin@example.com",
        hash_password("admin-pass-123"),
    )
    assert admin["role"] == "ADMIN"
    stored_admin = mongo_repository.get_user_by_email("admin@example.com")
    assert stored_admin["role"] == "ADMIN"
    assert stored_admin["password_hash"].startswith("$argon2id$")
    with pytest.raises(InitialAdminAlreadyProvisioned):
        mongo_repository.provision_initial_admin(
            "Second Admin",
            "second-admin@example.com",
            hash_password("another-admin-pass"),
        )

    with TestClient(client.app) as admin_client:
        assert admin_client.get("/api/admin/summary").status_code == 401
        bad_login = admin_client.post(
            "/api/admin/auth/login",
            json={"email": "admin@example.com", "password": "wrong-password"},
        )
        assert bad_login.status_code == 401
        login = admin_client.post(
            "/api/admin/auth/login",
            json={"email": "admin@example.com", "password": "admin-pass-123"},
        )
        assert login.status_code == 200
        assert login.json()["role"] == "ADMIN"
        cookie_header = login.headers["set-cookie"].lower()
        assert ADMIN_SESSION_COOKIE in cookie_header
        assert "httponly" in cookie_header
        assert "samesite=lax" in cookie_header
        assert "secure" not in cookie_header
        assert admin_client.get("/api/admin/auth/me").json()["role"] == "ADMIN"
        overview = admin_client.get("/api/admin/summary")
        assert overview.status_code == 200
        assert overview.json()["admin_accounts"] == 1
        assert overview.json()["customer_accounts"] == 1
        assert admin_client.get("/api/auth/me").status_code == 401
        assert "max-age=28800" in cookie_header

        assert admin_client.post("/api/admin/auth/logout").status_code == 200
        assert admin_client.get("/api/admin/auth/me").status_code == 401
        relogin = admin_client.post(
            "/api/admin/auth/login",
            json={"email": "admin@example.com", "password": "admin-pass-123"},
        )
        assert relogin.status_code == 200
        expired_token = admin_client.cookies.get(ADMIN_SESSION_COOKIE)
        assert expired_token is not None
        mongo_repository.sessions.update_one(
            {"_id": hash_session_token(expired_token)},
            {"$set": {"expires_at": datetime.now(timezone.utc) - timedelta(seconds=1)}},
        )
        assert admin_client.get("/api/admin/auth/me").status_code == 401
        assert admin_client.post("/api/admin/auth/logout").status_code == 200
        assert admin_client.get("/api/admin/auth/me").status_code == 401


def test_legacy_scrypt_password_is_upgraded_on_successful_login(
    anonymous_client, mongo_repository
):
    password = "legacy-password-123"
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(
        password.encode("utf-8"),
        salt=salt,
        n=1 << 14,
        r=8,
        p=1,
        dklen=64,
        maxmem=64 * 1024 * 1024,
    )
    legacy_hash = "scrypt$" + str(1 << 14) + "$8$1$" + salt.hex() + "$" + digest.hex()
    mongo_repository.create_user("Legacy User", "legacy@example.com", legacy_hash)

    response = anonymous_client.post(
        "/api/auth/login",
        json={"email": "legacy@example.com", "password": password},
    )
    assert response.status_code == 200
    assert response.json()["role"] == "CUSTOMER"
    upgraded = mongo_repository.get_user_by_email("legacy@example.com")["password_hash"]
    assert upgraded.startswith("$argon2id$")
    assert verify_password(password, upgraded)


def test_admin_workspace_endpoints_require_admin_role(anonymous_client, client):
    endpoints = [
        ("GET", "/api/admin/summary", None),
        ("GET", "/api/admin/customers", None),
        ("GET", "/api/admin/customers/not-a-customer", None),
        ("GET", "/api/admin/orders", None),
        ("GET", "/api/admin/orders/not-an-order", None),
        ("POST", "/api/admin/orders/not-an-order/cancel", {"confirmation": "CANCEL not-an-order"}),
        ("GET", "/api/admin/trades", None),
        ("GET", "/api/admin/trades/not-a-trade", None),
        ("GET", "/api/admin/analytics", None),
        ("GET", "/api/admin/audit", None),
        ("GET", "/api/admin/datasets", None),
        ("GET", "/api/admin/datasets/not-a-dataset", None),
        ("POST", "/api/admin/datasets", None),
        ("GET", "/api/admin/settings", None),
        ("POST", "/api/reset", {"confirmation": "RESET"}),
    ]
    for method, path, body in endpoints:
        if path == "/api/admin/datasets":
            response = anonymous_client.post(path, files={"file": ("sample.csv", b"a\nb\n", "text/csv")})
        else:
            response = anonymous_client.request(method, path, json=body) if body is not None else anonymous_client.request(method, path)
        assert response.status_code == 401, (method, path, response.text)
    assert client.get("/api/admin/summary").status_code == 401


def test_admin_records_filters_details_analytics_cancellation_and_audit(client, mongo_repository):
    customer_id = client.get("/api/auth/me").json()["user_id"]
    ask = client.post(
        "/api/orders",
        json={"symbol": "DEMO", "side": "sell", "price_ticks": 100, "quantity": 3},
    ).json()["order"]
    fill = client.post(
        "/api/orders",
        json={"symbol": "DEMO", "side": "buy", "price_ticks": 100, "quantity": 1},
    ).json()
    assert len(fill["trades"]) == 1
    active = client.post(
        "/api/orders",
        json={"symbol": "AAPL", "side": "buy", "price_ticks": 42, "quantity": 4},
    ).json()["order"]
    mongo_repository.provision_initial_admin(
        "Admin User", "admin-workspace@example.com", hash_password("admin-pass-123")
    )

    with TestClient(client.app) as admin_client:
        assert admin_client.post(
            "/api/admin/auth/login",
            json={"email": "admin-workspace@example.com", "password": "admin-pass-123"},
        ).status_code == 200
        summary = admin_client.get("/api/admin/summary")
        assert summary.status_code == 200
        assert summary.json()["customer_accounts"] == 1
        assert summary.json()["total_orders"] == 3
        assert summary.json()["total_trades"] == 1
        assert summary.json()["database_connected"] is True
        assert summary.json()["supported_symbols"] == ["AAPL", "DEMO"]

        customers = admin_client.get("/api/admin/customers", params={"search": "test@EXAMPLE", "page_size": 1})
        assert customers.status_code == 200
        assert customers.json()["total"] == 1
        customer = customers.json()["items"][0]
        assert customer["user_id"] == customer_id
        assert "password_hash" not in customer
        assert customer["order_count"] == 3
        assert customer["trade_count"] == 1
        trading_customers = admin_client.get("/api/admin/customers", params={"activity": "trades"})
        assert trading_customers.json()["total"] == 1
        customer_detail = admin_client.get(f"/api/admin/customers/{customer_id}")
        assert customer_detail.json()["activity"] == {"order_count": 3, "trade_count": 1, "active_orders": 2}

        orders = admin_client.get(
            "/api/admin/orders",
            params={"symbol": "AAPL", "side": "buy", "status": "open", "customer_id": customer_id},
        )
        assert orders.status_code == 200
        assert orders.json()["total"] == 1
        assert orders.json()["items"][0]["order_id"] == active["order_id"]
        second_page = admin_client.get("/api/admin/orders", params={"page": 2, "page_size": 1})
        assert second_page.json()["total"] == 3
        assert second_page.json()["page"] == 2
        assert len(second_page.json()["items"]) == 1
        outside_date_range = admin_client.get(
            "/api/admin/orders", params={"date_from": "2000-01-01T00:00:00Z", "date_to": "2000-01-02T00:00:00Z"}
        )
        assert outside_date_range.json()["total"] == 0
        reversed_date_range = admin_client.get(
            "/api/admin/orders", params={"date_from": "2026-01-02T00:00:00Z", "date_to": "2026-01-01T00:00:00Z"}
        )
        assert reversed_date_range.status_code == 422
        order_detail = admin_client.get(f"/api/admin/orders/{ask['order_id']}")
        assert order_detail.status_code == 200
        assert len(order_detail.json()["fills"]) == 1
        assert order_detail.json()["fills"][0]["trade_id"] == fill["trades"][0]["trade_id"]

        trades = admin_client.get("/api/admin/trades", params={"symbol": "DEMO", "customer_id": customer_id})
        assert trades.status_code == 200
        assert trades.json()["total"] == 1
        trade_id = trades.json()["items"][0]["trade_id"]
        assert admin_client.get(f"/api/admin/trades/{trade_id}").json()["quantity"] == 1
        analytics = admin_client.get("/api/admin/analytics").json()
        assert analytics["orders_by_status"]["filled"] == 1
        assert analytics["orders_by_status"]["open"] == 1
        assert analytics["trades_by_symbol"]["DEMO"] == {"trade_count": 1, "traded_quantity": 1}
        assert admin_client.get("/api/admin/settings").json()["account_state_controls"] is False

        bad_confirmation = admin_client.post(
            f"/api/admin/orders/{active['order_id']}/cancel", json={"confirmation": "yes"}
        )
        assert bad_confirmation.status_code == 400
        canceled = admin_client.post(
            f"/api/admin/orders/{active['order_id']}/cancel",
            json={"confirmation": f"CANCEL {active['order_id']}"},
        )
        assert canceled.status_code == 200
        assert canceled.json()["order"]["status"] == "canceled"
        assert admin_client.get("/api/admin/audit").json()["items"][0]["action"] == "order.cancel"


def test_admin_dataset_upload_validation_preview_confirmation_and_delete(client, mongo_repository):
    mongo_repository.provision_initial_admin(
        "Dataset Admin", "dataset-admin@example.com", hash_password("admin-pass-123")
    )
    with TestClient(client.app) as admin_client:
        assert admin_client.post(
            "/api/admin/auth/login",
            json={"email": "dataset-admin@example.com", "password": "admin-pass-123"},
        ).status_code == 200

        bad_extension = admin_client.post(
            "/api/admin/datasets", files={"file": ("run.exe", b"not code", "application/octet-stream")}
        )
        assert bad_extension.status_code == 422
        bad_csv = admin_client.post(
            "/api/admin/datasets", files={"file": ("broken.csv", b"symbol,qty\nDEMO\n", "text/csv")}
        )
        assert bad_csv.status_code == 422
        nested_json = admin_client.post(
            "/api/admin/datasets",
            files={"file": ("nested.json", b'[{"row":{"cmd":"unsafe"}}]', "application/json")},
        )
        assert nested_json.status_code == 422
        too_large = admin_client.post(
            "/api/admin/datasets",
            files={"file": ("large.csv", b"a\n" + b"x" * 1_048_576, "text/csv")},
        )
        assert too_large.status_code == 413
        too_many_records = admin_client.post(
            "/api/admin/datasets",
            files={"file": ("many.csv", b"value\n" + b"x\n" * 5_001, "text/csv")},
        )
        assert too_many_records.status_code == 422

        imported = admin_client.post(
            "/api/admin/datasets",
            files={"file": ("daily.csv", b"symbol,quantity\nDEMO,3\nAAPL,2\n", "text/csv")},
        )
        assert imported.status_code == 201
        dataset = imported.json()
        assert dataset["record_count"] == 2
        assert dataset["fields"] == ["symbol", "quantity"]
        assert "records" not in dataset
        preview = admin_client.get(f"/api/admin/datasets/{dataset['dataset_id']}")
        assert preview.status_code == 200
        assert preview.json()["records"] == [{"symbol": "DEMO", "quantity": "3"}, {"symbol": "AAPL", "quantity": "2"}]
        assert admin_client.get("/api/admin/audit").json()["items"][0]["action"] == "dataset.import"

        json_import = admin_client.post(
            "/api/admin/datasets",
            files={"file": ("small.json", b'[{"symbol":"DEMO","quantity":7}]', "application/json")},
        )
        assert json_import.status_code == 201
        json_preview = admin_client.get(f"/api/admin/datasets/{json_import.json()['dataset_id']}").json()
        assert json_preview["records"] == [{"symbol": "DEMO", "quantity": 7}]

        wrong_confirmation = admin_client.request(
            "DELETE",
            f"/api/admin/datasets/{dataset['dataset_id']}", json={"confirmation": "delete"}
        )
        assert wrong_confirmation.status_code == 400
        deleted = admin_client.request(
            "DELETE",
            f"/api/admin/datasets/{dataset['dataset_id']}",
            json={"confirmation": f"DELETE DATASET {dataset['dataset_id']}"},
        )
        assert deleted.status_code == 200
        assert admin_client.get(f"/api/admin/datasets/{dataset['dataset_id']}").status_code == 404
        audit = admin_client.get("/api/admin/audit").json()
        assert audit["total"] == 3
        assert {row["action"] for row in audit["items"]} == {"dataset.delete", "dataset.import"}
