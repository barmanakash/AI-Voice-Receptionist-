"""Exotel adapter: Voicebot applet with a bidirectional WebSocket stream.

Protocol facts come from Exotel's AgentStream documentation
(https://docs.exotel.com/exotel-agentstream/voicebot-applet):
- Exotel calls our HTTPS URL (GET, call details as query parameters) and expects
  {"url": "wss://..."} back; it then opens that WebSocket for the call.
- Messages are JSON: connected, start, media, dtmf, stop, mark, clear.
- Audio is base64 raw 16-bit mono little-endian PCM. Rate is 8000 (default), 16000 or 24000,
  chosen with a ?sample-rate= query parameter on the wss URL.
- Audio we send must come in chunks that are a multiple of 320 bytes, at least 3200, at most 100k.
- A "clear" message drops audio that was sent but not yet played (used for barge-in).

NOT yet verified against a live Exotel account (check on the first real test call; see
docs/03_TELEPHONY.md): the exact fields Exotel wants on the media frames we send, whether the
start event reports the sample rate, and how the ?sample-rate= parameter behaves with a
dynamically returned URL.
"""
import base64
import binascii
import json
import re
from typing import Mapping

from app.core.validators import normalize_phone
from app.modules.telephony.base import Capabilities, IncomingCall, StreamEvent

SAMPLE_RATES = (8000, 16000, 24000)
MAX_FRAME_BYTES = 100_000  # Exotel's documented maximum chunk size
_CALL_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def _phone(raw: str | None) -> str | None:
    try:
        return normalize_phone(raw or "")
    except ValueError:
        return None  # withheld caller ID or a format we refuse to guess


def _text(value) -> str | None:
    return value if isinstance(value, str) and value else None


def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


class ExotelProvider:
    name = "exotel"
    capabilities = Capabilities(
        media_stream=True,
        outbound_calls=False,      # not built yet
        transfer=False,            # not built: Exotel moves on to the next applet when we disconnect
        recording=False,           # recording is a checkbox on the Voicebot applet, off by default
        request_signature=False,   # Exotel offers IP allow-listing / Basic auth, not an HMAC
    )

    def parse_incoming(self, params: Mapping[str, str]) -> IncomingCall:
        call_id = (params.get("CallSid") or "").strip()
        if not _CALL_ID.fullmatch(call_id):
            raise ValueError("Missing or invalid CallSid")
        if (params.get("Direction") or "incoming").lower() != "incoming":
            raise ValueError("Only incoming calls are supported")
        return IncomingCall(
            call_id=call_id,
            caller=_phone(params.get("From") or params.get("CallFrom")),
            called=_phone(params.get("To") or params.get("CallTo")))

    def stream_url(self, ws_base: str, token: str, sample_rate: int) -> str:
        return f"{ws_base.rstrip('/')}/telephony/exotel/stream/{token}?sample-rate={sample_rate}"

    def parse_event(self, raw: str) -> StreamEvent:
        """Never raises: anything malformed becomes an "unknown" event and is ignored."""
        try:
            data = json.loads(raw)
            if not isinstance(data, dict):
                return StreamEvent("unknown")
            kind = data.get("event")
            stream_id = _text(data.get("stream_sid"))
            if kind == "connected":
                return StreamEvent("connected")
            if kind == "start":
                start = data.get("start")
                if not isinstance(start, dict):
                    return StreamEvent("unknown")  # a start message must describe the stream
                fmt = start.get("media_format") or {}
                return StreamEvent(
                    "start", stream_id=stream_id or _text(start.get("stream_sid")),
                    call_id=_text(start.get("call_sid")), sample_rate=_int(fmt.get("sample_rate")))
            if kind == "media":
                payload = (data.get("media") or {}).get("payload")
                pcm = base64.b64decode(payload, validate=True) if payload else b""
                if len(pcm) > MAX_FRAME_BYTES or len(pcm) % 2:
                    return StreamEvent("unknown")
                return StreamEvent("media", stream_id=stream_id, pcm=pcm)
            if kind == "dtmf":
                return StreamEvent("dtmf", stream_id=stream_id,
                                   digit=_text((data.get("dtmf") or {}).get("digit")))
            if kind == "stop":
                return StreamEvent("stop", stream_id=stream_id,
                                   reason=_text((data.get("stop") or {}).get("reason")))
            if kind == "mark":
                return StreamEvent("mark", stream_id=stream_id,
                                   mark=_text((data.get("mark") or {}).get("name")))
        except (ValueError, TypeError, AttributeError, binascii.Error):
            pass
        return StreamEvent("unknown")

    def audio_message(self, stream_id: str, pcm: bytes, sequence: int,
                      timestamp_ms: int = 0) -> str:
        return json.dumps({
            "event": "media", "stream_sid": stream_id, "sequence_number": sequence,
            "media": {"chunk": sequence, "timestamp": str(timestamp_ms),
                      "payload": base64.b64encode(pcm).decode("ascii")}})

    def clear_message(self, stream_id: str) -> str:
        return json.dumps({"event": "clear", "stream_sid": stream_id})
