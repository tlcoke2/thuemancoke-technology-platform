from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class MonitoredDomain(Base):
    __tablename__ = "threat_domains"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    domain: Mapped[str] = mapped_column(String(253), unique=True, index=True)
    organisation: Mapped[str | None] = mapped_column(String(255), nullable=True)
    lead_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    relationship: Mapped[str] = mapped_column(String(20), default="prospect")  # prospect | client | internal
    authorised: Mapped[bool] = mapped_column(Boolean, default=False)  # written authorisation recorded
    allowlist: Mapped[str | None] = mapped_column(Text, nullable=True)  # the organisation's own other domains
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    monitor_enabled: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    interval_hours: Mapped[int] = mapped_column(Integer, default=168)
    next_scan_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    last_scan_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ThreatScan(Base):
    __tablename__ = "threat_scans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    domain_id: Mapped[int] = mapped_column(ForeignKey("threat_domains.id", ondelete="CASCADE"), index=True)
    trigger: Mapped[str] = mapped_column(String(20), default="manual")  # manual | schedule
    status: Mapped[str] = mapped_column(String(20), default="queued", index=True)  # queued | running | done | failed
    score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    grade: Mapped[str | None] = mapped_column(String(2), nullable=True)
    counts: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    findings: Mapped[list | None] = mapped_column(JSON, nullable=True)
    new_finding_keys: Mapped[list | None] = mapped_column(JSON, nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ThreatFix(Base):
    """Audit log of fixes applied through the Threat Monitor (what changed, with previous values)."""

    __tablename__ = "threat_fixes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    domain_id: Mapped[int] = mapped_column(ForeignKey("threat_domains.id", ondelete="CASCADE"), index=True)
    scan_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    provider: Mapped[str] = mapped_column(String(40), default="cloudflare")
    results: Mapped[list | None] = mapped_column(JSON, nullable=True)
    rescan_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
