import os, importlib.util, uuid, json
from unittest.mock import patch, MagicMock

import pytest
import fakeredis
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session as SASession
from jose import jwt as jose_jwt

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"]   = "atlas-shop-test-secret"

_spec = importlib.util.spec_from_file_location(
    "order_main",
    os.path.join(os.path.dirname(__file__), "../../services/order-service/main.py")
)
order_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(order_main)

_conn = None

def _get_conn():
    global _conn
    if _conn is None:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        _conn = engine.connect()
        order_main.Base.metadata.create_all(bind=_conn)
    return _conn

class _SharedSession:
    def __call__(self):
        return SASession(bind=_get_conn())
    def __enter__(self):
        return self()
    def __exit__(self, *a):
        pass

_get_conn()
order_main.Session = _SharedSession()
order_main.rdb = fakeredis.FakeRedis(decode_responses=True)

client = TestClient(order_main.app)

JWT_SECRET  = "atlas-shop-test-secret"
ADMIN_TOKEN = jose_jwt.encode(
    {"sub": "admin-1", "username": "admin", "email": "admin@test.com", "is_admin": True},
    JWT_SECRET, algorithm="HS256",
)
USER_TOKEN = jose_jwt.encode(
    {"sub": "user-1", "username": "alice", "email": "alice@test.com", "is_admin": False},
    JWT_SECRET, algorithm="HS256",
)

def admin_headers():
    return {"Authorization": f"Bearer {ADMIN_TOKEN}"}

def fresh_user():
    return f"user_{uuid.uuid4().hex[:8]}"

def _mock_httpx(product_data=None, payment_status=200, payment_body=None):
    product_data = product_data or {
        "product_id": "prod-1", "name": "Widget", "price": 1000,
        "stock": 5, "version": 1,
    }
    payment_body = payment_body or {"payment_id": "pay-1", "status": "succeeded"}

    def _handle(url, **kwargs):
        m = MagicMock()
        url_str = str(url)
        if "/reserve" in url_str:
            m.status_code = 200
            m.json.return_value = {**product_data, "stock": product_data["stock"] - 1, "version": product_data["version"] + 1}
        elif "/products/" in url_str:
            m.status_code = 200
            m.json.return_value = product_data
        elif "/payments/" in url_str:
            m.status_code = payment_status
            m.json.return_value = payment_body
        elif "/notify/" in url_str:
            m.status_code = 202
            m.json.return_value = {"status": "delivered"}
        else:
            m.status_code = 200
            m.json.return_value = {}
        return m

    mock_client = MagicMock()
    mock_client.get  = _handle
    mock_client.post = _handle
    mock_client.__enter__ = lambda s: mock_client
    mock_client.__exit__  = MagicMock(return_value=False)
    return patch.object(order_main.httpx, "Client", return_value=mock_client)


class TestCart:

    def setup_method(self):
        self.user_id = fresh_user()

    def test_add_item_to_empty_cart(self):
        r = client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 1})
        assert r.status_code == 201
        assert len(r.json()["cart"]) == 1

    def test_add_same_item_increments_quantity(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 2})
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 3})
        r = client.get(f"/cart/{self.user_id}")
        assert r.json()["items"][0]["quantity"] == 5

    def test_add_different_items_creates_separate_entries(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-a", "quantity": 1})
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-b", "quantity": 1})
        r = client.get(f"/cart/{self.user_id}")
        assert len(r.json()["items"]) == 2

    def test_get_empty_cart_returns_empty_list(self):
        r = client.get(f"/cart/{fresh_user()}")
        assert r.json()["items"] == []

    def test_remove_specific_item(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-a", "quantity": 1})
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-b", "quantity": 1})
        client.delete(f"/cart/{self.user_id}/items/prod-a")
        ids = [i["product_id"] for i in client.get(f"/cart/{self.user_id}").json()["items"]]
        assert "prod-a" not in ids
        assert "prod-b" in ids

    def test_clear_cart_removes_all_items(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 1})
        client.delete(f"/cart/{self.user_id}")
        assert client.get(f"/cart/{self.user_id}").json()["items"] == []

    def test_remove_nonexistent_item_is_noop(self):
        r = client.delete(f"/cart/{self.user_id}/items/ghost")
        assert r.status_code == 200
        assert r.json()["cart"] == []


class TestCheckout:

    def setup_method(self):
        self.user_id = fresh_user()
        order_main.rdb.delete(f"cart:{self.user_id}")

    def test_checkout_empty_cart_returns_400(self):
        r = client.post("/orders/checkout", json={"user_id": self.user_id, "payment_token": "tok_test"})
        assert r.status_code == 400
        assert "cart is empty" in r.json()["detail"]

    def test_successful_checkout_returns_confirmed(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 1})
        with _mock_httpx():
            r = client.post("/orders/checkout", json={"user_id": self.user_id, "payment_token": "tok_test"})
        assert r.status_code == 201
        assert r.json()["status"] == "confirmed"
        assert r.json()["user_id"] == self.user_id

    def test_successful_checkout_clears_cart(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 1})
        with _mock_httpx():
            client.post("/orders/checkout", json={"user_id": self.user_id, "payment_token": "tok_test"})
        assert client.get(f"/cart/{self.user_id}").json()["items"] == []

    def test_payment_failure_returns_402(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 1})
        with _mock_httpx(payment_status=402, payment_body={"detail": "card declined"}):
            r = client.post("/orders/checkout", json={"user_id": self.user_id, "payment_token": "tok_fail"})
        assert r.status_code == 402

    def test_checkout_persists_order_to_db(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 1})
        with _mock_httpx():
            r = client.post("/orders/checkout", json={"user_id": self.user_id, "payment_token": "tok_test"})
        order_id = r.json()["order_id"]
        r2 = client.get(f"/orders/{order_id}")
        assert r2.status_code == 200
        assert r2.json()["order_id"] == order_id

    def test_checkout_stores_payment_id(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 1})
        with _mock_httpx():
            r = client.post("/orders/checkout", json={"user_id": self.user_id, "payment_token": "tok_test"})
        assert r.json()["payment_id"] == "pay-1"


