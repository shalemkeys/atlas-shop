"""
Unit tests — payment-service

Covers: successful charge, card declined, circuit breaker opens
        after threshold failures, circuit breaker resets after timeout,
        refund, get payment.
"""
import os, importlib.util, time

os.environ["DATABASE_URL"]              = "sqlite://"
os.environ["PAYMENT_SERVICE_FAIL_RATE"] = "0.0"

import pytest
from fastapi.testclient import TestClient

_spec = importlib.util.spec_from_file_location(
    "payment_main",
    os.path.join(os.path.dirname(__file__), "../../services/payment-service/main.py")
)
payment_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(payment_main)

_conn = None

def _get_conn():
    global _conn
    if _conn is None:
        from sqlalchemy import create_engine
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
        _conn = engine.connect()
        payment_main.Base.metadata.create_all(bind=_conn)
    return _conn

class _SharedSession:
    def __call__(self):
        from sqlalchemy.orm import Session
        return Session(bind=_get_conn())
    def __enter__(self): return self()
    def __exit__(self, *a): pass

_get_conn()
payment_main.Session = _SharedSession()

client = TestClient(payment_main.app)

CHARGE = {"order_id": "order-1", "user_id": "user-1", "amount": 4999, "payment_token": "tok_test"}


def reset_circuit_breaker():
    payment_main._cb_failures = 0
    payment_main._cb_open     = False
    payment_main._cb_open_since = 0.0


# ── Charge ───────────────────────────────────────────────────────

class TestCharge:
    def setup_method(self):
        reset_circuit_breaker()

    def test_successful_charge(self):
        r = client.post("/payments/charge", json=CHARGE)
        assert r.status_code == 200
        assert r.json()["status"] == "succeeded"
        assert r.json()["amount"] == 4999
        assert "payment_id" in r.json()

    def test_charge_persisted_to_db(self):
        payment_id = client.post("/payments/charge", json=CHARGE).json()["payment_id"]
        r = client.get(f"/payments/{payment_id}")
        assert r.status_code == 200
        assert r.json()["payment_id"] == payment_id

    def test_tok_fail_declines_card(self):
        r = client.post("/payments/charge", json={**CHARGE, "payment_token": "tok_fail"})
        assert r.status_code == 402
        assert "card declined" in r.json()["detail"]

    def test_get_nonexistent_payment(self):
        r = client.get("/payments/does-not-exist")
        assert r.status_code == 404


# ── Circuit breaker ──────────────────────────────────────────────

class TestCircuitBreaker:
    def setup_method(self):
        reset_circuit_breaker()

    def test_circuit_breaker_opens_after_threshold(self):
        # Force 5 failures by using tok_fail
        for _ in range(payment_main.CB_THRESHOLD):
            client.post("/payments/charge", json={**CHARGE, "payment_token": "tok_fail"})
        assert payment_main._cb_open is True

    def test_circuit_breaker_rejects_when_open(self):
        payment_main._cb_open = True
        payment_main._cb_open_since = time.time()
        r = client.post("/payments/charge", json=CHARGE)
        assert r.status_code == 503
        assert "circuit breaker OPEN" in r.json()["detail"]

    def test_circuit_breaker_resets_after_timeout(self):
        payment_main._cb_open = True
        payment_main._cb_open_since = time.time() - (payment_main.CB_RESET_SECS + 1)
        r = client.post("/payments/charge", json=CHARGE)
        assert r.status_code == 200
        assert payment_main._cb_open is False

    def test_successful_charge_decrements_failure_count(self):
        payment_main._cb_failures = 3
        client.post("/payments/charge", json=CHARGE)
        assert payment_main._cb_failures == 2

    def test_health_shows_circuit_breaker_state(self):
        payment_main._cb_open = True
        r = client.get("/health")
        assert r.json()["status"] == "degraded"
        assert r.json()["circuit_breaker"]["open"] is True


# ── Refund ───────────────────────────────────────────────────────

class TestRefund:
    def setup_method(self):
        reset_circuit_breaker()

    def test_refund_success(self):
        payment_id = client.post("/payments/charge", json=CHARGE).json()["payment_id"]
        r = client.post("/payments/refund", json={"payment_id": payment_id, "reason": "customer request"})
        assert r.status_code == 200
        assert r.json()["status"] == "refunded"

    def test_refund_nonexistent_payment(self):
        r = client.post("/payments/refund", json={"payment_id": "does-not-exist"})
        assert r.status_code == 404
