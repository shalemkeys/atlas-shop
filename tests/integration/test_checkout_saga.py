"""
Integration tests — checkout saga

Tests the full order flow across user, product, payment and order services
using in-memory databases and mocked HTTP calls between services.
"""
import os, importlib.util, uuid
from unittest.mock import patch, MagicMock

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as SASession
import fakeredis

os.environ["JWT_SECRET"]   = "atlas-shop-test-secret"
os.environ["DATABASE_URL"] = "sqlite://"

from jose import jwt as jose_jwt


# ── Load each service via importlib ──────────────────────────────

def _load(name, rel_path):
    path = os.path.join(os.path.dirname(__file__), rel_path)
    spec = importlib.util.spec_from_file_location(name, path)
    mod  = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _shared_session(mod, conn):
    """Patch a module's Session to always use the given connection."""
    class _S:
        def __call__(self):
            return SASession(bind=conn)
        def __enter__(self):
            return self()
        def __exit__(self, *a):
            pass
    mod.Session = _S()


# User service
user_mod = _load("u_main", "../../services/user-service/main.py")
_u_conn  = create_engine("sqlite://", connect_args={"check_same_thread": False}).connect()
user_mod.Base.metadata.create_all(bind=_u_conn)
_shared_session(user_mod, _u_conn)
user_client = TestClient(user_mod.app)

# Product service
prod_mod = _load("p_main", "../../services/product-service/main.py")
_p_conn  = create_engine("sqlite://", connect_args={"check_same_thread": False}).connect()
prod_mod.Base.metadata.create_all(bind=_p_conn)
_shared_session(prod_mod, _p_conn)
prod_client = TestClient(prod_mod.app)

# Payment service
pay_mod  = _load("pay_main", "../../services/payment-service/main.py")
_pay_conn = create_engine("sqlite://", connect_args={"check_same_thread": False}).connect()
pay_mod.Base.metadata.create_all(bind=_pay_conn)
_shared_session(pay_mod, _pay_conn)

# Order service
order_mod = _load("o_main", "../../services/order-service/main.py")
_o_conn   = create_engine("sqlite://", connect_args={"check_same_thread": False}).connect()
order_mod.Base.metadata.create_all(bind=_o_conn)
_shared_session(order_mod, _o_conn)
order_mod.rdb = fakeredis.FakeRedis(decode_responses=True)
order_client  = TestClient(order_mod.app)

ADMIN_TOKEN = jose_jwt.encode(
    {"sub": "admin-1", "username": "admin", "email": "admin@test.com", "is_admin": True},
    "atlas-shop-test-secret", algorithm="HS256"
)


# ── Helpers ──────────────────────────────────────────────────────

def register_and_login(username=None):
    username = username or f"user_{uuid.uuid4().hex[:8]}"
    user_client.post("/users/register", json={
        "username": username, "password": "pass123",
        "email": f"{username}@test.com", "full_name": username,
    })
    r = user_client.post("/users/login", json={"username": username, "password": "pass123"})
    data = r.json()
    return data["user_id"], data["token"]


def create_product(stock=10, price=4999):
    r = prod_client.post("/admin/products", json={
        "name": f"Product {uuid.uuid4().hex[:4]}", "description": "A product",
        "price": price, "category": "electronics", "stock": stock,
    }, headers={"Authorization": f"Bearer {ADMIN_TOKEN}"})
    return r.json()


def _make_client_mock(pid, payment_status=200, payment_body=None):
    """Returns a mock httpx.Client instance that routes calls to test clients."""
    def _handle(url, **kwargs):
        m = MagicMock()
        url_str = str(url)
        if f"/products/{pid}/reserve" in url_str:
            resp = prod_client.post(f"/products/{pid}/reserve", json=kwargs.get("json", {}))
            m.status_code = resp.status_code
            m.json.return_value = resp.json()
        elif f"/products/{pid}" in url_str:
            resp = prod_client.get(f"/products/{pid}")
            m.status_code = resp.status_code
            m.json.return_value = resp.json()
        elif "payments" in url_str:
            m.status_code = payment_status
            m.json.return_value = payment_body or {"payment_id": "pay-1", "status": "succeeded"}
        else:
            m.status_code = 202
            m.json.return_value = {}
        return m

    client_mock = MagicMock()
    client_mock.get  = _handle
    client_mock.post = _handle
    client_mock.__enter__ = lambda s: client_mock
    client_mock.__exit__  = MagicMock(return_value=False)
    return client_mock