class TestOrderQueries:

    def setup_method(self):
        self.user_id = fresh_user()

    def _place_order(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 1})
        with _mock_httpx():
            r = client.post("/orders/checkout", json={"user_id": self.user_id, "payment_token": "tok_test"})
        return r.json()

    def test_get_order_by_id(self):
        order = self._place_order()
        r = client.get(f"/orders/{order['order_id']}")
        assert r.status_code == 200
        assert r.json()["order_id"] == order["order_id"]

    def test_get_nonexistent_order_returns_404(self):
        assert client.get("/orders/does-not-exist").status_code == 404

    def test_get_user_orders_returns_all_orders(self):
        self._place_order()
        self._place_order()
        r = client.get(f"/orders/user/{self.user_id}")
        assert r.status_code == 200
        assert len(r.json()) == 2

    def test_get_user_orders_empty_for_new_user(self):
        r = client.get(f"/orders/user/{fresh_user()}")
        assert r.status_code == 200
        assert r.json() == []

    def test_order_contains_required_fields(self):
        order = self._place_order()
        for key in ["order_id", "user_id", "items", "total", "status", "payment_id"]:
            assert key in order


class TestAdminOrders:

    def setup_method(self):
        self.user_id = fresh_user()

    def _place_order(self):
        client.post(f"/cart/{self.user_id}/items", json={"product_id": "prod-1", "quantity": 1})
        with _mock_httpx():
            r = client.post("/orders/checkout", json={"user_id": self.user_id, "payment_token": "tok_test"})
        return r.json()

    def test_admin_list_orders_returns_all(self):
        self._place_order()
        r = client.get("/admin/orders", headers=admin_headers())
        assert r.status_code == 200
        assert len(r.json()) >= 1

    def test_admin_list_orders_requires_auth(self):
        r = client.get("/admin/orders")
        assert r.status_code in (401, 422)

    def test_admin_list_orders_forbidden_for_non_admin(self):
        r = client.get("/admin/orders", headers={"Authorization": f"Bearer {USER_TOKEN}"})
        assert r.status_code == 403

    def test_admin_update_order_status(self):
        order = self._place_order()
        r = client.patch(
            f"/admin/orders/{order['order_id']}/status",
            json={"status": "shipped", "tracking_number": "TRACK123"},
            headers=admin_headers(),
        )
        assert r.status_code == 200
        assert r.json()["status"] == "shipped"
        assert r.json()["tracking_number"] == "TRACK123"

    def test_admin_update_invalid_status_returns_400(self):
        order = self._place_order()
        r = client.patch(
            f"/admin/orders/{order['order_id']}/status",
            json={"status": "invalid_status"},
            headers=admin_headers(),
        )
        assert r.status_code == 400

    def test_admin_update_nonexistent_order_returns_404(self):
        r = client.patch(
            "/admin/orders/does-not-exist/status",
            json={"status": "shipped"},
            headers=admin_headers(),
        )
        assert r.status_code == 404

    def test_all_valid_statuses_accepted(self):
        order = self._place_order()
        for status in order_main.ORDER_STATUSES:
            r = client.patch(
                f"/admin/orders/{order['order_id']}/status",
                json={"status": status},
                headers=admin_headers(),
            )
            assert r.status_code == 200, f"Status {status} should be valid"
