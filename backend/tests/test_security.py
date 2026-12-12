"""Webhook verification, message delivery status, rate limiting and headers."""
import hashlib
import hmac
import json

from bson import ObjectId

from app.core import security_middleware
from app.core.config import get_settings
from app.modules.notifications import service as notifications


async def test_razorpay_webhook_needs_a_valid_signature(client, db, monkeypatch):
    monkeypatch.setattr(get_settings(), "razorpay_webhook_secret", "hook-secret")
    org = ObjectId()
    await db.subscriptions.insert_one({
        "organization_id": org, "plan": "trial", "status": "active",
        "pending": {"id": "sub_1", "plan": "growth", "url": "https://example.com"}})
    body = json.dumps({"event": "subscription.activated", "created_at": 100, "payload": {
        "subscription": {"entity": {"id": "sub_1", "status": "active", "current_end": None}}}})
    headers = {"x-razorpay-event-id": "evt_1", "x-razorpay-signature": "wrong"}

    assert (await client.post("/billing/webhook", content=body, headers=headers)).status_code == 400
    assert (await db.subscriptions.find_one({"organization_id": org}))["plan"] == "trial"

    headers["x-razorpay-signature"] = hmac.new(
        b"hook-secret", body.encode(), hashlib.sha256).hexdigest()
    for _ in range(2):  # a repeated delivery is harmless
        resp = await client.post("/billing/webhook", content=body, headers=headers)
        assert resp.status_code == 200
    assert (await db.subscriptions.find_one({"organization_id": org}))["plan"] == "growth"


async def test_console_email_is_logged_not_sent(db, monkeypatch):
    monkeypatch.setattr(get_settings(), "email_provider", "console")
    org = ObjectId()
    await db.notification_settings.insert_one(
        {"organization_id": org, "alert_email": "owner@acme.com"})
    await notifications.owner_alert(db, org, "lead_alerts", "s1", "New lead", "Ravi")
    await notifications.deliver_due(db)
    assert (await db.notifications.find_one())["status"] == "logged"


async def test_login_is_rate_limited_and_headers_are_set(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "rate_limit_enabled", True)
    monkeypatch.setattr(get_settings(), "auth_rate_limit_per_minute", 2)
    security_middleware._hits.clear()
    body = {"email": "nobody@acme.com", "password": "Password123"}
    codes = [(await client.post("/auth/login", json=body)).status_code for _ in range(3)]
    assert codes[-1] == 429 and 429 not in codes[:2]
    resp = await client.get("/simulator")
    assert resp.headers["x-content-type-options"] == "nosniff"
    security_middleware._hits.clear()