def _patch_httpx(pid, payment_status=200, payment_body=None):
    mock = _make_client_mock(pid, payment_status, payment_body)
    return patch.object(order_mod.httpx, "Client", return_value=mock)


# ── Happy path ───────────────────────────────────────────────────

class TestHappyPath:
    def setup_method(self):
        pay_mod._cb_failures = 0
        pay_mod._cb_open = False

    def test_full_checkout_flow(self):
        user_id, _ = register_and_login()
        product = create_product(stock=5)
        pid = product["product_id"]

        order_client.post(f"/cart/{user_id}/items", json={"product_id": pid, "quantity": 2})

        with _patch_httpx(pid):
            r = order_client.post("/orders/checkout", json={"user_id": user_id, "payment_token": "tok_test"})

        assert r.status_code == 201
        assert r.json()["status"] == "confirmed"
        assert r.json()["user_id"] == user_id
        assert order_client.get(f"/cart/{user_id}").json()["items"] == []

    def test_order_appears_in_user_orders(self):
        user_id, _ = register_and_login()
        product = create_product()
        pid = product["product_id"]

        order_client.post(f"/cart/{user_id}/items", json={"product_id": pid, "quantity": 1})

        with _patch_httpx(pid):
            order_client.post("/orders/checkout", json={"user_id": user_id, "payment_token": "tok_test"})

        r = order_client.get(f"/orders/user/{user_id}")
        assert r.status_code == 200
        assert len(r.json()) == 1


# ── Saga compensation ─────────────────────────────────────────────

class TestSagaCompensation:
    def setup_method(self):
        pay_mod._cb_failures = 0
        pay_mod._cb_open = False

    def test_stock_released_when_payment_fails(self):
        user_id, _ = register_and_login()
        product = create_product(stock=3)
        pid = product["product_id"]

        order_client.post(f"/cart/{user_id}/items", json={"product_id": pid, "quantity": 2})

        with _patch_httpx(pid, payment_status=402, payment_body={"detail": "card declined"}):
            r = order_client.post("/orders/checkout", json={"user_id": user_id, "payment_token": "tok_fail"})

        assert r.status_code == 402
        # Stock must be restored after compensation
        assert prod_client.get(f"/products/{pid}").json()["stock"] == 3

    def test_empty_cart_checkout_fails(self):
        user_id, _ = register_and_login()
        r = order_client.post("/orders/checkout", json={"user_id": user_id, "payment_token": "tok_test"})
        assert r.status_code == 400
        assert "cart is empty" in r.json()["detail"]


# ── Cart operations ───────────────────────────────────────────────

class TestCart:
    def setup_method(self):
        # Fresh user_id per test so cart state never bleeds between tests
        self.user_id = f"cart-{uuid.uuid4().hex[:8]}"

    def test_add_item_to_cart(self):
        r = order_client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 1})
        assert r.status_code == 201
        assert len(r.json()["cart"]) == 1

    def test_add_same_item_increments_quantity(self):
        order_client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-2", "quantity": 1})
        order_client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-2", "quantity": 2})
        r = order_client.get(f"/cart/{self.user_id}")
        assert r.json()["items"][0]["quantity"] == 3

    def test_clear_cart(self):
        order_client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-3", "quantity": 1})
        order_client.delete(f"/cart/{self.user_id}")
        assert order_client.get(f"/cart/{self.user_id}").json()["items"] == []

    def test_remove_specific_item(self):
        order_client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-a", "quantity": 1})
        order_client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-b", "quantity": 1})
        order_client.delete(f"/cart/{self.user_id}/items/prod-a")
        ids = [i["product_id"] for i in order_client.get(f"/cart/{self.user_id}").json()["items"]]
        assert "prod-a" not in ids
        assert "prod-b" in ids
