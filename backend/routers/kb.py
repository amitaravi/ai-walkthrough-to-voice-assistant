import logging
import uuid
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import update as sa_update, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.auth import require_api_key
from models.app import App
from models.kb_entry import KBEntry
from models.org import Organisation
from models.video import KBVersion, Video
from schemas.kb import KBEntryResponse
from services.email import send_stale_notification


class KBVersionResponse(BaseModel):
    id: uuid.UUID
    version_number: int
    is_active: bool
    created_at: datetime
    step_count: int | None
    video_filename: str | None

    model_config = {"from_attributes": True}

logger = logging.getLogger(__name__)

router = APIRouter(tags=["kb"], dependencies=[Depends(require_api_key)])


@router.get("/apps/{app_id}/kb", response_model=list[KBEntryResponse])
async def list_kb(
    app_id: uuid.UUID,
    offset: int = 0,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
) -> list[KBEntryResponse]:
    result = await db.execute(
        select(KBEntry)
        .where(KBEntry.app_id == app_id, KBEntry.is_deleted.is_(False))
        .order_by(KBEntry.step_number)
        .offset(offset)
        .limit(limit)
    )
    return [KBEntryResponse.model_validate(e) for e in result.scalars().all()]


@router.get("/apps/{app_id}/kb/{entry_id}", response_model=KBEntryResponse)
async def get_kb_entry(
    app_id: uuid.UUID,
    entry_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> KBEntryResponse:
    entry = await db.get(KBEntry, entry_id)
    if not entry or entry.app_id != app_id or entry.is_deleted:
        raise HTTPException(404, f"KB entry {entry_id} not found")
    return KBEntryResponse.model_validate(entry)


@router.delete("/apps/{app_id}/kb/{entry_id}", status_code=204)
async def delete_kb_entry(
    app_id: uuid.UUID,
    entry_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    entry = await db.get(KBEntry, entry_id)
    if not entry or entry.app_id != app_id or entry.is_deleted:
        raise HTTPException(404, f"KB entry {entry_id} not found")
    entry.is_deleted = True
    await db.commit()
    logger.info("KB entry soft-deleted: %s", entry_id)


@router.get("/apps/{app_id}/kb/versions", response_model=list[KBVersionResponse])
async def list_kb_versions(
    app_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[KBVersionResponse]:
    result = await db.execute(
        select(KBVersion, Video)
        .join(Video, KBVersion.video_id == Video.id)
        .where(KBVersion.app_id == app_id)
        .order_by(KBVersion.version_number.desc())
    )
    rows = result.all()
    return [
        KBVersionResponse(
            id=ver.id,
            version_number=ver.version_number,
            is_active=ver.is_active,
            created_at=ver.created_at,
            step_count=vid.step_count,
            video_filename=vid.original_filename,
        )
        for ver, vid in rows
    ]


@router.get("/apps/{app_id}/kb/versions/{version_id}/entries", response_model=list[KBEntryResponse])
async def get_version_entries(
    app_id: uuid.UUID,
    version_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[KBEntryResponse]:
    result = await db.execute(
        select(KBEntry)
        .where(
            KBEntry.app_id == app_id,
            KBEntry.version_id == version_id,
            KBEntry.is_deleted.is_(False),
        )
        .order_by(KBEntry.step_number)
    )
    return [KBEntryResponse.model_validate(e) for e in result.scalars().all()]


@router.post("/apps/{app_id}/notify-update")
async def notify_update(
    app_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> dict:
    result = await db.execute(
        sa_update(KBEntry)
        .where(KBEntry.app_id == app_id, KBEntry.is_deleted.is_(False))
        .values(is_stale=True)
        .execution_options(synchronize_session=False)
    )
    await db.commit()
    stale_count = result.rowcount
    logger.info("notify-update: app=%s  stale_count=%d", app_id, stale_count)

    # Send email if the org owner has an email address on file
    app = await db.get(App, app_id)
    if app:
        org = await db.get(Organisation, app.org_id)
        if org and org.owner_email:
            await send_stale_notification(
                to_email=org.owner_email,
                org_name=org.name,
                app_name=app.name,
                stale_count=stale_count,
                app_id=str(app_id),
            )

    return {"app_id": str(app_id), "stale_count": stale_count}
