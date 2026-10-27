import pytest
from fastapi.testclient import TestClient
from pymongo.errors import AutoReconnect

from app.auth import SESSION_COOKIE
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
    assert "httponly" in signup.headers["set-cookie"].lower()
    assert anonymous_client.get("/api/auth/me").json()["user_id"] == signup.json()["user_id"]
    stored_user = mongo_repository.users.find_one({"email": "ada@example.com"})
    assert stored_user is not None
    assert stored_user["password_hash"] != "long-password-1"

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


def test_demo_reset_and_confirmation_guard(client):
    assert client.post("/api/demo", json={"confirmation": "wrong"}).status_code == 400
    demo = client.post("/api/demo", json={"confirmation": "LOAD DEMO"})
    assert demo.status_code == 200
    assert len(demo.json()["submitted_order_ids"]) == 3
    assert len(demo.json()["new_trade_ids"]) == 2
    assert len(client.get("/api/trades", params={"symbol": "DEMO"}).json()) == 2

    assert client.post("/api/reset", json={"confirmation": "wrong"}).status_code == 400
    reset = client.post("/api/reset", json={"confirmation": "RESET"})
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
