from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://vaakya:vaakya@localhost:5432/vaakya"

    # OpenAI
    OPENAI_API_KEY: str = ""

    # LLM provider: 'openai' or 'mock'
    LLM_PROVIDER: str = "mock"

    # Storage
    STORAGE_BACKEND: str = "local"
    LOCAL_STORAGE_PATH: str = "/tmp/vaakya"
    # HTTP URL prefix for local storage files (served by the backend at /storage).
    # Keep this relative ("/storage") so it routes through the Vite proxy in dev.
    LOCAL_STORAGE_URL: str = "/storage"

    # Celery / Redis
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/0"

    # Translation provider: 'deeptranslator' (free, no key) | 'mock'
    TRANSLATION_PROVIDER: str = "deeptranslator"

    # TTS provider: 'edge' (free, Microsoft Edge Neural voices) | 'mock'
    TTS_PROVIDER: str = "edge"

    # STT provider: 'openai', 'faster-whisper', or 'mock'
    STT_PROVIDER: str = "mock"

    # Faster-Whisper local model settings (used when STT_PROVIDER=faster-whisper)
    FASTER_WHISPER_MODEL: str = "base"       # tiny | base | small | medium | large-v2 | large-v3
    FASTER_WHISPER_DEVICE: str = "cpu"       # cpu | cuda
    FASTER_WHISPER_COMPUTE_TYPE: str = "int8"  # int8 (fast CPU) | float16 (GPU)

    # Groq — text + vision (free tier, no credit card. console.groq.com)
    GROQ_API_KEY: str = ""
    GROQ_TEXT_MODEL: str = "llama-3.1-8b-instant"
    GROQ_VISION_MODEL: str = "meta-llama/llama-4-scout-17b-16e-instruct"

    # OpenRouter — kept for future use
    OPENROUTER_API_KEY: str = ""

    # BAAI BGE embeddings via fastembed (used when LLM_PROVIDER=openrouter)
    BGE_MODEL: str = "BAAI/bge-small-en-v1.5"  # small=384d | base=768d | large=1024d | bge-m3=1024d multilingual

    # RAG similarity threshold — lower for smaller embedding models
    # BGE-small: 0.45–0.55  |  BGE-large / OpenAI: 0.65–0.75
    RAG_SIMILARITY_THRESHOLD: float = 0.5

    # Email / SMTP (stale notifications)
    # Works with any SMTP provider: Gmail app-password, Mailtrap, Brevo free tier, etc.
    # Leave SMTP_HOST empty to disable email sending entirely.
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM: str = "noreply@vaakya.app"

    # Cloudflare R2
    CF_ACCOUNT_ID: str = ""
    CF_R2_ACCESS_KEY: str = ""
    CF_R2_SECRET_KEY: str = ""
    CF_R2_BUCKET: str = "vaakya-media"
    CF_R2_PUBLIC_URL: str = ""  # e.g. https://pub-xxx.r2.dev

    # ChromaDB
    CHROMA_MODE: str = "embedded"       # 'embedded' | 'http' | 'ephemeral' (tests)
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8001
    CHROMA_PERSIST_PATH: str = "/tmp/vaakya/chroma"
    CHROMA_COLLECTION_PREFIX: str = "vaakya_app_"

    # Security
    SECRET_KEY: str = "dev-secret-key-change-in-production"
    DEV_API_KEY: str = "vaakya-dev-key"          # hardcoded Phase 1 key
    SEED_ORG_API_KEY: str = "vaakya-demo-key-local"

    # FFmpeg binary — set to full path if 'ffmpeg' is not in uvicorn's PATH
    FFMPEG_BINARY: str = "ffmpeg"

    # Ollama (local open-source models) — only used when LLM_PROVIDER=ollama
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_TEXT_MODEL: str = "llama3.2"       # text generation + step synthesis
    OLLAMA_VISION_MODEL: str = "llava"         # frame analysis (vision)
    OLLAMA_EMBED_MODEL: str = "nomic-embed-text"  # embeddings (768-dim)
    OLLAMA_WHISPER_MODEL: str = "base"         # local Whisper: tiny|base|small|medium|large-v3

    # Upload limits
    MAX_VIDEO_SIZE_MB: int = 500
    MAX_VIDEO_DURATION_MINS: int = 20

    # Application
    APP_ENV: str = "development"
    FRONTEND_URL: str = "http://localhost:5173"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings: Settings = get_settings()
