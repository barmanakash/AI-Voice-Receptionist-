"""Speech-to-text and text-to-speech adapters.

The agent only sees text, so a vendor can be swapped by adding a class here.
Libraries are imported lazily: the API still starts without the voice packages.
Note: piper-tts is GPL-licensed; review this before distributing a commercial product.
"""
import io
import wave
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from app.core.config import get_settings


class STTProvider(Protocol):
    def transcribe(self, audio: bytes, language: str) -> str: ...


class TTSProvider(Protocol):
    def synthesize(self, text: str, language: str) -> bytes: ...  # WAV bytes


class FasterWhisperSTT:
    def __init__(self, model: str):
        from faster_whisper import WhisperModel

        self.model = WhisperModel(model, device="cpu", compute_type="int8")

    def transcribe(self, audio: bytes, language: str) -> str:
        segments, _ = self.model.transcribe(io.BytesIO(audio), language=language, vad_filter=True)
        return " ".join(s.text.strip() for s in segments).strip()


class PiperTTS:
    def __init__(self, voice_dir: str, voices: dict[str, str]):
        from piper import PiperVoice

        self.voices = {
            lang: PiperVoice.load(str(Path(voice_dir) / f"{name}.onnx"))
            for lang, name in voices.items()
        }

    def synthesize(self, text: str, language: str) -> bytes:
        buffer = io.BytesIO()
        with wave.open(buffer, "wb") as wav_file:
            self.voices[language].synthesize_wav(text, wav_file)
        return buffer.getvalue()


@lru_cache
def get_stt() -> STTProvider:
    settings = get_settings()
    if settings.stt_provider != "faster_whisper":
        raise RuntimeError(f"Unsupported STT_PROVIDER: {settings.stt_provider}")
    return FasterWhisperSTT(settings.stt_model)


@lru_cache
def get_tts() -> TTSProvider:
    settings = get_settings()
    if settings.tts_provider != "piper":
        raise RuntimeError(f"Unsupported TTS_PROVIDER: {settings.tts_provider}")
    return PiperTTS(settings.piper_voice_dir,
                    {"en": settings.piper_voice_en, "hi": settings.piper_voice_hi})
