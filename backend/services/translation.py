import logging
from abc import ABC, abstractmethod

from config import settings

logger = logging.getLogger(__name__)


class TranslationProvider(ABC):
    @abstractmethod
    async def translate_text(
        self, text: str, target_language: str, source_language: str = "en"
    ) -> str: ...

    @abstractmethod
    async def translate_batch(
        self, texts: list[str], target_language: str, source_language: str = "en"
    ) -> list[str]: ...


class MockTranslationProvider(TranslationProvider):
    """Appends a language tag suffix — no network calls, safe for offline dev and tests."""

    _SUFFIXES: dict[str, str] = {"hi": "[HI]", "ta": "[TA]"}

    async def translate_text(
        self, text: str, target_language: str, source_language: str = "en"
    ) -> str:
        suffix = self._SUFFIXES.get(target_language, f"[{target_language.upper()}]")
        return f"{text} {suffix}"

    async def translate_batch(
        self, texts: list[str], target_language: str, source_language: str = "en"
    ) -> list[str]:
        suffix = self._SUFFIXES.get(target_language, f"[{target_language.upper()}]")
        return [f"{t} {suffix}" for t in texts]


class DeepTranslatorProvider(TranslationProvider):
    """Free translation via deep-translator (uses Google Translate public endpoint).

    No API key or billing account required. pip install deep-translator
    Requires internet access.
    """

    async def translate_text(
        self, text: str, target_language: str, source_language: str = "en"
    ) -> str:
        import asyncio
        from deep_translator import GoogleTranslator  # type: ignore[import]

        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(
            None,
            lambda: GoogleTranslator(source=source_language, target=target_language).translate(text),
        )

    async def translate_batch(
        self, texts: list[str], target_language: str, source_language: str = "en"
    ) -> list[str]:
        import asyncio
        from deep_translator import GoogleTranslator  # type: ignore[import]

        translator = GoogleTranslator(source=source_language, target=target_language)
        loop = asyncio.get_running_loop()
        results = await loop.run_in_executor(None, lambda: translator.translate_batch(texts))
        return results


_PROVIDERS: dict[str, type[TranslationProvider]] = {
    "deeptranslator": DeepTranslatorProvider,
    "mock": MockTranslationProvider,
}

_provider: TranslationProvider | None = None


def get_translation_provider() -> TranslationProvider:
    global _provider
    if _provider is None:
        name = settings.TRANSLATION_PROVIDER.lower()
        cls = _PROVIDERS.get(name)
        if cls is None:
            raise ValueError(f"Unknown TRANSLATION_PROVIDER: {name!r}. Choose 'deeptranslator' or 'mock'.")
        _provider = cls()
        logger.info("Translation provider: %s", name)
    return _provider
