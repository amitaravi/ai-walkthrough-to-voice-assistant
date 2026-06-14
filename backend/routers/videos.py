import json
import logging
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from config import settings
from database import get_db
from middleware.auth import require_api_key
from models.app import App
from models.video import Video
from schemas.video import VideoListItem, VideoStatusResponse, VideoUploadResponse
from services.storage import storage
from worker import process_video_task

logger = logging.getLogger(__name__)

router = APIRouter(tags=["videos"])

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".webm"}


async def _get_app(app_id: uuid.UUID, db: AsyncSession) -> App:
    app = await db.get(App, app_id)
    if not app or app.is_deleted:
        raise HTTPException(404, f"App {app_id} not found")
    return app


@router.post(
    "/apps/{app_id}/videos/upload",
    response_model=VideoUploadResponse,
    status_code=202,
)
async def upload_video(
    app_id: uuid.UUID,
    video_file: UploadFile,
    interaction_log: str | None = Form(default=None),
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
) -> VideoUploadResponse:
    await _get_app(app_id, db)

    ext = Path(video_file.filename or "").suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            400,
            f"Unsupported format '{ext}'. Accepted: MP4, MOV, WebM.",
        )

    data = await video_file.read()
    size_mb = len(data) / (1024 * 1024)
    if size_mb > settings.MAX_VIDEO_SIZE_MB:
        raise HTTPException(
            413,
            f"File is {size_mb:.1f} MB — limit is {settings.MAX_VIDEO_SIZE_MB} MB.",
        )

    log_data = None
    if interaction_log:
        try:
            log_data = json.loads(interaction_log)
        except json.JSONDecodeError:
            logger.warning("Received invalid interaction_log JSON — ignoring")

    video = Video(
        app_id=app_id,
        original_filename=video_file.filename,
        file_size_bytes=len(data),
        status="queued",
        interaction_log=log_data,
    )
    db.add(video)
    await db.flush()

    # Store file and record the storage key (not a filesystem path)
    storage_key = f"videos/{app_id}/{video.id}/original{ext}"
    await storage.save(data, storage_key)
    video.storage_path = storage_key

    await db.commit()
    logger.info(
        "Video queued: id=%s  app=%s  file=%s  size=%.1f MB",
        video.id,
        app_id,
        video_file.filename,
        size_mb,
    )

    process_video_task.delay(str(video.id))

    return VideoUploadResponse(
        video_id=video.id,
        status="queued",
        message="Video accepted and queued for processing.",
    )


@router.get(
    "/apps/{app_id}/videos/{video_id}/status",
    response_model=VideoStatusResponse,
)
async def video_status(
    app_id: uuid.UUID,
    video_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
) -> VideoStatusResponse:
    video = await db.get(Video, video_id)
    if not video or video.app_id != app_id:
        raise HTTPException(404, f"Video {video_id} not found")
    return VideoStatusResponse.model_validate(video)


@router.get(
    "/apps/{app_id}/videos",
    response_model=list[VideoListItem],
)
async def list_videos(
    app_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    _: None = Depends(require_api_key),
) -> list[VideoListItem]:
    await _get_app(app_id, db)
    result = await db.execute(
        select(Video)
        .where(Video.app_id == app_id)
        .order_by(Video.created_at.desc())
    )
    videos = result.scalars().all()
    return [VideoListItem.model_validate(v) for v in videos]
