"""
Unit tests — product-service

Covers: product CRUD, stock reservation with optimistic locking,
        concurrent reservation conflict, reviews, ratings,
        admin-only enforcement, soft delete.
"""
import os, importlib.util

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"]   = "atlas-shop-test-secret"

import pytest
from fastapi.testclient import TestClient
from jose import jwt

_spec = importlib.util.spec_from_file_location(
    "product_main",
    os.path.join(os.path.dirname(__file__), "../../services/product-service/main.py")
)
product_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(product_main)

_conn = None

def _get_conn():
    global _conn
    if _conn is None:
        from sqlalchemy import create_engine
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        _conn = engine.connect()
        product_main.Base.metadata.create_all(bind=_conn)
    return _conn

class _SharedSession:
    def __call__(self):
        from sqlalchemy.orm import Session
        return Session(bind=_get_conn())
    def __enter__(self): return self()
    def __exit__(self, *a): pass

_get_conn()
product_main.Session = _SharedSession()

client = TestClient(product_main.app)

JWT_SECRET = "atlas-shop-test-secret"


def make_token(user_id="user-1", username="alice", is_admin=False):
    return jwt.encode(
        {"sub": user_id, "username": username, "email": f"{username}@test.com", "is_admin": is_admin},
        JWT_SECRET, algorithm="HS256",
    )

def auth(token):
    return {"Authorization": f"Bearer {token}"}

ADMIN_TOKEN = make_token(is_admin=True)
USER_TOKEN  = make_token(is_admin=False)

PRODUCT = {
    "name": "Atlas Keyboard", "description": "Mechanical keyboard",
    "price": 8999, "category": "electronics", "stock": 10,
    "image_url": "https://example.com/kb.jpg",
}


def create_product(**kwargs):
    return client.post("/admin/products", json={**PRODUCT, **kwargs}, headers=auth(ADMIN_TOKEN))


# ── Admin product CRUD ────────────────────────────────────────────

class TestAdminProducts:
    def test_create_product(self):
        r = create_product()
        assert r.status_code == 201
        assert r.json()["name"] == "Atlas Keyboard"
        assert r.json()["price"] == 8999
        assert "product_id" in r.json()

    def test_create_product_forbidden_for_non_admin(self):
        r = client.post("/admin/products", json=PRODUCT, headers=auth(USER_TOKEN))
        assert r.status_code == 403

    def test_update_product(self):
        pid = create_product().json()["product_id"]
        r = client.put(f"/admin/products/{pid}",
            json={**PRODUCT, "name": "Updated Keyboard", "price": 7999},
            headers=auth(ADMIN_TOKEN))
        assert r.status_code == 200
        assert r.json()["name"] == "Updated Keyboard"
        assert r.json()["price"] == 7999

    def test_soft_delete_product(self):
        pid = create_product().json()["product_id"]
        r = client.delete(f"/admin/products/{pid}", headers=auth(ADMIN_TOKEN))
        assert r.status_code == 204
        # Should not appear in public listing
        r = client.get("/products")
        ids = [p["product_id"] for p in r.json()]
        assert pid not in ids

    def test_soft_deleted_product_returns_404(self):
        pid = create_product().json()["product_id"]
        client.delete(f"/admin/products/{pid}", headers=auth(ADMIN_TOKEN))
        r = client.get(f"/products/{pid}")
        assert r.status_code == 404


# ── Public product listing ────────────────────────────────────────

class TestProductListing:
    def setup_method(self):
        create_product(name="Keyboard", category="electronics")
        create_product(name="Mouse", category="electronics")
        create_product(name="Desk Chair", category="furniture")

    def test_list_all_products(self):
        r = client.get("/products")
        assert r.status_code == 200
        assert len(r.json()) >= 3

    def test_filter_by_category(self):
        r = client.get("/products?category=furniture")
        assert all(p["category"] == "furniture" for p in r.json())

    def test_search_by_name(self):
        r = client.get("/products?q=Keyboard")
        assert len(r.json()) >= 1
        assert any("keyboard" in p["name"].lower() or "keyboard" in p["description"].lower() for p in r.json())

    def test_get_product_by_id(self):
        pid = create_product(name="Unique Product").json()["product_id"]
        r = client.get(f"/products/{pid}")
        assert r.status_code == 200
        assert r.json()["product_id"] == pid

    def test_get_nonexistent_product(self):
        r = client.get("/products/does-not-exist")
        assert r.status_code == 404


