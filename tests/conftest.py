"""
Shared pytest fixtures for Atlas Shop tests.

Design principles:
  - Each test gets a fresh in-memory SQLite database — no shared state
  - Redis is replaced with fakeredis — no real Redis needed
  - All HTTP calls use FastAPI TestClient — no real network
  - JWT tokens are generated with the same secret as the app
"""
import sys
import os
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from jose import jwt

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "services"))

TEST_JWT_SECRET = "atlas-shop-test-secret"
TEST_JWT_ALG    = "HS256"


def make_token(user_id: str, username: str, is_admin: bool = False) -> str:
    return jwt.encode(
        {"sub": user_id, "username": username, "email": f"{username}@test.com", "is_admin": is_admin},
        TEST_JWT_SECRET, algorithm=TEST_JWT_ALG,
    )


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}
