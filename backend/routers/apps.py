import logging
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from database import get_db
from middleware.auth import require_api_key
from models.app import App
from models.kb_entry import KBEntry
from models.org import Organisation
from models.query import Query
from models.video import Video
from schemas.app import AppCreate, AppDetailResponse, AppResponse, AppUpdate
from schemas.org import OrgResponse

logger = logging.getLogger(__name__)

router = APIRouter(tags=["apps"], dependencies=[Depends(require_api_key)])


@router.get("/orgs", response_model=list[OrgResponse])
async def list_orgs(db: AsyncSession = Depends(get_db)) -> list[OrgResponse]:
    result = await db.execute(select(Organisation).order_by(Organisation.created_at))
    return [OrgResponse.model_validate(o) for o in result.scalars().all()]


@router.post("/orgs/{org_id}/apps", response_model=AppResponse, status_code=201)
async def create_app(
    org_id: uuid.UUID,
    body: AppCreate,
    db: AsyncSession = Depends(get_db),
) -> AppResponse:
    app = App(
        org_id=org_id,
        name=body.name,
        platform=body.platform,
        description=body.description,
    )
    db.add(app)
    await db.commit()
    logger.info("App created: id=%s  org=%s  name=%r", app.id, org_id, body.name)
    return AppResponse.model_validate(app)


@router.get("/orgs/{org_id}/apps", response_model=list[AppResponse])
async def list_apps(
    org_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[AppResponse]:
    result = await db.execute(
        select(App)
        .where(App.org_id == org_id, App.is_deleted.is_(False))
        .order_by(App.created_at.desc())
    )
    return [AppResponse.model_validate(a) for a in result.scalars().all()]


@router.get("/apps/{app_id}", response_model=AppDetailResponse)
async def get_app(
    app_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> AppDetailResponse:
    app = await db.get(App, app_id)
    if not app or app.is_deleted:
        raise HTTPException(404, f"App {app_id} not found")

    kb_count = await db.scalar(
        select(func.count())
        .select_from(KBEntry)
        .where(KBEntry.app_id == app_id, KBEntry.is_deleted.is_(False))
    )
    video_count = await db.scalar(
        select(func.count()).select_from(Video).where(Video.app_id == app_id)
    )
    query_count = await db.scalar(
        select(func.count()).select_from(Query).where(Query.app_id == app_id)
    )
    last_kb_update = await db.scalar(
        select(func.max(KBEntry.created_at))
        .where(KBEntry.app_id == app_id, KBEntry.is_deleted.is_(False))
    )

    return AppDetailResponse(
        id=app.id,
        org_id=app.org_id,
        name=app.name,
        platform=app.platform,
        description=app.description,
        supported_languages=app.supported_languages,
        is_deleted=app.is_deleted,
        created_at=app.created_at,
        active_version_id=app.active_version_id,
        kb_entry_count=kb_count or 0,
        video_count=video_count or 0,
        query_count=query_count or 0,
        last_kb_update=last_kb_update,
    )


@router.patch("/apps/{app_id}", response_model=AppResponse)
async def update_app(
    app_id: uuid.UUID,
    body: AppUpdate,
    db: AsyncSession = Depends(get_db),
) -> AppResponse:
    app = await db.get(App, app_id)
    if not app or app.is_deleted:
        raise HTTPException(404, f"App {app_id} not found")
    if body.name is not None:
        app.name = body.name
    if body.description is not None:
        app.description = body.description
    await db.commit()
    return AppResponse.model_validate(app)
