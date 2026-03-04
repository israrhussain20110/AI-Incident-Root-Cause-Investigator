"""Log entry request / response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class LogEntryCreate(BaseModel):
    raw_text: str = Field(..., min_length=1)
    timestamp: Optional[datetime] = None
    level: Optional[str] = None
    source: Optional[str] = None


class LogBulkIngest(BaseModel):
    """Accepts raw log text (multiline) or a list of pre-split lines."""
    raw_text: Optional[str] = None
    lines: Optional[list[str]] = None


class LogEntryResponse(BaseModel):
    id: str
    incident_id: str
    raw_text: str
    line_number: Optional[int] = None
    timestamp: Optional[datetime] = None
    level: Optional[str] = None
    source: Optional[str] = None
    parsed_message: Optional[str] = None
    cluster_id: Optional[str] = None
    ingested_at: datetime

    model_config = {"from_attributes": True}
