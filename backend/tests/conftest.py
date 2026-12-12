"""Shared test fixtures.

Tests use an in-memory MongoDB (mongomock-motor), so no real MongoDB is needed.
"""
import os

# Must be set before the app is imported so get_settings() picks them up.
os.environ["JWT_SECRET"] = "test-secret-key-that-is-long-enough-for-hs256-1234567890"
os.environ["APP_ENV"] = "development"
os.environ["RATE_LIMIT_ENABLED"] = "false"  # test_security.py turns it on itself

import httpx  # noqa: E402
import pytest_asyncio  # noqa: E402
from mongomock_motor import AsyncMongoMockClient  # noqa: E402

from app.core.db import get_database  # noqa: E402
from app.main import app  # noqa: E402


@pytest_asyncio.fixture
async def db():
    client = AsyncMongoMockClient()
    return client["test_db"]


@pytest_asyncio.fixture
async def client(db):
    app.dependency_overrides[get_database] = lambda: db
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
