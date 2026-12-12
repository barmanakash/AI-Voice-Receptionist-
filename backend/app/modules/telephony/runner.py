"""Real-time phone call loop: caller audio in, receptionist audio out, with barge-in.

How one call works (one CallRunner per call, one WebSocket per call):

  media frames -> UtteranceSegmenter -> finished utterance -> queue
  worker task:   utterance -> speech-to-text -> agent turn -> text-to-speech -> audio frames out

The WebSocket read loop (serve) only does cheap work (speech detection), so it never stalls
while the slow steps (speech recognition, the model, speech synthesis) run in the worker.
When the caller starts talking while the receptionist is speaking, playback is cancelled and a
"clear" message tells the provider to drop audio it has not played yet (barge-in).

Not handled yet: transferring a call to a human, outbound calls, DTMF input.
"""
import asyncio
import logging
import re
import time
from dataclasses import dataclass
from typing import Awaitable, Callable

from app.modules.telephony.audio import (
    UtteranceSegmenter, chunk_pcm, pcm_to_wav, wav_to_pcm)
from app.modules.telephony.base import TelephonyProvider
from app.modules.telephony.exotel import SAMPLE_RATES

logger = logging.getLogger("voice_receptionist.telephony")

LEAD_SECONDS = 0.4  # how far ahead of real time audio may be sent (keeps "clear" effective)
_SENTENCE = re.compile(r"[^.!?।]+[.!?।]*")
_DEVANAGARI = re.compile(r"[\u0900-\u097F]")

# Fixed phrases the receptionist says outside the model's control.
PHRASES = {
    "en": {"still_there": "Are you still there?",
           "silent_goodbye": "I will end the call now. Goodbye.",
           "time_up": "We have reached the maximum call time. Goodbye.",
           "retry": "Sorry, I did not catch that. Could you say it again?",
           "trouble": "Sorry, I am having trouble right now. Please call again later. Goodbye."},
    "hi": {"still_there": "क्या आप अभी भी वहाँ हैं?",
           "silent_goodbye": "कॉल अब समाप्त की जा रही है। नमस्ते।",
           "time_up": "कॉल का अधिकतम समय पूरा हो गया है। नमस्ते।",
           "retry": "क्षमा करें, मैं समझ नहीं पाया। क्या आप फिर से बोल सकते हैं?",
           "trouble": "क्षमा करें, अभी कुछ समस्या आ रही है। कृपया बाद में फिर से कॉल करें। नमस्ते।"},
}


@dataclass
class Speech:
    """Blocking speech adapters (run in worker threads). Same shapes as voice/providers.py."""
    transcribe: Callable[[bytes, str | None], str]   # WAV bytes, language -> text
    synthesize: Callable[[str, str], bytes]          # text, language -> WAV bytes


@dataclass
class CallConfig:
    sample_rate: int
    language: str              # receptionist language: en | hi | auto
    greeting: str
    fallback: str
    max_seconds: int
    silence_prompt_seconds: int
    vad_threshold: float


