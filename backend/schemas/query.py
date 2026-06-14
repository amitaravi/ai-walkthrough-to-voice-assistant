import uuid
from typing import List, Optional

from pydantic import BaseModel, field_validator


class QueryRequest(BaseModel):
    query: str
    language: str = "en"

    @field_validator("query")
    @classmethod
    def query_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("query must not be empty")
        return v.strip()


class QueryResponse(BaseModel):
    query_id: uuid.UUID
    response_text: str
    steps_matched: List[int]
    language: str
    latency_ms: int


class VoiceQueryResponse(BaseModel):
    query_id: uuid.UUID
    transcribed_text: str
    response_text: str
    audio_url: Optional[str]
    steps_matched: List[int]
    detected_language: str
    latency_ms: int
