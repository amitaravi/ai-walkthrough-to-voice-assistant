import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class KBEntryResponse(BaseModel):
    id: uuid.UUID
    app_id: uuid.UUID
    version_id: Optional[uuid.UUID]
    step_number: int
    instruction_en: str
    instruction_hi: Optional[str]
    instruction_ta: Optional[str]
    element_label: Optional[str]
    screen_context: Optional[str]
    is_stale: bool
    created_at: datetime

    model_config = {"from_attributes": True}
