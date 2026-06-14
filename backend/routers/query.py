import logging
import time
import uuid
from pathlib import Path

import aiofiles
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.auth import require_api_key
from models.app import App
from models.org import Organisation
from models.query import Query
from schemas.query import QueryRequest, QueryResponse, VoiceQueryResponse
from services.language import detect_language
from services.rag import query_knowledge_base
from services.stt import transcribe_audio
from services.storage import storage
from services.tts import synthesize_and_store

logger = logging.getLogger(__name__)

router = APIRouter(tags=["query"])

_ALLOWED_AUDIO_EXTS = {".wav", ".webm", ".ogg", ".mp3", ".m4a"}


@router.post("/apps/{app_id}/query/text", response_model=QueryResponse)
async def query_text(
    app_id: uuid.UUID,
    body: QueryRequest,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
) -> QueryResponse:
    result = await query_knowledge_base(
        app_id=app_id,
        query_text=body.query,
        language=body.language,
    )

    record = Query(
        app_id=app_id,
        input_text=body.query,
        input_language=body.language,
        response_text=result.response_text,
        matched_step_ids=result.chroma_doc_ids,
        steps_matched_count=len(result.steps_matched),
        was_answered=result.was_answered,
        latency_ms=result.latency_ms,
    )
    db.add(record)
    await db.commit()

    logger.info(
        "Query logged: id=%s  app=%s  answered=%s  latency=%d ms",
        record.id, app_id, result.was_answered, result.latency_ms,
    )

    return QueryResponse(
        query_id=record.id,
        response_text=result.response_text,
        steps_matched=result.steps_matched,
        language=body.language,
        latency_ms=result.latency_ms,
    )


@router.post("/apps/{app_id}/query/voice", response_model=VoiceQueryResponse)
async def query_voice(
    app_id: uuid.UUID,
    audio_file: UploadFile = File(...),
    language: str | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
) -> VoiceQueryResponse:
    t0 = time.monotonic()

    # Validate extension
    ext = Path(audio_file.filename or "audio.webm").suffix.lower() or ".webm"
    if ext not in _ALLOWED_AUDIO_EXTS:
        raise HTTPException(400, f"Unsupported audio format '{ext}'.")

    audio_data = await audio_file.read()
    if not audio_data:
        raise HTTPException(400, "Audio file is empty.")

    # Save to temp for STT processing
    query_id = uuid.uuid4()
    temp_path = f"/tmp/vaakya/voice/{query_id}/input{ext}"
    Path(temp_path).parent.mkdir(parents=True, exist_ok=True)
    async with aiofiles.open(temp_path, "wb") as f:
        await f.write(audio_data)

    # Transcribe
    transcript = await transcribe_audio(temp_path, language_hint=language)
    logger.info(
        "Voice STT: query=%s  lang=%s  text=%r",
        query_id, transcript.detected_language, transcript.text[:80],
    )

    # Language resolution: explicit param > Whisper detection > langdetect > org default
    if language and language in ("en", "hi", "ta"):
        effective_lang = language
    elif transcript.detected_language in ("en", "hi", "ta"):
        effective_lang = transcript.detected_language
    else:
        # Try langdetect on the transcript text, then fall back to org.primary_language
        effective_lang = detect_language(transcript.text)
        if effective_lang == "en":
            app = await db.get(App, app_id)
            if app:
                org = await db.get(Organisation, app.org_id)
                if org and org.primary_language in ("en", "hi", "ta"):
                    effective_lang = org.primary_language

    # Store input audio
    audio_input_key = f"audio_inputs/{app_id}/{query_id}/input{ext}"
    await storage.save(audio_data, audio_input_key)

    # RAG query
    rag_result = await query_knowledge_base(app_id, transcript.text, effective_lang)

    # Synthesize response audio and store
    response_audio_key = f"audio/{app_id}/responses/{query_id}/{effective_lang}.mp3"
    await synthesize_and_store(rag_result.response_text, effective_lang, response_audio_key)
    audio_url = await storage.get_url(response_audio_key, expiry_seconds=3600)

    latency_ms = int((time.monotonic() - t0) * 1000)

    record = Query(
        id=query_id,
        app_id=app_id,
        input_text=transcript.text,
        input_language=effective_lang,
        audio_input_r2_key=audio_input_key,
        response_text=rag_result.response_text,
        response_audio_r2_key=response_audio_key,
        matched_step_ids=rag_result.chroma_doc_ids,
        steps_matched_count=len(rag_result.steps_matched),
        was_answered=rag_result.was_answered,
        latency_ms=latency_ms,
    )
    db.add(record)
    await db.commit()

    logger.info(
        "Voice query logged: id=%s  lang=%s  answered=%s  latency=%d ms",
        query_id, effective_lang, rag_result.was_answered, latency_ms,
    )

    # Clean up temp file (non-fatal)
    try:
        Path(temp_path).unlink(missing_ok=True)
    except Exception:
        pass

    return VoiceQueryResponse(
        query_id=record.id,
        transcribed_text=transcript.text,
        response_text=rag_result.response_text,
        audio_url=audio_url,
        steps_matched=rag_result.steps_matched,
        detected_language=effective_lang,
        latency_ms=latency_ms,
    )


@router.get("/apps/{app_id}/queries")
async def list_queries(
    app_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
) -> list[dict]:
    result = await db.execute(
        select(Query)
        .where(Query.app_id == app_id)
        .order_by(Query.created_at.desc())
        .limit(50)
    )
    queries = result.scalars().all()
    return [
        {
            "id": str(q.id),
            "input_text": q.input_text,
            "language": q.input_language,
            "was_answered": q.was_answered,
            "steps_matched_count": q.steps_matched_count,
            "latency_ms": q.latency_ms,
            "created_at": q.created_at.isoformat(),
        }
        for q in queries
    ]
