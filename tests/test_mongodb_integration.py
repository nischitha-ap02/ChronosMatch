import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from pymongo import MongoClient
from pymongo.uri_parser import parse_uri

from app.auth import hash_password
from app.storage import MongoRepository
from app.web import create_app


@pytest.mark.mongodb
def test_real_local_mongodb_persistence_and_restart():
    uri = os.getenv("CHRONOSMATCH_TEST_MONGODB_URI")
    if not uri:
        pytest.skip("set CHRONOSMATCH_TEST_MONGODB_URI to run the local MongoDB integration test")
    if not uri.startswith("mongodb://"):
        pytest.fail("integration tests accept a local mongodb:// URI only")
    try:
        hosts = parse_uri(uri)["nodelist"]
    except Exception as exc:
        pytest.fail(f"invalid local test MongoDB URI: {exc}")
    allowed_hosts = {"localhost", "127.0.0.1", "::1"}
    if not hosts or any(host.lower().strip("[]") not in allowed_hosts for host, _ in hosts):
        pytest.fail("integration tests must use a MongoDB server on localhost")

    database_name = f"chronosmatch_test_{uuid4().hex}"
    client = MongoClient(uri, serverSelectionTimeoutMS=1_500, tz_aware=True)
    connected = False
    try:
        client.admin.command("ping")
        connected = True
        repository = MongoRepository(uri, database_name, client=client)
        first_app = create_app(repository=repository, supported_symbols={"DEMO"})
        with TestClient(first_app) as first_client:
            signup = first_client.post(
                "/api/auth/signup",
                json={
                    "display_name": "Local Test User",
                    "email": "integration@example.com",
                    "password": "local-test-password",
                },
            )
            assert signup.status_code == 201
            ask = first_client.post(
                "/api/orders",
                json={"symbol": "DEMO", "side": "sell", "price_ticks": 100, "quantity": 4},
            )
            bid = first_client.post(
                "/api/orders",
                json={"symbol": "DEMO", "side": "buy", "price_ticks": 100, "quantity": 2},
            )
            assert ask.status_code == 201
            assert bid.status_code == 201
            assert bid.json()["trades"][0]["price_ticks"] == 100

        repository.provision_initial_admin(
            "Integration Admin", "integration-admin@example.com", hash_password("admin-test-password")
        )
        with TestClient(first_app) as first_admin_client:
            admin_login = first_admin_client.post(
                "/api/admin/auth/login",
                json={"email": "integration-admin@example.com", "password": "admin-test-password"},
            )
            assert admin_login.status_code == 200
            uploaded = first_admin_client.post(
                "/api/admin/datasets",
                files={"file": ("integration.csv", b"symbol,quantity\nDEMO,5\n", "text/csv")},
            )
            assert uploaded.status_code == 201
            imported_dataset_id = uploaded.json()["dataset_id"]
            assert first_admin_client.get("/api/admin/audit").json()["total"] == 1

        restarted_app = create_app(repository=repository, supported_symbols={"DEMO"})
        with TestClient(restarted_app) as restarted_client:
            login = restarted_client.post(
                "/api/auth/login",
                json={"email": "integration@example.com", "password": "local-test-password"},
            )
            assert login.status_code == 200
            assert restarted_client.get("/api/auth/me").status_code == 200
            resting = restarted_client.get(f"/api/orders/{ask.json()['order']['order_id']}")
            assert resting.status_code == 200
            assert resting.json()["remaining_quantity"] == 2
            assert len(restarted_client.get("/api/trades", params={"symbol": "DEMO"}).json()) == 1

        with TestClient(restarted_app) as restarted_admin_client:
            assert restarted_admin_client.post(
                "/api/admin/auth/login",
                json={"email": "integration-admin@example.com", "password": "admin-test-password"},
            ).status_code == 200
            persisted_dataset = restarted_admin_client.get(f"/api/admin/datasets/{imported_dataset_id}")
            assert persisted_dataset.status_code == 200
            assert persisted_dataset.json()["records"] == [{"symbol": "DEMO", "quantity": "5"}]
            assert restarted_admin_client.get("/api/admin/audit").json()["items"][0]["action"] == "dataset.import"

        assert repository.orders.count_documents({}) == 2
        assert repository.trades.count_documents({}) == 1
    finally:
        if connected and database_name.startswith("chronosmatch_test_"):
            client.drop_database(database_name)
        client.close()
