import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from config import settings
from database import engine
from middleware.auth import ApiKeyMiddleware
from routers.analytics import router as analytics_router
from routers.apps import router as apps_router
from routers.kb import router as kb_router
from routers.query import router as query_router
from routers.videos import router as videos_router

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info(
        "Vaakya starting — env=%s  llm=%s  storage=%s",
        settings.APP_ENV,
        settings.LLM_PROVIDER,
        settings.STORAGE_BACKEND,
    )
    yield
    logger.info("Vaakya shutting down")
    await engine.dispose()


app = FastAPI(
    title="Vaakya API",
    description="Upload a video. Any app gets a voice assistant.",
    version="1.0.0",
    lifespan=lifespan,
)

# Middleware — order matters: CORS must wrap ApiKey so OPTIONS pre-flight passes.
# In development we allow all origins (includes chrome-extension://* from the
# Vaakya Recorder extension). In production, restrict to known domains.
_cors_origins: list[str] = (
    ["*"]
    if settings.APP_ENV == "development"
    else [settings.FRONTEND_URL, "http://localhost:5173"]
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    # allow_credentials cannot be True when allow_origins=["*"] — use False in dev
    # (API key auth is the security boundary; credentials=True is only for cookies)
    allow_credentials=(settings.APP_ENV != "development"),
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(ApiKeyMiddleware)

app.include_router(videos_router)
app.include_router(query_router)
app.include_router(apps_router)
app.include_router(kb_router)
app.include_router(analytics_router)


@app.get("/health", tags=["meta"])
async def health():
    return {
        "status": "ok",
        "env": settings.APP_ENV,
        "llm_provider": settings.LLM_PROVIDER,
    }


# ── Local storage file server (development / STORAGE_BACKEND=local only) ──────
# Serves files written to LOCAL_STORAGE_PATH at GET /storage/{key}.
# Detects real content type from magic bytes so mock WAV stored as .mp3 plays.

_MAGIC_TYPES: list[tuple[bytes, str]] = [
    (b"RIFF", "audio/wav"),
    (b"ID3",  "audio/mpeg"),
    (b"\xff\xfb", "audio/mpeg"),
    (b"\xff\xf3", "audio/mpeg"),
    (b"\xff\xf2", "audio/mpeg"),
    (b"fLaC", "audio/flac"),
    (b"OggS", "audio/ogg"),
]


def _detect_media_type(path: Path) -> str:
    try:
        header = path.read_bytes()[:8]
        for magic, mime in _MAGIC_TYPES:
            if header.startswith(magic):
                return mime
    except OSError:
        pass
    suffix = path.suffix.lower()
    return {"mp3": "audio/mpeg", "wav": "audio/wav", "ogg": "audio/ogg",
            "mp4": "video/mp4", "webm": "audio/webm"}.get(suffix.lstrip("."),
            "application/octet-stream")


@app.get("/storage/{file_path:path}", tags=["storage"], include_in_schema=False)
async def serve_local_storage(file_path: str):
    """Serve files from local storage over HTTP (dev/local backend only)."""
    base = Path(settings.LOCAL_STORAGE_PATH).resolve()
    target = (base / file_path).resolve()
    # Guard against path traversal
    if not str(target).startswith(str(base)):
        raise HTTPException(403, "Forbidden")
    if not target.exists() or not target.is_file():
        raise HTTPException(404, "File not found")
    return FileResponse(target, media_type=_detect_media_type(target))
