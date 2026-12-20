"""Incident ORM model — central entity that ties logs, commits, alerts, and hypotheses."""

from __future__ import annotations

import enum
from datetime import datetime, timezone

from sqlalchemy import String, Text, DateTime, Enum as SAEnum
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base, generate_uuid


class IncidentSeverity(str, enum.Enum):
    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class IncidentStatus(str, enum.Enum):
    OPEN = "open"
    INVESTIGATING = "investigating"
    ANALYZED = "analyzed"
    RESOLVED = "resolved"


class Incident(Base):
    __tablename__ = "incidents"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    title: Mapped[str] = mapped_column(String(500), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    severity: Mapped[IncidentSeverity] = mapped_column(
        SAEnum(IncidentSeverity), default=IncidentSeverity.P3
    )
    status: Mapped[IncidentStatus] = mapped_column(
        SAEnum(IncidentStatus), default=IncidentStatus.OPEN
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, default=None
    )

    # Postmortem summary (populated on resolution for memory loop)
    postmortem_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    affected_services: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON
    fix_applied: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Webhook deduplication & repo mapping
    group_key: Mapped[str | None] = mapped_column(String(300), nullable=True, index=True)
    repo_name: Mapped[str | None] = mapped_column(String(300), nullable=True, index=True)

    # Relationships
    log_entries: Mapped[list["LogEntry"]] = relationship(  # noqa: F821
        back_populates="incident", cascade="all, delete-orphan"
    )
    git_commits: Mapped[list["GitCommit"]] = relationship(  # noqa: F821
        back_populates="incident", cascade="all, delete-orphan"
    )
    alerts: Mapped[list["MonitoringAlert"]] = relationship(  # noqa: F821
        back_populates="incident", cascade="all, delete-orphan"
    )
    hypotheses: Mapped[list["RootCauseHypothesis"]] = relationship(  # noqa: F821
        back_populates="incident", cascade="all, delete-orphan"
    )
