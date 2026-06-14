import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path

from config import settings

logger = logging.getLogger(__name__)


@dataclass
class TranscriptResult:
    text: str
    detected_language: str
    confidence: float = field(default=1.0)


class STTProvider(ABC):
    @abstractmethod
    async def transcribe(
        self, audio_path: str, language_hint: str | None = None
    ) -> TranscriptResult: ...


class MockSTTProvider(STTProvider):
    """Returns a fixed transcript — no network or file I/O.
    Switch STT_PROVIDER=openai to get real Whisper transcription.
    """

    async def transcribe(
        self, audio_path: str, language_hint: str | None = None
    ) -> TranscriptResult:
        return TranscriptResult(
            text="How do I book a GrabCar?",
            detected_language=language_hint or "en",
            confidence=0.95,
        )


class FasterWhisperSTTProvider(STTProvider):
    """Local Whisper transcription via faster-whisper (no API key, runs on CPU/GPU)."""

    def __init__(self) -> None:
        # Model loaded lazily on first transcription call to keep startup fast
        self._model = None

    def _get_model(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            logger.info(
                "Loading Faster-Whisper model: %s on %s (%s)",
                settings.FASTER_WHISPER_MODEL,
                settings.FASTER_WHISPER_DEVICE,
                settings.FASTER_WHISPER_COMPUTE_TYPE,
            )
            self._model = WhisperModel(
                settings.FASTER_WHISPER_MODEL,
                device=settings.FASTER_WHISPER_DEVICE,
                compute_type=settings.FASTER_WHISPER_COMPUTE_TYPE,
            )
            logger.info("Faster-Whisper model ready")
        return self._model

    async def transcribe(
        self, audio_path: str, language_hint: str | None = None
    ) -> TranscriptResult:
        import asyncio

        wav_path = await _to_wav(audio_path)

        def _run() -> TranscriptResult:
            model = self._get_model()
            kwargs = {"beam_size": 5, "vad_filter": True}
            if language_hint:
                kwargs["language"] = language_hint

            segments, info = model.transcribe(wav_path, **kwargs)
            text = " ".join(seg.text.strip() for seg in segments).strip()
            detected = info.language or language_hint or "en"
            logger.info(
                "Faster-Whisper: lang=%s  prob=%.2f  text=%r",
                detected, info.language_probability, text[:80],
            )
            return TranscriptResult(
                text=text or "(no speech detected)",
                detected_language=detected,
                confidence=round(info.language_probability, 3),
            )

        return await asyncio.to_thread(_run)


class OpenAISTTProvider(STTProvider):
    """Whisper STT via OpenAI API. Converts non-WAV audio to WAV first."""

    def __init__(self) -> None:
        from openai import AsyncOpenAI  # type: ignore[import]

        self._client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    async def transcribe(
        self, audio_path: str, language_hint: str | None = None
    ) -> TranscriptResult:
        wav_path = await _to_wav(audio_path)
        kwargs: dict = {"response_format": "verbose_json"}
        if language_hint:
            kwargs["language"] = language_hint

        with open(wav_path, "rb") as f:
            response = await self._client.audio.transcriptions.create(
                model="whisper-1", file=f, **kwargs
            )

        detected = getattr(response, "language", None) or language_hint or "en"
        return TranscriptResult(
            text=response.text,
            detected_language=detected,
            confidence=1.0,
        )


_PROVIDERS: dict[str, type[STTProvider]] = {
    "openai": OpenAISTTProvider,
    "faster-whisper": FasterWhisperSTTProvider,
    "mock": MockSTTProvider,
}

_provider: STTProvider | None = None


def get_stt_provider() -> STTProvider:
    global _provider
    if _provider is None:
        name = settings.STT_PROVIDER.lower()
        cls = _PROVIDERS.get(name)
        if cls is None:
            raise ValueError(f"Unknown STT_PROVIDER: {name!r}. Choose 'openai' or 'mock'.")
        _provider = cls()
        logger.info("STT provider: %s", name)
    return _provider


async def transcribe_audio(
    audio_path: str, language_hint: str | None = None
) -> TranscriptResult:
    """Transcribe an audio file; convert to WAV first if needed."""
    return await get_stt_provider().transcribe(audio_path, language_hint)


async def _to_wav(audio_path: str) -> str:
    """Convert any audio format to 16 kHz mono WAV for Whisper.
    Returns the input path unchanged if it is already a WAV file.
    """
    if Path(audio_path).suffix.lower() == ".wav":
        return audio_path
    from services.ffmpeg import extract_audio
    return await extract_audio(audio_path)
