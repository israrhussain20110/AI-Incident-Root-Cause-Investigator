"""Incident request / response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field

from models.incident import IncidentSeverity, IncidentStatus


class IncidentCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=500)
    description: str = Field(default="")
    severity: IncidentSeverity = IncidentSeverity.P3


class IncidentUpdate(BaseModel):
    title: Optional[str] = Field(None, min_length=1, max_length=500)
    description: Optional[str] = None
    severity: Optional[IncidentSeverity] = None
    status: Optional[IncidentStatus] = None


class IncidentResolve(BaseModel):
    fix_applied: str = Field(..., min_length=1)
    affected_services: list[str] = Field(default_factory=list)


class IncidentResponse(BaseModel):
    id: str
    title: str
    description: str
    severity: IncidentSeverity
    status: IncidentStatus
    created_at: datetime
    resolved_at: Optional[datetime] = None
    postmortem_summary: Optional[str] = None
    affected_services: Optional[str] = None
    fix_applied: Optional[str] = None
    group_key: Optional[str] = None
    repo_name: Optional[str] = None
    log_count: int = 0
    commit_count: int = 0
    alert_count: int = 0
    hypothesis_count: int = 0

    model_config = {"from_attributes": True}


class IncidentListResponse(BaseModel):
    id: str
    title: str
    severity: IncidentSeverity
    status: IncidentStatus
    created_at: datetime
    resolved_at: Optional[datetime] = None
    log_count: int = 0
    commit_count: int = 0
    alert_count: int = 0

    model_config = {"from_attributes": True}
