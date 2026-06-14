import uuid
from datetime import datetime

from pydantic import BaseModel


class OrgResponse(BaseModel):
    id: uuid.UUID
    name: str
    plan: str
    primary_language: str
    created_at: datetime

    model_config = {"from_attributes": True}
