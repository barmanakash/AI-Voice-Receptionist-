"""Audio helpers for phone calls: PCM/WAV conversion, resampling, chunking, speech detection.

Everything here is plain Python (no numpy, no audioop) so the API still installs and starts
without the optional voice packages. Internal audio is raw 16-bit mono little-endian PCM.
"""
import io
import math
import sys
import wave
from array import array
from collections import deque
from itertools import accumulate

FRAME_MS = 20            # speech detection works on 20 ms frames
CHUNK_BYTES = 3200       # what we send to the provider: multiple of 320, at least 3200
_LITTLE = sys.byteorder == "little"


def _samples(pcm: bytes) -> array:
    out = array("h")
    out.frombytes(pcm[: len(pcm) // 2 * 2])
    if not _LITTLE:
        out.byteswap()
    return out


def _pcm(samples: array) -> bytes:
    if not _LITTLE:
        samples = array("h", samples)
        samples.byteswap()
    return samples.tobytes()


def pcm_to_wav(pcm: bytes, sample_rate: int) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(sample_rate)
        wav.writeframes(pcm)
    return buffer.getvalue()


def resample(samples: array, src: int, dst: int) -> array:
    """Linear-interpolation resampler. Downsampling first applies a moving average, a crude
    low-pass filter that limits aliasing; good enough for speech over a phone line."""
    if src == dst or not samples:
        return samples
    if src > dst:
        width = round(src / dst)
        if width > 1:
            running = list(accumulate(samples))
            smoothed = array("h", samples)
            for i in range(len(samples)):
                lo = i - width
                smoothed[i] = (running[i] - (running[lo] if lo >= 0 else 0)) // min(width, i + 1)
            samples = smoothed
    count = int(len(samples) * dst / src)
    out = array("h", bytes(2 * count))
    step, last = src / dst, len(samples) - 1
    for i in range(count):
        pos = i * step
        j = int(pos)
        a = samples[j]
        b = samples[j + 1] if j < last else a
        out[i] = int(a + (b - a) * (pos - j))
    return out


def wav_to_pcm(wav_bytes: bytes, target_rate: int) -> bytes:
    """Decodes a 16-bit WAV (any rate, any channel count) to mono PCM at target_rate."""
    with wave.open(io.BytesIO(wav_bytes), "rb") as wav:
        if wav.getsampwidth() != 2:
            raise ValueError("Only 16-bit WAV audio is supported")
        channels, rate = wav.getnchannels(), wav.getframerate()
        samples = _samples(wav.readframes(wav.getnframes()))
    if channels > 1:
        samples = samples[::channels]  # keep the first channel
    return _pcm(resample(samples, rate, target_rate))


def chunk_pcm(pcm: bytes, size: int = CHUNK_BYTES):
    """Yields chunks of exactly `size` bytes (a multiple of 320). The last one is padded with
    silence, because the provider documents gaps in audio for sizes that are not multiples."""
    for i in range(0, len(pcm), size):
        piece = pcm[i:i + size]
        yield piece + bytes(size - len(piece))


def rms(pcm: bytes) -> float:
    """Loudness from 0.0 (silence) to 1.0 (full scale)."""
    samples = _samples(pcm)
    if not samples:
        return 0.0
    return math.sqrt(sum(s * s for s in samples) / len(samples)) / 32768


class UtteranceSegmenter:
    """Finds where the caller starts and stops speaking in a stream of PCM audio.

    feed() returns events: ("start",) once speech is confirmed, then ("end", pcm) after the
    caller has been quiet for end_silence_ms (or has talked for max_utterance_ms). The "start"
    event is what triggers barge-in while the receptionist is speaking.

    Detection is a plain loudness threshold, so it needs tuning on real phone audio, and a
    caller on speakerphone can make the receptionist hear itself.
    """

    def __init__(self, sample_rate: int, threshold: float = 0.03, min_speech_ms: int = 250,
                 end_silence_ms: int = 800, max_utterance_ms: int = 20_000, preroll_ms: int = 300):
        self.frame_bytes = sample_rate * FRAME_MS // 1000 * 2
        self.threshold = threshold
        self.min_speech_ms = min_speech_ms
        self.end_silence_ms = end_silence_ms
        self.max_utterance_ms = max_utterance_ms
        self._recent: deque[bytes] = deque(maxlen=(preroll_ms + 2 * min_speech_ms) // FRAME_MS)
        self._carry = b""
        self._frames: list[bytes] = []
        self._score = 0       # grows on loud frames, shrinks on quiet ones
        self._silence_ms = 0
        self._length_ms = 0
        self.in_speech = False

    def feed(self, pcm: bytes) -> list[tuple]:
        data = self._carry + pcm
        usable = len(data) // self.frame_bytes * self.frame_bytes
        self._carry = data[usable:]
        events: list[tuple] = []
        for i in range(0, usable, self.frame_bytes):
            self._frame(data[i:i + self.frame_bytes], events)
        return events

    def _frame(self, frame: bytes, events: list) -> None:
        loud = rms(frame) >= self.threshold
        if not self.in_speech:
            self._recent.append(frame)
            self._score = self._score + FRAME_MS if loud else max(0, self._score - FRAME_MS)
            if self._score >= self.min_speech_ms:
                self.in_speech = True
                self._frames = list(self._recent)
                self._length_ms = len(self._frames) * FRAME_MS
                self._silence_ms = 0
                events.append(("start",))
            return
        self._frames.append(frame)
        self._length_ms += FRAME_MS
        self._silence_ms = 0 if loud else self._silence_ms + FRAME_MS
        if self._silence_ms >= self.end_silence_ms or self._length_ms >= self.max_utterance_ms:
            events.append(("end", b"".join(self._frames)))
            self.reset()

    def reset(self) -> None:
        self._recent.clear()
        self._frames = []
        self._score = self._silence_ms = self._length_ms = 0
        self.in_speech = False
