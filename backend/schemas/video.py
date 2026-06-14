import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class VideoUploadResponse(BaseModel):
    video_id: uuid.UUID
    status: str
    message: str


class VideoStatusResponse(BaseModel):
    # ORM model uses `id`; alias maps it to `video_id` in the response body
    video_id: uuid.UUID = Field(validation_alias="id")
    status: str
    step_count: Optional[int]
    error_message: Optional[str]
    created_at: datetime
    completed_at: Optional[datetime]

    model_config = {"from_attributes": True, "populate_by_name": True}


class VideoListItem(BaseModel):
    id: uuid.UUID
    original_filename: Optional[str]
    status: str
    step_count: Optional[int]
    file_size_bytes: Optional[int]
    created_at: datetime

    model_config = {"from_attributes": True}