class CallRunner:
    def __init__(self, *, send: Callable[[str], Awaitable[None]], provider: TelephonyProvider,
                 stream_id: str, config: CallConfig,
                 converse: Callable[[str], Awaitable[dict]], speech: Speech,
                 clock: Callable[[], float] = time.monotonic,
                 sleep: Callable[[float], Awaitable[None]] = asyncio.sleep):
        self._send, self._provider, self._stream_id = send, provider, stream_id
        self._config, self._converse, self._speech = config, converse, speech
        self._clock, self._sleep = clock, sleep
        self._say = PHRASES["hi" if config.language == "hi" else "en"]
        self.segmenter = UtteranceSegmenter(config.sample_rate, threshold=config.vad_threshold)
        self._queue: asyncio.Queue = asyncio.Queue()
        self._worker: asyncio.Task | None = None
        self._playback: asyncio.Future | None = None
        self._audio_end = 0.0     # clock time when everything sent so far will have been played
        self._seq = 0
        self._sent_ms = 0
        self._busy = False
        self._silences = 0
        self._failures = 0
        self._closing = False     # a goodbye is queued or playing: ignore the caller from now on
        self._started_at = clock()
        self._last_activity = self._started_at
        self.finished = False

    # ---- lifecycle -------------------------------------------------------------------
    def start(self) -> None:
        self._queue.put_nowait(("say", self._config.greeting))
        self._worker = asyncio.ensure_future(self._run())

    async def close(self) -> None:
        self._closing = True
        tasks = [t for t in (self._playback, self._worker) if t is not None]
        for task in tasks:
            if not task.done():
                task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

    # ---- inbound audio ---------------------------------------------------------------
    async def on_audio(self, pcm: bytes) -> None:
        if self._closing:
            return
        for event in self.segmenter.feed(pcm):
            if event[0] == "start":
                self._silences = 0
                await self._barge_in()
            else:
                self._last_activity = self._clock()
                self._queue.put_nowait(("utterance", event[1]))

    async def _barge_in(self) -> None:
        playback = self._playback
        if playback is None or playback.done():
            return
        playback.cancel()
        self._audio_end = self._clock()
        await self._send(self._provider.clear_message(self._stream_id))

    async def tick(self) -> None:
        """Time-based rules: maximum call length and silence. Called on every stream event."""
        if self._closing or self.finished:
            return
        now = self._clock()
        if now - self._started_at >= self._config.max_seconds:
            self._closing = True
            self._queue.put_nowait(("final", self._say["time_up"]))
            return
        idle = (not self._busy and self._queue.empty() and self._playback is None
                and not self.segmenter.in_speech)
        if idle and now - self._last_activity >= self._config.silence_prompt_seconds:
            self._silences += 1
            self._last_activity = now
            if self._silences >= 2:
                self._closing = True
                self._queue.put_nowait(("final", self._say["silent_goodbye"]))
            else:
                self._queue.put_nowait(("say", self._say["still_there"]))

    # ---- worker ----------------------------------------------------------------------
    async def _run(self) -> None:
        while not self.finished:
            kind, value = await self._queue.get()
            self._busy = True
            try:
                if kind == "say":
                    await self._speak(value)
                elif kind == "final":
                    await self._speak(value)
                    self.finished = True
                else:
                    await self._turn(value)
            except asyncio.CancelledError:
                raise
            except Exception:  # noqa: BLE001 - e.g. the socket closed while sending
                logger.exception("Call turn failed")
                self.finished = True
            finally:
                self._busy = False

    async def _turn(self, pcm: bytes) -> None:
        language = self._config.language if self._config.language in ("en", "hi") else None
        try:
            text = await asyncio.to_thread(
                self._speech.transcribe, pcm_to_wav(pcm, self._config.sample_rate), language)
        except Exception:  # noqa: BLE001
            logger.exception("Speech recognition failed")
            await self._failed()
            return
        text = (text or "").strip()
        if not text:
            return  # noise, not speech
        self._silences = 0
        try:
            turn = await self._converse(text)
        except Exception:  # noqa: BLE001
            logger.exception("Agent turn failed")
            await self._failed()
            return
        self._failures = 0
        ended = bool(turn.get("ended"))
        self._closing = ended  # let the goodbye finish without interruption
        await self._speak(turn["reply"])
        if ended:
            self.finished = True

    async def _failed(self) -> None:
        self._failures += 1
        if self._failures >= 2:
            self._closing = True
            await self._speak(self._say["trouble"])
            self.finished = True
        else:
            await self._speak(self._config.fallback or self._say["retry"])

    # ---- outbound audio --------------------------------------------------------------
    async def _speak(self, text: str) -> None:
        playback = asyncio.ensure_future(self._play(text))
        self._playback = playback
        try:
            await playback
        except asyncio.CancelledError:
            task = asyncio.current_task()
            if task is not None and task.cancelling():
                playback.cancel()  # the whole call is shutting down
                raise
            # otherwise only the playback was cancelled: the caller interrupted
        finally:
            self._playback = None
            self._last_activity = self._clock()

    async def _play(self, text: str) -> None:
        for sentence in (s.strip() for s in _SENTENCE.findall(text)):
            if not sentence:
                continue
            pcm = await asyncio.to_thread(self._render, sentence)
            for piece in chunk_pcm(pcm):
                lead = self._audio_end - self._clock()
                if lead > LEAD_SECONDS:
                    await self._sleep(lead - LEAD_SECONDS)
                self._seq += 1
                await self._send(self._provider.audio_message(
                    self._stream_id, piece, self._seq, self._sent_ms))
                seconds = len(piece) / 2 / self._config.sample_rate
                self._sent_ms += int(seconds * 1000)
                self._audio_end = max(self._audio_end, self._clock()) + seconds
        # Stay "speaking" until the audio has actually played, so interruptions still count.
        await self._sleep(max(0.0, self._audio_end - self._clock()))

    def _render(self, sentence: str) -> bytes:
        """Blocking: text to PCM at the call's sample rate (runs in a worker thread)."""
        language = "hi" if _DEVANAGARI.search(sentence) else "en"
        return wav_to_pcm(self._speech.synthesize(sentence, language), self._config.sample_rate)


async def serve(ws, provider: TelephonyProvider,
                build_runner: Callable[[str, int], CallRunner],
                on_close: Callable[[], Awaitable[None]]) -> None:
    """Drives one call from the provider's WebSocket until it ends.

    build_runner(stream_id, sample_rate) is called once, when the provider's "start" message
    arrives. on_close always runs at the end (it marks the call record as completed).
    """
    runner: CallRunner | None = None
    try:
        while True:
            message = await ws.receive()
            if message["type"] == "websocket.disconnect":
                break
            raw = message.get("text")
            if raw is None:
                raw = (message.get("bytes") or b"").decode("utf-8", "ignore")
            event = provider.parse_event(raw)
            if event.kind == "start" and runner is None:
                rate = event.sample_rate or 8000  # the provider's documented default
                if rate not in SAMPLE_RATES or not event.stream_id:
                    logger.warning("Unsupported stream start (rate=%s)", rate)
                    break
                runner = build_runner(event.stream_id, rate)
                runner.start()
            elif event.kind == "media" and runner is not None:
                await runner.on_audio(event.pcm)
            elif event.kind == "stop":
                break
            if runner is not None:
                await runner.tick()
                if runner.finished:
                    break
    finally:
        if runner is not None:
            await runner.close()
        try:
            await on_close()
        except Exception:  # noqa: BLE001
            logger.exception("Could not close the call record")
