import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, field_validator


class AppCreate(BaseModel):
    name: str
    platform: Optional[str] = None
    description: Optional[str] = None

    @field_validator("platform")
    @classmethod
    def platform_must_be_valid(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and v not in ("web", "ios", "android"):
            raise ValueError("platform must be web, ios, or android")
        return v


class AppUpdate(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None


class AppResponse(BaseModel):
    id: uuid.UUID
    org_id: uuid.UUID
    name: str
    platform: Optional[str]
    description: Optional[str]
    supported_languages: list
    is_deleted: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AppDetailResponse(AppResponse):
    active_version_id: Optional[uuid.UUID]
    kb_entry_count: int = 0
    video_count: int = 0
    query_count: int = 0
    last_kb_update: Optional[datetime] = None
