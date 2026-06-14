import logging
import uuid

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.auth import require_api_key
from models.kb_entry import KBEntry
from models.query import Query

logger = logging.getLogger(__name__)

router = APIRouter(tags=["analytics"], dependencies=[Depends(require_api_key)])


@router.get("/apps/{app_id}/analytics/overview")
async def analytics_overview(
    app_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    total_queries = await db.scalar(
        select(func.count()).select_from(Query).where(Query.app_id == app_id)
    ) or 0

    answered = await db.scalar(
        select(func.count())
        .select_from(Query)
        .where(Query.app_id == app_id, Query.was_answered.is_(True))
    ) or 0

    avg_latency_raw = await db.scalar(
        select(func.avg(Query.latency_ms)).where(Query.app_id == app_id)
    )
    avg_latency_ms = round(avg_latency_raw) if avg_latency_raw is not None else 0

    top_q_result = await db.execute(
        select(Query.input_text, func.count().label("cnt"))
        .where(Query.app_id == app_id, Query.input_text.isnot(None))
        .group_by(Query.input_text)
        .order_by(func.count().desc())
        .limit(5)
    )
    top_questions = [
        {"query": row.input_text, "count": row.cnt} for row in top_q_result
    ]

    kb_count = await db.scalar(
        select(func.count())
        .select_from(KBEntry)
        .where(KBEntry.app_id == app_id, KBEntry.is_deleted.is_(False))
    ) or 0

    stale_count = await db.scalar(
        select(func.count())
        .select_from(KBEntry)
        .where(
            KBEntry.app_id == app_id,
            KBEntry.is_stale.is_(True),
            KBEntry.is_deleted.is_(False),
        )
    ) or 0

    return {
        "total_queries": total_queries,
        "answered_queries": answered,
        "unanswered_queries": total_queries - answered,
        "top_questions": top_questions,
        "avg_latency_ms": avg_latency_ms,
        "kb_entry_count": kb_count,
        "stale_entry_count": stale_count,
    }
