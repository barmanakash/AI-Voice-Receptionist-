"""Optional error monitoring with Sentry (Phase 15).

Off unless SENTRY_DSN is set. Sentry is a third-party service and this app handles call
transcripts, phone numbers and a webhook secret that sits inside a URL, so every channel that
could carry personal data is switched off and what remains is scrubbed:

- no request bodies, cookies, headers, query strings or user details
- no local variables from stack frames
- the telephony callback secret (/telephony/exotel/<secret>/...) is replaced everywhere
- server access-log breadcrumbs are dropped (they contain full paths)
- tracing is off (error reports only)

Before turning it on, check that sending error reports to Sentry's region of your choice is
acceptable under your data protection obligations.
"""
import logging
import re
from typing import Any

from app.core.config import Settings

logger = logging.getLogger("voice_receptionist")

_SECRET_PATH = re.compile(r"/telephony/exotel/[^/?#\s\"']+")
_REDACTED = "/telephony/exotel/[redacted]"
_DROPPED_REQUEST_KEYS = ("data", "cookies", "headers", "query_string")


def _scrub(value: Any) -> Any:
    """Replace the callback secret in every string of a nested structure."""
    if isinstance(value, str):
        return _SECRET_PATH.sub(_REDACTED, value)
    if isinstance(value, dict):
        return {key: _scrub(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_scrub(item) for item in value]
    return value


def scrub_event(event: dict, hint: Any = None) -> dict:
    request = event.get("request")
    if isinstance(request, dict):
        for key in _DROPPED_REQUEST_KEYS:
            request.pop(key, None)
    return _scrub(event)


def scrub_breadcrumb(crumb: dict, hint: Any = None) -> dict | None:
    if str(crumb.get("category", "")).startswith("uvicorn"):
        return None  # access-log lines include the full request path
    return _scrub(crumb)


def init_error_monitoring(settings: Settings) -> bool:
    """Start Sentry if configured. Returns True when monitoring is active."""
    if not settings.sentry_dsn:
        return False
    try:
        import sentry_sdk
    except ImportError:
        logger.warning("SENTRY_DSN is set but sentry-sdk is not installed: error monitoring is off")
        return False
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        # send_default_pii is deprecated in sentry-sdk 2.7x+ in favour of `data_collection`, but it
        # is still honoured (False = collect no personal data) and works on every 2.x version.
        # Switch to data_collection when the minimum sentry-sdk version is raised.
        send_default_pii=False,
        include_local_variables=False,
        max_request_body_size="never",
        traces_sample_rate=0.0,
        before_send=scrub_event,
        before_breadcrumb=scrub_breadcrumb,
    )
    logger.info("Error monitoring is ON (environment: %s)", settings.app_env)
    return True
