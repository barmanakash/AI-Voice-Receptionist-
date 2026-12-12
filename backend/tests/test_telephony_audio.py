"""Phase 11 tests: audio conversion, chunking and speech detection (no telephony account needed)."""
import io
import math
import wave
from array import array

import pytest

from app.modules.telephony import audio


def tone(ms: int, rate: int = 16000, amplitude: int = 12000) -> bytes:
    count = rate * ms // 1000
    samples = array("h", (int(amplitude * math.sin(2 * math.pi * 300 * i / rate)) for i in range(count)))
    return samples.tobytes()


def silence(ms: int, rate: int = 16000) -> bytes:
    return bytes(2 * rate * ms // 1000)


# ---------- chunking ----------
def test_chunks_are_exactly_3200_bytes_and_padded_with_silence():
    pieces = list(audio.chunk_pcm(b"\x01" * 7000))
    assert [len(p) for p in pieces] == [3200, 3200, 3200]
    assert pieces[-1][600:] == bytes(2600)  # padding is silence
    assert all(len(p) % 320 == 0 for p in pieces)
    assert len(list(audio.chunk_pcm(bytes(6400)))) == 2
    assert list(audio.chunk_pcm(b"")) == []


# ---------- WAV / PCM conversion ----------
def test_pcm_wav_roundtrip_is_lossless_at_the_same_rate():
    pcm = tone(500)
    assert audio.wav_to_pcm(audio.pcm_to_wav(pcm, 16000), 16000) == pcm


@pytest.mark.parametrize("src,dst", [(22050, 16000), (22050, 8000), (8000, 16000), (16000, 24000)])
def test_resampling_changes_length_by_the_rate_ratio_and_keeps_loudness(src, dst):
    pcm = tone(1000, src)
    out = audio.wav_to_pcm(audio.pcm_to_wav(pcm, src), dst)
    assert abs(len(out) / 2 - dst) <= 2
    assert audio.rms(out) == pytest.approx(audio.rms(pcm), rel=0.2)


def test_stereo_wav_becomes_mono():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(2)
        wav.setsampwidth(2)
        wav.setframerate(16000)
        wav.writeframes(array("h", [1000, -1000] * 1600).tobytes())
    assert len(audio.wav_to_pcm(buffer.getvalue(), 16000)) == 2 * 1600


def test_wav_that_is_not_16_bit_is_rejected():
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(1)
        wav.setframerate(8000)
        wav.writeframes(bytes(100))
    with pytest.raises(ValueError):
        audio.wav_to_pcm(buffer.getvalue(), 16000)


def test_rms_measures_loudness():
    assert audio.rms(b"") == 0.0
    assert audio.rms(silence(100)) == 0.0
    assert audio.rms(tone(100)) == pytest.approx(12000 / 32768 / math.sqrt(2), rel=0.02)


# ---------- speech detection ----------
def kinds(events):
    return [e[0] for e in events]


def test_silence_produces_no_events():
    assert audio.UtteranceSegmenter(16000).feed(silence(3000)) == []


def test_speech_then_silence_gives_start_then_end_with_the_audio():
    seg = audio.UtteranceSegmenter(16000)
    events = seg.feed(tone(1000) + silence(1000))
    assert kinds(events) == ["start", "end"]
    assert len(events[1][1]) >= len(tone(1000))  # whole utterance, plus a little lead-in/out
    assert not seg.in_speech


def test_detection_does_not_depend_on_how_the_stream_is_cut_up():
    data = tone(1000) + silence(1000)
    seg = audio.UtteranceSegmenter(16000)
    events = []
    for i in range(0, len(data), 1001):  # odd size, never frame-aligned
        events += seg.feed(data[i:i + 1001])
    assert kinds(events) == ["start", "end"]


def test_start_is_reported_while_the_caller_is_still_talking():
    seg = audio.UtteranceSegmenter(16000)
    assert kinds(seg.feed(tone(500))) == ["start"]
    assert seg.in_speech


def test_a_short_blip_is_not_speech():
    assert audio.UtteranceSegmenter(16000).feed(tone(100) + silence(1500)) == []


def test_two_utterances_are_reported_separately():
    seg = audio.UtteranceSegmenter(16000)
    events = seg.feed((tone(600) + silence(1000)) * 2)
    assert kinds(events) == ["start", "end", "start", "end"]


def test_very_long_speech_is_cut_at_the_maximum_length():
    seg = audio.UtteranceSegmenter(16000, max_utterance_ms=1000)
    events = seg.feed(tone(3000))
    assert "end" in kinds(events)


def test_works_at_8k_and_24k_too():
    for rate in (8000, 24000):
        events = audio.UtteranceSegmenter(rate).feed(tone(800, rate) + silence(1000, rate))
        assert kinds(events) == ["start", "end"]
