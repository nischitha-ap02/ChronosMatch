import pytest
from fastapi.testclient import TestClient

from app.auth import hash_password
from app.web import create_app


@pytest.fixture
def app_and_admin(mongo_repository):
    mongo_repository.provision_initial_admin(
        "Admin", "admin@example.com", hash_password("admin-pass-123"))
    application = create_app(repository=mongo_repository, supported_symbols={"DEMO"})
    with TestClient(application) as customer, TestClient(application) as admin:
        assert admin.post("/api/admin/auth/login", json={
            "email": "admin@example.com", "password": "admin-pass-123"}).status_code == 200
        yield customer, admin


def signup(client, email="cust@example.com"):
    response = client.post("/api/auth/signup", json={
        "display_name": "Cust", "email": email, "password": "long-password-1"})
    assert response.status_code == 201
    return response.json()["user_id"]


def test_new_customers_are_active_and_listed_with_status(app_and_admin):
    customer, admin = app_and_admin
    user_id = signup(customer)

    detail = admin.get(f"/api/admin/customers/{user_id}").json()
    listing = admin.get("/api/admin/customers").json()["items"]

    assert detail["status"] == "ACTIVE"
    assert listing[0]["status"] == "ACTIVE"
    assert admin.get("/api/admin/summary").json()["suspended_customers"] == 0


def test_suspend_blocks_session_login_and_orders_then_activate_restores(app_and_admin):
    customer, admin = app_and_admin
    user_id = signup(customer)
    order = {"symbol": "DEMO", "side": "buy", "price_ticks": 100, "quantity": 1}
    assert customer.post("/api/orders", json=order).status_code == 201

    assert admin.post(f"/api/admin/customers/{user_id}/suspend").json() == {
        "user_id": user_id, "status": "SUSPENDED"}

    # existing session is gone, so the customer is signed out at once
    assert customer.get("/api/auth/me").status_code == 401
    assert customer.post("/api/orders", json=order).status_code == 401
    # logging in again is refused, but only after the right password
    blocked = customer.post("/api/auth/login", json={
        "email": "cust@example.com", "password": "long-password-1"})
    assert blocked.status_code == 403
    assert "suspended" in blocked.json()["detail"]
    wrong = customer.post("/api/auth/login", json={
        "email": "cust@example.com", "password": "wrong-password-1"})
    assert wrong.status_code == 401
    assert admin.get(f"/api/admin/customers/{user_id}").json()["status"] == "SUSPENDED"
    assert admin.get("/api/admin/summary").json()["suspended_customers"] == 1

    assert admin.post(f"/api/admin/customers/{user_id}/activate").json()["status"] == "ACTIVE"
    assert customer.post("/api/auth/login", json={
        "email": "cust@example.com", "password": "long-password-1"}).status_code == 200
    assert customer.post("/api/orders", json=order).status_code == 201


def test_status_changes_are_audited_and_admin_only(app_and_admin):
    customer, admin = app_and_admin
    user_id = signup(customer)

    assert customer.post(f"/api/admin/customers/{user_id}/suspend").status_code in (401, 403)
    admin.post(f"/api/admin/customers/{user_id}/suspend")
    admin.post(f"/api/admin/customers/{user_id}/activate")

    actions = [row["action"] for row in admin.get("/api/admin/audit").json()["items"]]
    assert "customer.suspend" in actions and "customer.activate" in actions


def test_unknown_customer_and_admin_accounts_cannot_be_suspended(app_and_admin, mongo_repository):
    _customer, admin = app_and_admin
    assert admin.post("/api/admin/customers/does-not-exist/suspend").status_code == 404
    admin_id = mongo_repository.users.find_one({"role": "ADMIN"})["_id"]
    assert admin.post(f"/api/admin/customers/{admin_id}/suspend").status_code == 404
