"""Monitoring alert request / response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class AlertCreate(BaseModel):
    alert_name: str = Field(..., min_length=1, max_length=300)
    severity: str = Field(..., pattern=r"^(critical|warning|info)$")
    source: str = Field(..., min_length=1, max_length=100)
    timestamp: datetime
    description: Optional[str] = None
    metric_value: Optional[float] = None
    metric_name: Optional[str] = None


class AlertBulkIngest(BaseModel):
    alerts: list[AlertCreate]


class AlertResponse(BaseModel):
    id: str
    incident_id: str
    alert_name: str
    severity: str
    source: str
    timestamp: datetime
    description: Optional[str] = None
    metric_value: Optional[float] = None
    metric_name: Optional[str] = None
    ingested_at: datetime

    model_config = {"from_attributes": True}
