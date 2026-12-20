"""LogEntry ORM model — raw + parsed log line associated with an incident."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import String, Text, DateTime, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from database import Base, generate_uuid


class LogEntry(Base):
    __tablename__ = "log_entries"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=generate_uuid
    )
    incident_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False
    )

    # Raw input
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    line_number: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Parsed fields
    timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    level: Mapped[str | None] = mapped_column(String(20), nullable=True)  # ERROR, WARN, etc.
    source: Mapped[str | None] = mapped_column(String(200), nullable=True)
    parsed_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Clustering & deduplication
    cluster_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    # Metadata
    ingested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    # Relationships
    incident: Mapped["Incident"] = relationship(back_populates="log_entries")  # noqa: F821
