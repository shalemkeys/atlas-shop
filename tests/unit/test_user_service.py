"""
Unit tests — user-service
"""
import os, importlib.util

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["JWT_SECRET"]   = "atlas-shop-test-secret"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

_spec = importlib.util.spec_from_file_location(
    "user_main",
    os.path.join(os.path.dirname(__file__), "../../services/user-service/main.py")
)
user_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(user_main)

# Use a single shared in-memory connection so all sessions see the same data
_conn = None

def _get_conn():
    global _conn
    if _conn is None:
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        _conn = engine.connect()
        user_main.Base.metadata.create_all(bind=_conn)
    return _conn

class _SharedSession:
    """Session factory that always uses the same connection."""
    def __call__(self):
        from sqlalchemy.orm import Session
        return Session(bind=_get_conn())
    def __enter__(self):
        return self()
    def __exit__(self, *a): pass

# Patch the module's Session to use our shared connection
_get_conn()  # ensure tables created
user_main.Session = _SharedSession()

client = TestClient(user_main.app)


def register(username="alice", password="pass123", email=None):
    return client.post("/users/register", json={
        "username": username, "password": password,
        "email": email or f"{username}@test.com",
        "full_name": username.capitalize(),
    })

def login(username="alice", password="pass123"):
    return client.post("/users/login", json={"username": username, "password": password})

def auth(token):
    return {"Authorization": f"Bearer {token}"}


class TestRegistration:
    def test_register_success(self):
        r = register("bob")
        assert r.status_code == 201
        assert r.json()["username"] == "bob"

    def test_register_duplicate_username(self):
        register("carol")
        r = register("carol")
        assert r.status_code == 400
        assert "username already taken" in r.json()["detail"]

    def test_register_duplicate_email(self):
        register("dave", email="dave@test.com")
        r = client.post("/users/register", json={
            "username": "dave2", "password": "pass123",
            "email": "dave@test.com", "full_name": "Dave",
        })
        assert r.status_code == 400
        assert "email already registered" in r.json()["detail"]

    def test_register_returns_no_password_hash(self):
        r = register("eve")
        assert "password_hash" not in r.json()


class TestLogin:
    def setup_method(self):
        import uuid
        self.username = f"frank_{uuid.uuid4().hex[:6]}"
        register(self.username)

    def test_login_success(self):
        r = login(self.username)
        assert r.status_code == 200
        assert "token" in r.json()
        assert r.json()["username"] == self.username

    def test_login_wrong_password(self):
        r = client.post("/users/login", json={"username": self.username, "password": "wrong"})
        assert r.status_code == 401

    def test_login_unknown_user(self):
        r = client.post("/users/login", json={"username": "nobody_xyz", "password": "pass123"})
        assert r.status_code == 401

    def test_login_token_is_valid_jwt(self):
        from jose import jwt as jose_jwt
        token = login(self.username).json()["token"]
        claims = jose_jwt.decode(token, "atlas-shop-test-secret", algorithms=["HS256"])
        assert claims["username"] == self.username
        assert "sub" in claims


class TestTokenValidation:
    def setup_method(self):
        import uuid
        self.username = f"grace_{uuid.uuid4().hex[:6]}"
        register(self.username)

    def test_validate_valid_token(self):
        token = login(self.username).json()["token"]
        r = client.get(f"/users/validate/{token}")
        assert r.status_code == 200
        assert r.json()["valid"] is True

    def test_validate_invalid_token(self):
        r = client.get("/users/validate/not-a-real-token")
        assert r.status_code == 401


class TestProfile:
    def setup_method(self):
        # Use unique username per test run to avoid shared DB conflicts
        import uuid
        self.username = f"henry_{uuid.uuid4().hex[:6]}"
        register(self.username)
        resp = login(self.username)
        self.user_id = resp.json()["user_id"]
        self.token   = resp.json()["token"]

    def test_get_profile(self):
        r = client.get(f"/users/{self.user_id}")
        assert r.status_code == 200
        assert r.json()["username"] == self.username

    def test_get_nonexistent_user(self):
        r = client.get("/users/does-not-exist")
        assert r.status_code == 404

    def test_update_profile(self):
        r = client.patch(f"/users/{self.user_id}",
            json={"full_name": "Henry Updated", "phone": "+44 7700 900000"},
            headers=auth(self.token))
        assert r.status_code == 200
        assert r.json()["full_name"] == "Henry Updated"

    def test_update_profile_forbidden_for_other_user(self):
        import uuid
        other = f"ivan_{uuid.uuid4().hex[:6]}"
        register(other)
        other_token = login(other).json()["token"]
        r = client.patch(f"/users/{self.user_id}",
            json={"full_name": "Hacked"}, headers=auth(other_token))
        assert r.status_code == 403

    def test_change_password_success(self):
        r = client.post(f"/users/{self.user_id}/change-password",
            json={"current_password": "pass123", "new_password": "newpass456"},
            headers=auth(self.token))
        assert r.status_code == 200
        assert login(self.username, "newpass456").status_code == 200

    def test_change_password_wrong_current(self):
        r = client.post(f"/users/{self.user_id}/change-password",
            json={"current_password": "wrongpass", "new_password": "newpass456"},
            headers=auth(self.token))
        assert r.status_code == 400


