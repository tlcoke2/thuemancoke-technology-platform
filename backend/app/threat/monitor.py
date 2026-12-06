"""Background scheduler: re-scans monitored domains when they fall due.

Runs inside the API process. Each due domain is claimed with a conditional
UPDATE, so a second replica or a restart cannot scan the same domain twice."""

from __future__ import annotations

import logging
import os
import threading
from datetime import datetime, timedelta, timezone

from sqlalchemy import update

from ..db import SessionLocal
from .alerts import send_alert
from .engine import submit_scan
from .models import MonitoredDomain, ThreatScan

logger = logging.getLogger("thueman-coke-api.threat")
CHECK_EVERY_SECONDS = 600
_started = False


def claim_due(db, now: datetime | None = None) -> list[int]:
    now = now or datetime.now(timezone.utc)
    due = (db.query(MonitoredDomain)
           .filter(MonitoredDomain.monitor_enabled.is_(True), MonitoredDomain.next_scan_at.is_not(None),
                   MonitoredDomain.next_scan_at <= now).all())
    scan_ids = []
    for d in due:
        claimed = db.execute(
            update(MonitoredDomain)
            .where(MonitoredDomain.id == d.id, MonitoredDomain.next_scan_at == d.next_scan_at)
            .values(next_scan_at=now + timedelta(hours=d.interval_hours))
        ).rowcount
        if not claimed:
            continue
        scan = ThreatScan(domain_id=d.id, trigger="schedule", status="queued")
        db.add(scan)
        db.flush()
        scan_ids.append(scan.id)
    db.commit()
    return scan_ids


def _loop(stop: threading.Event) -> None:
    while not stop.wait(CHECK_EVERY_SECONDS):
        db = SessionLocal()
        try:
            for scan_id in claim_due(db):
                submit_scan(scan_id, notify=send_alert)
        except Exception as exc:  # noqa: BLE001 - keep the scheduler alive
            logger.warning("Threat monitor tick failed: %s", exc)
            db.rollback()
        finally:
            db.close()


def start_monitor(app_env: str) -> threading.Event | None:
    """Enabled by default in production; set THREAT_MONITOR_ENABLED=true/false to override."""
    global _started
    flag = os.getenv("THREAT_MONITOR_ENABLED", "").lower()
    enabled = flag == "true" or (flag == "" and app_env == "production")
    if not enabled or _started:
        return None
    _started = True
    stop = threading.Event()
    threading.Thread(target=_loop, args=(stop,), name="threat-monitor", daemon=True).start()
    logger.info("Threat monitor scheduler started")
    return stop
