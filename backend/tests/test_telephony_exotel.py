"""Phase 11 tests: the Exotel adapter (message parsing and building)."""
import base64
import json

import pytest

from app.modules.telephony.base import get_provider
from app.modules.telephony.exotel import ExotelProvider

provider = ExotelProvider()


# ---------- incoming call (what Exotel sends to our URL) ----------
def test_incoming_call_is_parsed_and_numbers_normalized():
    call = provider.parse_incoming({
        "CallSid": "abc123", "From": "09876543210", "To": "08044556677", "Direction": "incoming"})
    assert (call.call_id, call.caller, call.called) == ("abc123", "+919876543210", "+918044556677")


def test_withheld_or_unreadable_caller_id_becomes_none_not_a_guess():
    call = provider.parse_incoming({"CallSid": "abc", "From": "anonymous", "To": "08044556677"})
    assert call.caller is None and call.called == "+918044556677"


@pytest.mark.parametrize("params", [
    {}, {"CallSid": ""}, {"CallSid": "bad id with spaces"}, {"CallSid": "x" * 65},
    {"CallSid": "abc", "Direction": "outbound-dial"},
])
def test_bad_incoming_requests_are_rejected(params):
    with pytest.raises(ValueError):
        provider.parse_incoming(params)


def test_stream_url_carries_the_token_and_requested_sample_rate():
    url = provider.stream_url("wss://example.com/", "tok123", 16000)
    assert url == "wss://example.com/telephony/exotel/stream/tok123?sample-rate=16000"


# ---------- events from Exotel ----------
def test_connected_and_start_events():
    assert provider.parse_event('{"event": "connected"}').kind == "connected"
    start = provider.parse_event(json.dumps({
        "event": "start", "stream_sid": "S1",
        "start": {"stream_sid": "S1", "call_sid": "C1",
                  "media_format": {"encoding": "raw/slin", "sample_rate": "16000"}}}))
    assert (start.kind, start.stream_id, start.call_id, start.sample_rate) == ("start", "S1", "C1", 16000)


def test_start_without_a_sample_rate_reports_none():
    start = provider.parse_event(json.dumps({"event": "start", "start": {"stream_sid": "S1"}}))
    assert start.kind == "start" and start.stream_id == "S1" and start.sample_rate is None


def test_media_event_is_decoded_to_raw_pcm():
    pcm = bytes(range(64)) * 10
    event = provider.parse_event(json.dumps({
        "event": "media", "stream_sid": "S1",
        "media": {"chunk": 1, "payload": base64.b64encode(pcm).decode()}}))
    assert event.kind == "media" and event.pcm == pcm


@pytest.mark.parametrize("raw", [
    "not json", "[]", "null", '{"event": "media", "media": {"payload": "###"}}',
    '{"event": "media", "media": {"payload": 5}}',
    json.dumps({"event": "media", "media": {"payload": base64.b64encode(b"\x00" * 3).decode()}}),  # odd length
    json.dumps({"event": "media", "media": {"payload": base64.b64encode(b"\x00" * 100_002).decode()}}),  # too big
    '{"event": "start", "start": []}', '{"event": "teleport"}', "{}",
])
def test_malformed_or_unknown_messages_never_raise(raw):
    assert provider.parse_event(raw).kind == "unknown"


def test_dtmf_stop_and_mark_events():
    assert provider.parse_event('{"event":"dtmf","dtmf":{"digit":"5","duration":"100"}}').digit == "5"
    stop = provider.parse_event('{"event":"stop","stream_sid":"S1","stop":{"reason":"callended"}}')
    assert (stop.kind, stop.reason) == ("stop", "callended")
    assert provider.parse_event('{"event":"mark","mark":{"name":"m1"}}').mark == "m1"


# ---------- messages to Exotel ----------
def test_audio_message_round_trips_the_pcm():
    pcm = bytes(range(200)) * 16
    message = json.loads(provider.audio_message("S1", pcm, 7, 1200))
    assert message["event"] == "media" and message["stream_sid"] == "S1"
    assert message["sequence_number"] == 7 and message["media"]["timestamp"] == "1200"
    assert base64.b64decode(message["media"]["payload"]) == pcm


def test_clear_message():
    assert json.loads(provider.clear_message("S1")) == {"event": "clear", "stream_sid": "S1"}


# ---------- declared capabilities and registry ----------
def test_capabilities_are_honest_about_what_is_not_built():
    caps = provider.capabilities
    assert caps.media_stream is True
    assert caps.transfer is False and caps.outbound_calls is False and caps.request_signature is False


def test_registry():
    assert get_provider("exotel").name == "exotel"
    with pytest.raises(ValueError):
        get_provider("carrier-pigeon")
