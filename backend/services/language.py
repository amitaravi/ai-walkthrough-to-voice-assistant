import logging

logger = logging.getLogger(__name__)

_SUPPORTED = {"en", "hi", "ta"}


def detect_language(text: str) -> str:
    """Return ISO 639-1 language code for text, falling back to 'en'.

    Only returns codes in _SUPPORTED; anything else maps to 'en'.
    """
    if not text or not text.strip():
        return "en"
    try:
        from langdetect import detect  # type: ignore[import]

        code = detect(text)
        if code in _SUPPORTED:
            return code
        logger.debug("langdetect returned unsupported code %r — using en", code)
        return "en"
    except Exception as exc:
        logger.debug("langdetect failed: %s — using en", exc)
        return "en"
