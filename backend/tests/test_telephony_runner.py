"""Phase 11 tests: the live call loop (turn-taking, barge-in, silence rules, WebSocket loop).

Speech recognition, the agent and speech synthesis are replaced by fakes, and time by a fake
clock, so these tests are fast and exact. They prove our logic, not Exotel's behaviour.
"""
import asyncio
import base64
import json
import math
from array import array

from app.modules.telephony import audio
from app.modules.telephony.exotel import ExotelProvider
from app.modules.telephony.runner import CallConfig, CallRunner, Speech, serve

provider = ExotelProvider()


def tone(ms, rate=16000):
    n = rate * ms // 1000
    return array("h", (int(12000 * math.sin(2 * math.pi * 300 * i / rate)) for i in range(n))).tobytes()


def silence(ms, rate=16000):
    return bytes(2 * rate * ms // 1000)


async def wait_for(condition, timeout=3.0):
    loop = asyncio.get_running_loop()
    end = loop.time() + timeout
    while not condition():
        assert loop.time() < end, "condition was never met"
        await asyncio.sleep(0.005)


class FakeClock:
    def __init__(self):
        self.t = 0.0

    def now(self):
        return self.t

    async def sleep(self, seconds):
        self.t += seconds
        await asyncio.sleep(0)


class Harness:
    """A CallRunner wired to fakes. `sent` collects every JSON frame sent to the provider."""

    def __init__(self, *, replies=None, transcripts=None, converse_error=None, gate_after=None,
                 greeting="Hello.", fallback="", language="en", max_seconds=600):
        self.clock = FakeClock()
        self.sent, self.heard, self.asked = [], [], []
        self.replies = list(replies or [])
        self.transcripts = list(transcripts or [])
        self.converse_error = converse_error
        self.gate = asyncio.Event()
        self.gate_after = gate_after
        wav = audio.pcm_to_wav(tone(1000, 22050), 22050)  # every sentence = 1 s of audio
        speech = Speech(transcribe=self._transcribe, synthesize=lambda text, lang: wav)
        config = CallConfig(sample_rate=16000, language=language, greeting=greeting, fallback=fallback,
                            max_seconds=max_seconds, silence_prompt_seconds=10, vad_threshold=0.03)
        self.runner = CallRunner(
            send=self._send, provider=provider, stream_id="S1", config=config, converse=self._converse,
            speech=speech, clock=self.clock.now, sleep=self.clock.sleep)

    def _transcribe(self, wav, language):
        self.heard.append((wav, language))
        return self.transcripts.pop(0) if self.transcripts else "hello there"

    async def _converse(self, text):
        self.asked.append(text)
        if self.converse_error:
            raise self.converse_error
        return self.replies.pop(0) if self.replies else {"reply": "Okay.", "ended": False}

    async def _send(self, message):
        self.sent.append(message)
        if self.gate_after and self.media_count() == self.gate_after and json.loads(message)["event"] == "media":
            await self.gate.wait()  # freeze playback mid-way so a caller can interrupt it

    def media_count(self):
        return sum(1 for m in self.sent if json.loads(m)["event"] == "media")

    def events(self):
        return [json.loads(m)["event"] for m in self.sent]

    def idle(self):
        r = self.runner
        return r._playback is None and r._queue.empty() and not r._busy

    async def started(self):
        self.runner.start()
        await wait_for(lambda: self.media_count() >= 10 and self.idle())
        return self


async def speak_to(h, ms=1000):
    await h.runner.on_audio(tone(ms) + silence(1000))


# ---------- playback ----------
async def test_greeting_is_sent_as_exact_3200_byte_frames_in_order():
    h = await Harness().started()
    frames = [json.loads(m) for m in h.sent]
    assert len(frames) == 10  # 1 s of audio at 16 kHz = 32000 bytes
    assert [f["sequence_number"] for f in frames] == list(range(1, 11))
    assert all(len(base64.b64decode(f["media"]["payload"])) == 3200 for f in frames)
    assert not h.runner.finished
    await h.runner.close()


async def test_audio_is_paced_not_dumped_all_at_once():
    h = await Harness().started()
    assert h.clock.t >= 0.9  # the (fake) clock had to advance about as long as the audio
    await h.runner.close()


# ---------- a conversation turn ----------
async def test_caller_speech_is_transcribed_sent_to_the_agent_and_answered():
    h = await Harness(transcripts=["what are your hours"], replies=[{"reply": "We open at nine.", "ended": False}]).started()
    before = h.media_count()
    await speak_to(h)
    await wait_for(lambda: h.media_count() > before and h.idle())
    assert h.asked == ["what are your hours"]
    wav, language = h.heard[0]
    assert wav[:4] == b"RIFF" and language == "en"
    assert not h.runner.finished
    await h.runner.close()


async def test_automatic_language_lets_the_recognizer_decide():
    h = await Harness(language="auto").started()
    await speak_to(h)
    await wait_for(lambda: len(h.heard) == 1)
    assert h.heard[0][1] is None
    await h.runner.close()


async def test_noise_that_transcribes_to_nothing_is_ignored():
    h = await Harness(transcripts=["   "]).started()
    await speak_to(h)
    await wait_for(lambda: len(h.heard) == 1 and h.idle())
    assert h.asked == []
    await h.runner.close()


async def test_when_the_agent_ends_the_call_the_goodbye_plays_then_the_runner_finishes():
    h = await Harness(replies=[{"reply": "Goodbye.", "ended": True}]).started()
    before = h.media_count()
    await speak_to(h)
    await wait_for(lambda: h.runner.finished)
    assert h.media_count() > before  # the goodbye was actually spoken
    await h.runner.close()


# ---------- barge-in ----------
async def test_caller_interrupting_stops_playback_and_sends_clear():
    h = Harness(gate_after=3, greeting="A long greeting.")
    h.runner.start()
    await wait_for(lambda: h.media_count() == 3)  # playback is now frozen after 3 frames
    await h.runner.on_audio(tone(600))             # the caller starts talking over it
    assert h.events()[-1] == "clear"
    await wait_for(lambda: h.runner._playback is None)
    assert h.media_count() == 3                    # nothing more was sent after the interruption
    # ...and what the caller said is still handled as a normal turn
    await h.runner.on_audio(silence(1000))
    await wait_for(lambda: h.asked == ["hello there"])
    await h.runner.close()


async def test_speaking_while_nothing_plays_does_not_send_clear():
    h = await Harness().started()
    await speak_to(h)
    await wait_for(lambda: h.asked == ["hello there"])
    assert h.events().count("clear") == 0
    await h.runner.close()


# ---------- failures ----------
async def test_one_failure_apologises_and_the_second_ends_the_call():
    h = await Harness(converse_error=RuntimeError("model down"), fallback="Sorry, say again?").started()
    await speak_to(h)
    await wait_for(lambda: len(h.asked) == 1 and h.idle())
    assert not h.runner.finished
    await speak_to(h)
    await wait_for(lambda: h.runner.finished)
    assert len(h.asked) == 2
    await h.runner.close()


# ---------- silence and time limits ----------
async def test_silence_prompts_once_then_ends_the_call():
    h = await Harness().started()
    h.clock.t += 11
    await h.runner.tick()
    before = h.media_count()
    await wait_for(lambda: h.media_count() > before and h.idle())
    assert not h.runner.finished
    h.clock.t += 11
    await h.runner.tick()
    await wait_for(lambda: h.runner.finished)
    await h.runner.close()


async def test_no_silence_prompt_while_the_caller_is_talking():
    h = await Harness().started()
    await h.runner.on_audio(tone(600))  # caller mid-sentence
    h.clock.t += 30
    await h.runner.tick()
    assert h.runner._queue.empty()
    await h.runner.close()


async def test_call_ends_politely_at_the_maximum_duration():
    h = await Harness(max_seconds=120).started()
    h.clock.t += 121
    await h.runner.tick()
    await wait_for(lambda: h.runner.finished)
    await h.runner.close()


# ---------- the WebSocket loop ----------
class FakeSocket:
    def __init__(self, messages, before_disconnect=None, delay=0):
        self.messages = [json.dumps(m) if isinstance(m, dict) else m for m in messages]
        self.before_disconnect = before_disconnect
        self.delay = delay

    async def receive(self):
        await asyncio.sleep(self.delay)
        if self.messages:
            return {"type": "websocket.receive", "text": self.messages.pop(0)}
        if self.before_disconnect:
            await self.before_disconnect()
        return {"type": "websocket.disconnect"}


def media_message(pcm):
    return {"event": "media", "stream_sid": "S1", "media": {"payload": base64.b64encode(pcm).decode()}}


START = {"event": "start", "stream_sid": "S1", "start": {"stream_sid": "S1", "media_format": {"sample_rate": "16000"}}}


async def test_serve_builds_the_runner_on_start_feeds_audio_and_closes_the_record():
    h = Harness()
    built, closed = [], []
    speech = tone(1000) + silence(1000)
    frames = [media_message(speech[i:i + 3200]) for i in range(0, len(speech), 3200)]
    ws = FakeSocket([{"event": "connected"}, START, *frames],
                    before_disconnect=lambda: wait_for(lambda: h.asked == ["hello there"]))

    def build(stream_id, rate):
        built.append((stream_id, rate))
        return h.runner

    async def on_close():
        closed.append(True)

    await serve(ws, provider, build, on_close)
    assert built == [("S1", 16000)] and closed == [True]
    assert h.runner._worker.done()  # the call's background work was cleaned up


async def test_serve_defaults_to_8k_and_ignores_garbage_messages():
    built = []
    h = Harness()
    start = {"event": "start", "stream_sid": "S1", "start": {"stream_sid": "S1"}}
    ws = FakeSocket(["not json", {"event": "dtmf", "dtmf": {"digit": "1"}}, start, {"event": "stop"}])

    def build(stream_id, rate):
        built.append(rate)
        return h.runner

    await serve(ws, provider, build, lambda: asyncio.sleep(0))
    assert built == [8000]


async def test_serve_refuses_an_unsupported_sample_rate():
    built, closed = [], []
    start = {"event": "start", "stream_sid": "S1", "start": {"media_format": {"sample_rate": "44100"}}}

    async def on_close():
        closed.append(True)

    await serve(FakeSocket([start, {"event": "stop"}]), provider, lambda *a: built.append(a), on_close)
    assert built == [] and closed == [True]


async def test_serve_stops_when_the_runner_says_the_call_is_over():
    h = Harness(replies=[{"reply": "Bye.", "ended": True}])
    speech = tone(1000) + silence(1000)
    frames = [media_message(speech[i:i + 3200]) for i in range(0, len(speech), 3200)]
    leftover = [media_message(silence(100)) for _ in range(500)]
    ws = FakeSocket([START, *frames, *leftover], delay=0.005)  # real-time-ish, so the worker can run
    await asyncio.wait_for(serve(ws, provider, lambda *a: h.runner, lambda: asyncio.sleep(0)), timeout=10)
    assert h.runner.finished
