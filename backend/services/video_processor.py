import logging
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import AsyncSessionFactory
from llm.provider import get_provider
from models.app import App
from models.kb_entry import KBEntry
from models.video import KBVersion, Video
from services import ffmpeg as ffmpeg_svc
from services.storage import storage
from services.translation import get_translation_provider
from services.vector_store import add_steps, get_or_create_collection

logger = logging.getLogger(__name__)


async def process(video_id: uuid.UUID) -> None:
    """Pipeline entry point. Creates its own DB session (called from BackgroundTasks)."""
    logger.info("Pipeline starting: video=%s", video_id)
    async with AsyncSessionFactory() as db:
        video = await db.get(Video, video_id)
        if not video:
            logger.error("Pipeline abort: video %s not found in DB", video_id)
            return
        try:
            await _run_pipeline(video, db)
        except Exception as exc:
            logger.error(
                "Pipeline failed: video=%s  error=%s", video_id, exc, exc_info=True
            )
            video.status = "failed"
            video.error_message = str(exc)[:1000]
            await db.commit()


async def _run_pipeline(video: Video, db: AsyncSession) -> None:
    video.status = "processing"
    await db.commit()

    audio_path: str | None = None
    frames_dir: Path | None = None

    try:
        # 1. Resolve video file to a local path (downloads from R2 if needed)
        logger.info("Pipeline: resolving video file  storage_key=%s", video.storage_path)
        video_path = await storage.get_local_path(video.storage_path)

        # 2. Extract mono 16 kHz WAV for Whisper
        logger.info("Pipeline: extracting audio")
        audio_path = await ffmpeg_svc.extract_audio(video_path)

        # 3. Extract frames at 2 fps for GPT-4o Vision
        logger.info("Pipeline: extracting frames at 2 fps")
        frame_paths = await ffmpeg_svc.extract_frames(video_path, fps=2.0)
        if frame_paths:
            frames_dir = Path(frame_paths[0]).parent
        logger.info("Pipeline: %d frames extracted", len(frame_paths))

        # 4. Transcribe audio with Whisper
        provider = get_provider()
        logger.info("Pipeline: transcribing audio  provider=%s", type(provider).__name__)
        transcript = await provider.transcribe(audio_path)
        logger.info("Pipeline: transcript  lang=%s  chars=%d", transcript.language, len(transcript.text))

        # 5. Analyse frames with GPT-4o Vision
        logger.info("Pipeline: analysing %d frames", len(frame_paths))
        frame_analyses = await provider.analyse_frames(frame_paths)

        # 6. Synthesise structured steps from transcript + frame analysis
        interaction_log = getattr(video, "interaction_log", None)
        logger.info("Pipeline: synthesising steps  dom_events=%d",
                    len(interaction_log.get("events", [])) if interaction_log else 0)
        steps = await provider.synthesise_steps(transcript, frame_analyses, interaction_log)
        if not steps:
            raise RuntimeError("Step synthesis produced no steps — check LLM provider response")
        logger.info("Pipeline: %d steps synthesised", len(steps))

        # 7. Embed all step instructions
        instructions = [s.instruction for s in steps]
        logger.info("Pipeline: embedding %d instructions", len(instructions))
        embeddings = await provider.embed(instructions)

        # 8. Create KB version record
        max_ver = await db.scalar(
            select(func.max(KBVersion.version_number)).where(KBVersion.app_id == video.app_id)
        )
        kb_version = KBVersion(
            app_id=video.app_id,
            video_id=video.id,
            version_number=(max_ver or 0) + 1,
            is_active=True,
        )
        db.add(kb_version)
        await db.flush()

        # 9. Store embeddings + metadata in ChromaDB (EN collection)
        collection_en = get_or_create_collection(video.app_id, "en")
        step_dicts = [{"instruction": s.instruction} for s in steps]
        chroma_meta_en = [
            {
                "step_number": s.step_number,
                "element_label": s.element_label or "",
                "screen_context": s.screen_context or "",
                "video_id": str(video.id),
                "lang": "en",
            }
            for s in steps
        ]
        chroma_ids_en = add_steps(collection_en, step_dicts, embeddings, chroma_meta_en)
        logger.info("Pipeline: %d docs stored in ChromaDB collection '%s'", len(chroma_ids_en), collection_en.name)

        # 9b. Translate + embed for Hindi and Tamil
        translator = get_translation_provider()
        multilingual: dict[str, dict] = {}  # lang -> {instructions, embeddings, chroma_ids}

        for lang in ("hi", "ta"):
            try:
                logger.info("Pipeline: translating %d instructions to '%s'", len(instructions), lang)
                translated = await translator.translate_batch(instructions, target_language=lang)
                logger.info("Pipeline: embedding translated instructions for '%s'", lang)
                translated_embeddings = await provider.embed(translated)
                collection_lang = get_or_create_collection(video.app_id, lang)
                lang_step_dicts = [{"instruction": t} for t in translated]
                lang_meta = [
                    {
                        "step_number": s.step_number,
                        "element_label": s.element_label or "",
                        "screen_context": s.screen_context or "",
                        "video_id": str(video.id),
                        "lang": lang,
                    }
                    for s in steps
                ]
                chroma_ids_lang = add_steps(collection_lang, lang_step_dicts, translated_embeddings, lang_meta)
                multilingual[lang] = {"instructions": translated, "chroma_ids": chroma_ids_lang}
                logger.info("Pipeline: %d docs stored in ChromaDB collection '%s'", len(chroma_ids_lang), collection_lang.name)
            except Exception as exc:
                logger.warning("Pipeline: multilingual ingestion failed for lang='%s': %s", lang, exc)

        # 10. Write KBEntry rows with chroma_doc_ids back-filled
        for i, (step, chroma_id_en) in enumerate(zip(steps, chroma_ids_en)):
            db.add(KBEntry(
                app_id=video.app_id,
                version_id=kb_version.id,
                step_number=step.step_number,
                instruction_en=step.instruction,
                instruction_hi=multilingual.get("hi", {}).get("instructions", [None] * (i + 1))[i],
                instruction_ta=multilingual.get("ta", {}).get("instructions", [None] * (i + 1))[i],
                element_label=step.element_label,
                screen_context=step.screen_context,
                chroma_doc_id_en=chroma_id_en,
                chroma_doc_id_hi=multilingual.get("hi", {}).get("chroma_ids", [None] * (i + 1))[i],
                chroma_doc_id_ta=multilingual.get("ta", {}).get("chroma_ids", [None] * (i + 1))[i],
            ))

        # 11. Mark video completed, point app at new KB version
        video.status = "completed"
        video.step_count = len(steps)
        video.completed_at = datetime.now(timezone.utc)

        app = await db.get(App, video.app_id)
        if app:
            app.active_version_id = kb_version.id

        await db.commit()
        logger.info(
            "Pipeline complete: video=%s  steps=%d  version=%d",
            video.id, len(steps), kb_version.version_number,
        )

    finally:
        # Clean up derived files; leave the original video in storage
        if audio_path:
            try:
                Path(audio_path).unlink(missing_ok=True)
            except Exception:
                pass
        if frames_dir and frames_dir.exists():
            try:
                shutil.rmtree(frames_dir, ignore_errors=True)
            except Exception:
                pass