# ── Stock reservation (optimistic locking) ───────────────────────

class TestStockReservation:
    def setup_method(self):
        self.product = create_product(stock=5).json()

    def test_reserve_stock_success(self):
        r = client.post(f"/products/{self.product['product_id']}/reserve",
            json={"delta": -2, "version": self.product["version"]})
        assert r.status_code == 200
        assert r.json()["stock"] == 3
        assert r.json()["version"] == self.product["version"] + 1

    def test_reserve_all_stock(self):
        r = client.post(f"/products/{self.product['product_id']}/reserve",
            json={"delta": -5, "version": self.product["version"]})
        assert r.status_code == 200
        assert r.json()["stock"] == 0

    def test_reserve_more_than_available_fails(self):
        r = client.post(f"/products/{self.product['product_id']}/reserve",
            json={"delta": -10, "version": self.product["version"]})
        assert r.status_code == 409
        assert "insufficient stock" in r.json()["detail"]

    def test_version_conflict_fails(self):
        """Simulates two concurrent buyers — second one gets a conflict."""
        pid = self.product["product_id"]
        version = self.product["version"]
        # First buyer reserves successfully
        client.post(f"/products/{pid}/reserve", json={"delta": -1, "version": version})
        # Second buyer uses stale version — must fail
        r = client.post(f"/products/{pid}/reserve", json={"delta": -1, "version": version})
        assert r.status_code == 409

    def test_release_stock(self):
        pid = self.product["product_id"]
        version = self.product["version"]
        r1 = client.post(f"/products/{pid}/reserve", json={"delta": -3, "version": version})
        new_version = r1.json()["version"]
        r2 = client.post(f"/products/{pid}/reserve", json={"delta": 3, "version": new_version})
        assert r2.status_code == 200
        assert r2.json()["stock"] == 5


# ── Reviews ──────────────────────────────────────────────────────

class TestReviews:
    def setup_method(self):
        self.pid = create_product().json()["product_id"]

    def test_add_review(self):
        r = client.post(f"/products/{self.pid}/reviews",
            json={"rating": 5, "title": "Great!", "body": "Love it.", "username": "alice"},
            headers=auth(USER_TOKEN))
        assert r.status_code == 201

    def test_get_reviews(self):
        client.post(f"/products/{self.pid}/reviews",
            json={"rating": 4, "title": "Good", "body": "Nice product.", "username": "alice"},
            headers=auth(USER_TOKEN))
        r = client.get(f"/products/{self.pid}/reviews")
        assert r.status_code == 200
        assert len(r.json()) == 1
        assert r.json()[0]["rating"] == 4

    def test_rating_updates_product_avg(self):
        client.post(f"/products/{self.pid}/reviews",
            json={"rating": 4, "username": "alice"}, headers=auth(USER_TOKEN))
        token2 = make_token(user_id="user-2", username="bob")
        client.post(f"/products/{self.pid}/reviews",
            json={"rating": 2, "username": "bob"}, headers=auth(token2))
        r = client.get(f"/products/{self.pid}")
        assert r.json()["avg_rating"] == 3.0
        assert r.json()["review_count"] == 2

    def test_invalid_rating_rejected(self):
        r = client.post(f"/products/{self.pid}/reviews",
            json={"rating": 6, "username": "alice"}, headers=auth(USER_TOKEN))
        assert r.status_code == 400

    def test_one_review_per_user_updates_existing(self):
        client.post(f"/products/{self.pid}/reviews",
            json={"rating": 3, "username": "alice"}, headers=auth(USER_TOKEN))
        client.post(f"/products/{self.pid}/reviews",
            json={"rating": 5, "username": "alice"}, headers=auth(USER_TOKEN))
        r = client.get(f"/products/{self.pid}/reviews")
        assert len(r.json()) == 1
        assert r.json()[0]["rating"] == 5

    def test_review_requires_auth(self):
        r = client.post(f"/products/{self.pid}/reviews", json={"rating": 5, "username": "anon"})
        assert r.status_code == 401
