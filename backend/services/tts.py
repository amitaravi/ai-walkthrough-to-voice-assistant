import io
import logging
import wave
from abc import ABC, abstractmethod

from config import settings
from services.storage import storage

logger = logging.getLogger(__name__)

# Google Cloud TTS Neural2 voices for Indian languages
VOICE_MAP: dict[str, str] = {
    "en": "en-IN-Neural2-A",
    "hi": "hi-IN-Neural2-A",
    "ta": "ta-IN-Neural2-A",
}


class TTSProvider(ABC):
    @abstractmethod
    async def synthesize(self, text: str, language: str) -> bytes:
        """Return audio bytes (MP3 for Google, WAV for mock)."""
        ...


class MockTTSProvider(TTSProvider):
    """Returns a silent WAV clip — no network calls, safe for offline dev and tests."""

    async def synthesize(self, text: str, language: str) -> bytes:
        return _silent_wav()


class EdgeTTSProvider(TTSProvider):
    """Microsoft Edge TTS — free, no API key, MP3 output.

    Uses the same neural voices as Microsoft Edge browser read-aloud.
    Requires internet access. pip install edge-tts
    """

    # Microsoft Edge Neural voices for Indian languages
    _VOICES: dict[str, str] = {
        "en": "en-IN-NeerjaNeural",
        "hi": "hi-IN-SwaraNeural",
        "ta": "ta-IN-PallaviNeural",
    }

    async def synthesize(self, text: str, language: str) -> bytes:
        import edge_tts  # type: ignore[import]

        voice = self._VOICES.get(language, self._VOICES["en"])
        communicate = edge_tts.Communicate(text=text, voice=voice)
        audio_chunks: list[bytes] = []
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_chunks.append(chunk["data"])
        return b"".join(audio_chunks)


_PROVIDERS: dict[str, type[TTSProvider]] = {
    "edge": EdgeTTSProvider,
    "mock": MockTTSProvider,
}

_provider: TTSProvider | None = None


def get_tts_provider() -> TTSProvider:
    global _provider
    if _provider is None:
        name = settings.TTS_PROVIDER.lower()
        cls = _PROVIDERS.get(name)
        if cls is None:
            raise ValueError(f"Unknown TTS_PROVIDER: {name!r}. Choose 'edge' or 'mock'.")
        _provider = cls()
        logger.info("TTS provider: %s", name)
    return _provider


async def synthesize_and_store(text: str, language: str, r2_key: str) -> str:
    """Synthesize audio and persist to storage; return the storage key."""
    provider = get_tts_provider()
    audio_bytes = await provider.synthesize(text, language)
    await storage.save(audio_bytes, r2_key)
    logger.info("TTS stored: lang=%s  key=%s  bytes=%d", language, r2_key, len(audio_bytes))
    return r2_key


def _silent_wav(duration_ms: int = 1000) -> bytes:
    """Generate a minimal silent WAV clip using only stdlib."""
    sample_rate = 8000
    num_samples = sample_rate * duration_ms // 1000
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(bytes(num_samples * 2))
    return buf.getvalue()
