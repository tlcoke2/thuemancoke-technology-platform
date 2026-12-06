"""TCL Threat Monitor API. Mounted in main.py behind the CRM admin key."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from ..db import get_db
from .alerts import send_alert
from .common import clean_domain
from .engine import submit_scan
from .models import MonitoredDomain, ThreatFix, ThreatScan
from .remediate import CloudflareError, apply_cloudflare, build_plan, safe_cf_message

router = APIRouter(prefix="/api/threat", tags=["threat-monitor"])



class DomainIn(BaseModel):
    domain: str = Field(max_length=253)
    organisation: str | None = Field(default=None, max_length=255)
    lead_id: int | None = None
    relationship: str = Field(default="prospect", pattern="^(prospect|client|internal)$")
    authorised: bool = False
    allowlist: str | None = Field(default=None, max_length=4000)
    notes: str | None = Field(default=None, max_length=5000)
    monitor_enabled: bool = False
    interval_hours: int = Field(default=168, ge=6, le=24 * 31)

    @field_validator("domain")
    @classmethod
    def _domain(cls, v: str) -> str:
        return clean_domain(v)


class DomainPatch(BaseModel):
    organisation: str | None = Field(default=None, max_length=255)
    lead_id: int | None = None
    relationship: str | None = Field(default=None, pattern="^(prospect|client|internal)$")
    authorised: bool | None = None
    allowlist: str | None = Field(default=None, max_length=4000)
    notes: str | None = Field(default=None, max_length=5000)
    monitor_enabled: bool | None = None
    interval_hours: int | None = Field(default=None, ge=6, le=24 * 31)


def _domain_out(d: MonitoredDomain, last: ThreatScan | None) -> dict:
    return {
        "id": d.id, "domain": d.domain, "organisation": d.organisation, "lead_id": d.lead_id,
        "relationship": d.relationship, "authorised": d.authorised, "allowlist": d.allowlist, "notes": d.notes,
        "monitor_enabled": d.monitor_enabled, "interval_hours": d.interval_hours,
        "next_scan_at": d.next_scan_at, "created_at": d.created_at,
        "last_scan": _scan_brief(last) if last else None,
    }


def _scan_brief(s: ThreatScan) -> dict:
    return {"id": s.id, "status": s.status, "score": s.score, "grade": s.grade, "counts": s.counts,
            "new_findings": len(s.new_finding_keys or []), "trigger": s.trigger,
            "created_at": s.created_at, "finished_at": s.finished_at}


def _queue(db: Session, d: MonitoredDomain, trigger: str = "manual") -> ThreatScan:
    active = db.query(ThreatScan).filter(ThreatScan.domain_id == d.id, ThreatScan.status.in_(["queued", "running"])).first()
    if active:
        return active
    scan = ThreatScan(domain_id=d.id, trigger=trigger, status="queued")
    db.add(scan)
    db.commit()
    db.refresh(scan)
    submit_scan(scan.id, notify=send_alert)
    return scan


@router.get("/domains")
def list_domains(db: Session = Depends(get_db)):
    domains = db.query(MonitoredDomain).order_by(MonitoredDomain.created_at.desc()).all()
    last_ids = [d.last_scan_id for d in domains if d.last_scan_id]
    scans = {s.id: s for s in db.query(ThreatScan).filter(ThreatScan.id.in_(last_ids)).all()} if last_ids else {}
    return [_domain_out(d, scans.get(d.last_scan_id)) for d in domains]


@router.post("/domains", status_code=201)
def add_domain(payload: DomainIn, scan_now: bool = True, db: Session = Depends(get_db)):
    if db.query(MonitoredDomain).filter(MonitoredDomain.domain == payload.domain).first():
        raise HTTPException(status_code=409, detail="This domain is already in the Threat Monitor.")
    d = MonitoredDomain(**payload.model_dump())
    if d.monitor_enabled:
        d.next_scan_at = datetime.now(timezone.utc) + timedelta(hours=d.interval_hours)
    db.add(d)
    db.commit()
    db.refresh(d)
    scan = _queue(db, d) if scan_now else None
    return {**_domain_out(d, None), "queued_scan_id": scan.id if scan else None}


@router.patch("/domains/{domain_id}")
def update_domain(domain_id: int, payload: DomainPatch, db: Session = Depends(get_db)):
    d = db.get(MonitoredDomain, domain_id)
    if not d:
        raise HTTPException(status_code=404, detail="Domain not found.")
    data = payload.model_dump(exclude_unset=True)
    for k, v in data.items():
        setattr(d, k, v)
    if d.monitor_enabled and ("monitor_enabled" in data or "interval_hours" in data or not d.next_scan_at):
        d.next_scan_at = datetime.now(timezone.utc) + timedelta(hours=d.interval_hours)
    if not d.monitor_enabled:
        d.next_scan_at = None
    db.commit()
    last = db.get(ThreatScan, d.last_scan_id) if d.last_scan_id else None
    return _domain_out(d, last)


@router.delete("/domains/{domain_id}", status_code=204)
def delete_domain(domain_id: int, db: Session = Depends(get_db)):
    d = db.get(MonitoredDomain, domain_id)
    if not d:
        raise HTTPException(status_code=404, detail="Domain not found.")
    db.query(ThreatScan).filter(ThreatScan.domain_id == domain_id).delete()
    db.delete(d)
    db.commit()


@router.post("/domains/{domain_id}/scan", status_code=202)
def scan_domain(domain_id: int, db: Session = Depends(get_db)):
    d = db.get(MonitoredDomain, domain_id)
    if not d:
        raise HTTPException(status_code=404, detail="Domain not found.")
    return _scan_brief(_queue(db, d))


@router.get("/domains/{domain_id}/scans")
def domain_history(domain_id: int, db: Session = Depends(get_db)):
    scans = (db.query(ThreatScan).filter(ThreatScan.domain_id == domain_id)
             .order_by(ThreatScan.id.desc()).limit(50).all())
    return [_scan_brief(s) for s in scans]


@router.get("/scans/{scan_id}")
def get_scan(scan_id: int, db: Session = Depends(get_db)):
    s = db.get(ThreatScan, scan_id)
    if not s:
        raise HTTPException(status_code=404, detail="Scan not found.")
    d = db.get(MonitoredDomain, s.domain_id)
    return {**_scan_brief(s), "domain": d.domain if d else None, "organisation": d.organisation if d else None,
            "findings": s.findings or [], "new_finding_keys": s.new_finding_keys or [], "summary": s.summary or {},
            "error": s.error}


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    domains = db.query(MonitoredDomain).all()
    last_ids = [d.last_scan_id for d in domains if d.last_scan_id]
    scans = db.query(ThreatScan).filter(ThreatScan.id.in_(last_ids)).all() if last_ids else []
    totals = {"critical": 0, "high": 0, "medium": 0, "low": 0}
    for s in scans:
        for k in totals:
            totals[k] += (s.counts or {}).get(k, 0)
    return {"domains": len(domains), "monitored": sum(1 for d in domains if d.monitor_enabled),
            "clients": sum(1 for d in domains if d.relationship == "client"), "open_findings": totals}


class ApplyIn(BaseModel):
    scan_id: int
    action_ids: list[str] = Field(min_length=1, max_length=50)
    cloudflare_token: str = Field(min_length=20, max_length=200)
    confirm: bool = False


def _done_scan(db: Session, scan_id: int) -> tuple[ThreatScan, MonitoredDomain]:
    s = db.get(ThreatScan, scan_id)
    if not s or s.status != "done":
        raise HTTPException(status_code=404, detail="Completed scan not found.")
    return s, db.get(MonitoredDomain, s.domain_id)


@router.get("/scans/{scan_id}/fixes")
def fix_plan(scan_id: int, db: Session = Depends(get_db)):
    s, d = _done_scan(db, scan_id)
    plan = build_plan(d.domain, s.findings or [])
    history = db.query(ThreatFix).filter(ThreatFix.domain_id == d.id).order_by(ThreatFix.id.desc()).limit(5).all()
    return {**plan, "authorised": d.authorised, "domain_id": d.id, "scan_id": s.id,
            "history": [{"id": h.id, "created_at": h.created_at, "results": h.results, "rescan_id": h.rescan_id} for h in history]}


@router.post("/domains/{domain_id}/fixes/apply")
def apply_fixes(domain_id: int, payload: ApplyIn, db: Session = Depends(get_db)):
    d = db.get(MonitoredDomain, domain_id)
    if not d:
        raise HTTPException(status_code=404, detail="Domain not found.")
    if not payload.confirm:
        raise HTTPException(status_code=400, detail="Confirm the changes explicitly.")
    if not d.authorised:
        raise HTTPException(status_code=403, detail="Record the client's written authorisation on this domain before changing its configuration.")
    s, _ = _done_scan(db, payload.scan_id)
    if s.domain_id != d.id:
        raise HTTPException(status_code=400, detail="That scan belongs to another domain.")
    plan = build_plan(d.domain, s.findings or [])
    if not plan["auto_available"]:
        raise HTTPException(status_code=409, detail="One-click fixes need the domain's DNS on Cloudflare; use the manual fix pack instead.")
    chosen = [a for a in plan["actions"] if a["id"] in set(payload.action_ids) and a["mode"] == "auto"]
    if not chosen:
        raise HTTPException(status_code=400, detail="None of the selected fixes can be applied automatically.")
    try:
        results = apply_cloudflare(d.domain, chosen, payload.cloudflare_token)
    except CloudflareError as exc:
        raise HTTPException(status_code=502, detail=safe_cf_message(exc)) from exc
    rescan = _queue(db, d) if any(r["ok"] for r in results) else None
    fix = ThreatFix(domain_id=d.id, scan_id=s.id, results=results, rescan_id=rescan.id if rescan else None)
    db.add(fix)
    db.commit()
    return {"results": results, "rescan_id": fix.rescan_id, "fix_id": fix.id}
