"""
Celery application and task definitions.

Start the worker:
    celery -A worker.celery_app worker --loglevel=info

The worker requires Redis to be running (CELERY_BROKER_URL).
For local dev without Redis, invoke the task synchronously:
    from worker import process_video_task
    process_video_task.apply(args=[str(video_id)])
"""
import asyncio
import logging
import os
import sys
import uuid

# Celery's prefork pool workers are forked after the main process starts.
# Explicitly inserting the app root into sys.path here ensures all forked
# children can resolve 'services', 'config', 'models', etc. regardless of
# how the worker was launched (docker, direct CLI, etc.).
_ROOT = os.path.dirname(os.path.abspath(__file__))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from celery import Celery  # noqa: E402

from config import settings  # noqa: E402
from services.video_processor import process as _process  # noqa: E402

logger = logging.getLogger(__name__)

celery_app = Celery(
    "vaakya",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,           # re-queue if worker crashes mid-task
    task_reject_on_worker_lost=True,
)


@celery_app.task(bind=True, max_retries=3, name="vaakya.process_video")
def process_video_task(self, video_id: str) -> None:
    """Process a video through the AI pipeline.

    Retries up to 3 times with exponential backoff (30 s → 60 s → 120 s).
    The inner process() marks the Video record as 'failed' on unrecoverable
    errors; the retry fires only if process() itself raises unexpectedly
    (e.g. DB unreachable at task startup).
    """
    try:
        asyncio.run(_process(uuid.UUID(video_id)))
    except Exception as exc:
        logger.error(
            "process_video_task unhandled exception: video_id=%s error=%s",
            video_id,
            exc,
            exc_info=True,
        )
        countdown = 30 * (2 ** self.request.retries)  # 30 s, 60 s, 120 s
        raise self.retry(exc=exc, countdown=countdown)
