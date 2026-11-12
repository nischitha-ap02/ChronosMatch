from fastapi.testclient import TestClient

from main import app


def test_create_order_returns_timestamp():
    client = TestClient(app)

    response = client.post(
        "/orders",
        json={
            "side": "BUY",
            "price": 100.0,
            "quantity": 5,
            "symbol": "APPLE",
        },
    )

    assert response.status_code == 200
    assert isinstance(response.json()["timestamp"], (int, float))
