"""Git commit request / response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class GitCommitCreate(BaseModel):
    sha: str = Field(..., min_length=7, max_length=40)
    author: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1)
    timestamp: datetime
    files_changed: Optional[list[str]] = None
    diff_summary: Optional[str] = None


class GitCommitBulkIngest(BaseModel):
    commits: list[GitCommitCreate]


class GitCommitResponse(BaseModel):
    id: str
    incident_id: str
    sha: str
    author: str
    message: str
    timestamp: datetime
    files_changed: Optional[str] = None
    diff_summary: Optional[str] = None
    ingested_at: datetime

    model_config = {"from_attributes": True}
