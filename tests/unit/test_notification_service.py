"""
Unit tests — notification-service

Covers: email delivery (mocked), skipped when no key,
        order confirmation HTML generation, notification history.
"""
import os, importlib.util

os.environ["RESEND_API_KEY"] = "test-key"
os.environ["FROM_EMAIL"]     = "Atlas Shop <test@atlasshop.dev>"

import pytest
from unittest.mock import patch, MagicMock
from fastapi.testclient import TestClient

_spec = importlib.util.spec_from_file_location(
    "notif_main",
    os.path.join(os.path.dirname(__file__), "../../services/notification-service/main.py")
)
notif_main = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(notif_main)

client = TestClient(notif_main.app)

ORDER_CONFIRM = {
    "user_id": "user-1",
    "to": "customer@test.com",
    "username": "alice",
    "order_id": "abc12345-0000-0000-0000-000000000000",
    "items": [
        {"name": "Atlas Keyboard", "quantity": 1, "price": 8999},
        {"name": "Atlas Mouse",    "quantity": 2, "price": 4999},
    ],
    "total": 18997,
}


def mock_httpx_success():
    mock = MagicMock()
    mock.status_code = 200
    mock.text = '{"id":"email-123"}'
    return mock


def mock_httpx_failure(status=500):
    mock = MagicMock()
    mock.status_code = status
    mock.text = "Internal Server Error"
    return mock


# ── Email delivery ────────────────────────────────────────────────

class TestEmailDelivery:
    def test_send_email_success(self):
        with patch("httpx.post", return_value=mock_httpx_success()):
            r = client.post("/notify", json={
                "user_id": "user-1", "type": "email",
                "subject": "Test", "body": "Hello", "to": "test@test.com",
            })
        assert r.status_code == 202
        assert r.json()["status"] == "delivered"

    def test_send_email_skipped_when_no_key(self):
        original = notif_main.RESEND_API_KEY
        notif_main.RESEND_API_KEY = ""
        r = client.post("/notify", json={
            "user_id": "user-1", "type": "email",
            "subject": "Test", "body": "Hello", "to": "test@test.com",
        })
        notif_main.RESEND_API_KEY = original
        assert r.json()["status"] == "skipped"

    def test_send_email_skipped_when_no_recipient(self):
        r = client.post("/notify", json={
            "user_id": "user-1", "type": "email",
            "subject": "Test", "body": "Hello", "to": "",
        })
        assert r.json()["status"] == "queued"

    def test_sms_type_does_not_call_resend(self):
        with patch("httpx.post") as mock_post:
            r = client.post("/notify", json={
                "user_id": "user-1", "type": "sms",
                "subject": "", "body": "Your code is 1234", "to": "+447700900000",
            })
        mock_post.assert_not_called()

    def test_resend_failure_returns_failed_status(self):
        with patch("httpx.post", return_value=mock_httpx_failure(500)):
            r = client.post("/notify", json={
                "user_id": "user-1", "type": "email",
                "subject": "Test", "body": "Hello", "to": "test@test.com",
            })
        assert "failed" in r.json()["status"]


# ── Order confirmation ────────────────────────────────────────────

class TestOrderConfirmation:
    def test_order_confirmation_sent(self):
        with patch("httpx.post", return_value=mock_httpx_success()):
            r = client.post("/notify/order-confirmation", json=ORDER_CONFIRM)
        assert r.status_code == 202
        assert r.json()["status"] == "delivered"

    def test_order_confirmation_skipped_when_no_email(self):
        with patch("httpx.post", return_value=mock_httpx_success()):
            r = client.post("/notify/order-confirmation", json={**ORDER_CONFIRM, "to": ""})
        assert r.json()["status"] == "skipped"

    def test_order_confirmation_email_contains_order_id(self):
        captured = {}
        def capture_call(*args, **kwargs):
            captured["html"] = kwargs.get("json", {}).get("html", "")
            return mock_httpx_success()

        with patch("httpx.post", side_effect=capture_call):
            client.post("/notify/order-confirmation", json=ORDER_CONFIRM)

        assert "ABC12345" in captured["html"]

    def test_order_confirmation_email_contains_items(self):
        captured = {}
        def capture_call(*args, **kwargs):
            captured["html"] = kwargs.get("json", {}).get("html", "")
            return mock_httpx_success()

        with patch("httpx.post", side_effect=capture_call):
            client.post("/notify/order-confirmation", json=ORDER_CONFIRM)

        assert "Atlas Keyboard" in captured["html"]
        assert "Atlas Mouse" in captured["html"]

    def test_order_confirmation_calculates_delivery(self):
        """Orders under £50 should show £4.99 delivery."""
        captured = {}
        def capture_call(*args, **kwargs):
            captured["html"] = kwargs.get("json", {}).get("html", "")
            return mock_httpx_success()

        with patch("httpx.post", side_effect=capture_call):
            client.post("/notify/order-confirmation", json={**ORDER_CONFIRM, "total": 2000})

        assert "4.99" in captured["html"]

    def test_order_confirmation_free_delivery_over_threshold(self):
        """Orders over £50 should show Free delivery."""
        captured = {}
        def capture_call(*args, **kwargs):
            captured["html"] = kwargs.get("json", {}).get("html", "")
            return mock_httpx_success()

        with patch("httpx.post", side_effect=capture_call):
            client.post("/notify/order-confirmation", json={**ORDER_CONFIRM, "total": 6000})

        assert "Free" in captured["html"]


# ── Notification history ──────────────────────────────────────────

class TestNotificationHistory:
    def setup_method(self):
        notif_main._sent.clear()

    def test_history_stored_after_send(self):
        with patch("httpx.post", return_value=mock_httpx_success()):
            client.post("/notify", json={
                "user_id": "user-hist", "type": "email",
                "subject": "Test", "body": "Hello", "to": "test@test.com",
            })
        r = client.get("/notify/history/user-hist")
        assert r.status_code == 200
        assert len(r.json()) == 1

    def test_history_isolated_per_user(self):
        with patch("httpx.post", return_value=mock_httpx_success()):
            client.post("/notify", json={"user_id": "user-a", "type": "email", "subject": "S", "body": "B", "to": "a@test.com"})
            client.post("/notify", json={"user_id": "user-b", "type": "email", "subject": "S", "body": "B", "to": "b@test.com"})
        assert len(client.get("/notify/history/user-a").json()) == 1
        assert len(client.get("/notify/history/user-b").json()) == 1