ADDR = {
    "label": "Home", "full_name": "Jane Doe",
    "line1": "123 High Street", "city": "London",
    "postcode": "SW1A 1AA", "country": "United Kingdom",
}

class TestAddresses:
    def setup_method(self):
        import uuid
        self.username = f"jane_{uuid.uuid4().hex[:6]}"
        register(self.username)
        resp = login(self.username)
        self.user_id = resp.json()["user_id"]
        self.token   = resp.json()["token"]

    def _add(self, **kwargs):
        return client.post(f"/users/{self.user_id}/addresses",
            json={**ADDR, **kwargs}, headers=auth(self.token))

    def test_add_address(self):
        r = self._add()
        assert r.status_code == 201
        assert r.json()["line1"] == "123 High Street"

    def test_list_addresses(self):
        self._add()
        self._add(line1="456 Other Road")
        r = client.get(f"/users/{self.user_id}/addresses", headers=auth(self.token))
        assert len(r.json()) >= 2

    def test_only_one_default_at_a_time(self):
        self._add(is_default=True)
        self._add(line1="Second Road", is_default=True)
        r = client.get(f"/users/{self.user_id}/addresses", headers=auth(self.token))
        defaults = [a for a in r.json() if a["is_default"]]
        assert len(defaults) == 1

    def test_delete_address(self):
        addr_id = self._add().json()["address_id"]
        client.delete(f"/users/{self.user_id}/addresses/{addr_id}", headers=auth(self.token))
        r = client.get(f"/users/{self.user_id}/addresses", headers=auth(self.token))
        ids = [a["address_id"] for a in r.json()]
        assert addr_id not in ids

    def test_addresses_forbidden_for_other_user(self):
        import uuid
        other = f"kate_{uuid.uuid4().hex[:6]}"
        register(other)
        other_token = login(other).json()["token"]
        r = client.get(f"/users/{self.user_id}/addresses", headers=auth(other_token))
        assert r.status_code == 403


class TestWishlist:
    def setup_method(self):
        import uuid
        self.username = f"liam_{uuid.uuid4().hex[:6]}"
        register(self.username)
        resp = login(self.username)
        self.user_id = resp.json()["user_id"]
        self.token   = resp.json()["token"]

    def test_add_to_wishlist(self):
        r = client.post(f"/users/{self.user_id}/wishlist/prod-123", headers=auth(self.token))
        assert r.status_code == 201

    def test_get_wishlist(self):
        client.post(f"/users/{self.user_id}/wishlist/prod-w1", headers=auth(self.token))
        client.post(f"/users/{self.user_id}/wishlist/prod-w2", headers=auth(self.token))
        r = client.get(f"/users/{self.user_id}/wishlist", headers=auth(self.token))
        assert len(r.json()) >= 2

    def test_add_duplicate_is_idempotent(self):
        client.post(f"/users/{self.user_id}/wishlist/prod-idem", headers=auth(self.token))
        client.post(f"/users/{self.user_id}/wishlist/prod-idem", headers=auth(self.token))
        r = client.get(f"/users/{self.user_id}/wishlist", headers=auth(self.token))
        ids = [i["product_id"] for i in r.json()]
        assert ids.count("prod-idem") == 1

    def test_remove_from_wishlist(self):
        client.post(f"/users/{self.user_id}/wishlist/prod-rm", headers=auth(self.token))
        client.delete(f"/users/{self.user_id}/wishlist/prod-rm", headers=auth(self.token))
        r = client.get(f"/users/{self.user_id}/wishlist", headers=auth(self.token))
        ids = [i["product_id"] for i in r.json()]
        assert "prod-rm" not in ids
