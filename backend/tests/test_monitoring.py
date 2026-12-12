"""Error monitoring switch, privacy scrubbing and staging hardening flag."""
import sys

import pytest

from app.core import monitoring
from app.core.config import Settings


def test_monitoring_is_off_without_a_dsn():
    assert monitoring.init_error_monitoring(Settings(sentry_dsn="")) is False


def test_missing_sentry_package_does_not_crash_the_app(monkeypatch):
    monkeypatch.setitem(sys.modules, "sentry_sdk", None)  # makes "import sentry_sdk" fail
    settings = Settings(sentry_dsn="https://key@example.invalid/1")
    assert monitoring.init_error_monitoring(settings) is False


def test_sentry_starts_with_privacy_options():
    sentry_sdk = pytest.importorskip("sentry_sdk")
    settings = Settings(sentry_dsn="https://key@example.invalid/1", app_env="staging")
    try:
        assert monitoring.init_error_monitoring(settings) is True
        options = sentry_sdk.get_client().options
        assert options["send_default_pii"] is False
        assert options["include_local_variables"] is False
        assert options["max_request_body_size"] == "never"
        assert options["traces_sample_rate"] == 0.0
        assert options["environment"] == "staging"
    finally:
        sentry_sdk.init()  # no DSN: turns Sentry off again for the other tests


def test_event_scrubbing_removes_bodies_and_callback_secret():
    event = {
        "request": {
            "url": "https://voice.example.com/telephony/exotel/SECRET-abc_123/resolve?x=1",
            "data": {"password": "hunter2"},
            "cookies": {"session": "abc"},
            "headers": {"Authorization": "Bearer token"},
            "query_string": "CallSid=1",
            "method": "POST",
        },
        "exception": {"values": [{"value": "failed for /telephony/exotel/SECRET-abc_123/stream"}]},
        "breadcrumbs": {"values": [{"message": "GET /telephony/exotel/SECRET-abc_123/resolve"}]},
    }
    cleaned = monitoring.scrub_event(event)
    flat = repr(cleaned)
    assert "SECRET-abc_123" not in flat
    assert "hunter2" not in flat and "Bearer" not in flat
    assert cleaned["request"]["method"] == "POST"  # harmless fields stay
    assert "/telephony/exotel/[redacted]" in cleaned["request"]["url"]


def test_access_log_breadcrumbs_are_dropped():
    assert monitoring.scrub_breadcrumb({"category": "uvicorn.access", "message": "x"}) is None
    kept = monitoring.scrub_breadcrumb({"category": "httpx", "message": "POST /telephony/exotel/S3CR3T/a"})
    assert kept is not None and "S3CR3T" not in kept["message"]


@pytest.mark.parametrize(
    "env, hardened",
    [("development", False), ("staging", True), ("production", True), ("test", False)],
)
def test_staging_is_hardened_like_production(env, hardened):
    assert Settings(app_env=env).is_hardened is hardened
