"""Telephony provider abstraction.

Providers differ in webhook shape, audio format, transfer, recording and request signing, so
each one declares what it supports instead of pretending to be identical. The rest of the
application only talks to this interface, never to a provider's wire format.
"""
from dataclasses import dataclass
from typing import Mapping, Protocol


@dataclass(frozen=True)
class Capabilities:
    media_stream: bool      # two-way live audio over WebSocket
    outbound_calls: bool    # we can start calls
    transfer: bool          # we can hand a live call to a human
    recording: bool         # we can control recording from here
    request_signature: bool  # provider signs its requests so we can verify them (HMAC)


@dataclass(frozen=True)
class IncomingCall:
    call_id: str            # the provider's id for this call
    caller: str | None      # E.164, or None when withheld or unreadable
    called: str | None      # E.164 business number the caller dialled


@dataclass(frozen=True)
class StreamEvent:
    """One message from the provider's audio stream, in provider-neutral form.

    kind: connected | start | media | dtmf | stop | mark | unknown
    """
    kind: str
    stream_id: str | None = None
    call_id: str | None = None
    pcm: bytes = b""             # media: raw 16-bit mono little-endian PCM
    sample_rate: int | None = None
    digit: str | None = None
    reason: str | None = None
    mark: str | None = None


class TelephonyProvider(Protocol):
    name: str
    capabilities: Capabilities

    def parse_incoming(self, params: Mapping[str, str]) -> IncomingCall: ...

    def stream_url(self, ws_base: str, token: str, sample_rate: int) -> str: ...

    def parse_event(self, raw: str) -> StreamEvent: ...

    def audio_message(self, stream_id: str, pcm: bytes, sequence: int,
                      timestamp_ms: int = 0) -> str: ...

    def clear_message(self, stream_id: str) -> str: ...


def get_provider(name: str) -> TelephonyProvider:
    if name == "exotel":
        from app.modules.telephony.exotel import ExotelProvider

        return ExotelProvider()
    raise ValueError(f"Telephony provider '{name}' is not supported")
