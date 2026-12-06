"""Daily sales automation.

Once a day (weekdays, after OUTREACH_RUN_HOUR_UTC) the API:

1. sends due follow-ups (sequence steps 2-4) to prospects who have not replied,
   and closes leads whose sequence finished without a reply;
2. picks up to OUTREACH_DAILY_NEW new prospects with a usable email address,
   runs a Threat Monitor scan of each website (or reuses one under 30 days old),
   builds the personalised proposal from the findings and sends it
   (OUTREACH_AUTOMATION=send) or saves it as a draft for one-click approval
   in the CRM (OUTREACH_AUTOMATION=draft);
3. records everything on the CRM lead and emails a digest to the TCL team.

OUTREACH_AUTOMATION=off (the default) disables the schedule; nothing is sent
until it is explicitly switched on. Each calendar day is claimed with a unique
row, so restarts or a second replica cannot run it twice."""

from __future__ import annotations

import logging
import os
import threading
from concurrent.futures import wait
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import JSON, Date, DateTime, Integer, String
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Mapped, Session, mapped_column

from . import outreach
from .db import Base, SessionLocal, get_db
from .models import SalesLead
from .settings import get_settings
from .threat import engine as threat_engine
from .threat.models import MonitoredDomain, ThreatScan

logger = logging.getLogger("thueman-coke-api.automation")
CHECK_EVERY_SECONDS = 600
SCAN_REUSE_DAYS = 30
FOLLOW_UP_GAPS = {1: 3, 2: 4, 3: 7}  # days after step N before step N+1
CLOSE_AFTER_DAYS = 7  # after step 4
_started = False
_manual_lock = threading.Lock()


def config() -> dict:
    mode = os.getenv("OUTREACH_AUTOMATION", "off").strip().lower()
    return {
        "mode": mode if mode in {"off", "draft", "send"} else "off",
        "daily_new": max(0, min(int(os.getenv("OUTREACH_DAILY_NEW", "10")), 40)),
        "run_hour_utc": max(0, min(int(os.getenv("OUTREACH_RUN_HOUR_UTC", "13")), 23)),
        "weekdays_only": os.getenv("OUTREACH_WEEKDAYS_ONLY", "true").lower() != "false",
        "follow_ups": os.getenv("OUTREACH_FOLLOW_UPS", "true").lower() != "false",
        "digest_to": os.getenv("OUTREACH_DIGEST_TO") or get_settings().contact_to_email,
    }


class AutomationRun(Base):
    __tablename__ = "automation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_date: Mapped[datetime | None] = mapped_column(Date, unique=True, nullable=True)  # null for manual runs
    trigger: Mapped[str] = mapped_column(String(20), default="schedule")
    mode: Mapped[str] = mapped_column(String(10), default="draft")
    status: Mapped[str] = mapped_column(String(20), default="running")
    report: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# ---------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------

def _usable(lead: SalesLead) -> bool:
    notes = (lead.notes or "").lower()
    return bool(lead.contact_email) and "verify" not in notes and not outreach.is_opted_out(lead)


def new_candidates(db: Session, limit: int) -> list[SalesLead]:
    contacted = {lid for (lid,) in db.query(outreach.OutreachEmail.lead_id)
                 .filter(outreach.OutreachEmail.status.in_(["sent", "failed", "draft"])).distinct()}
    leads = (db.query(SalesLead)
             .filter(SalesLead.stage == "new", SalesLead.archived.is_(False),
                     SalesLead.classification.in_(["genuine", "review"]), SalesLead.contact_email.is_not(None))
             .order_by(SalesLead.estimated_value.desc(), SalesLead.created_at.asc()).all())
    return [lead for lead in leads if lead.id not in contacted and _usable(lead)][:limit]


def runway(db: Session) -> dict:
    leads = db.query(SalesLead).filter(SalesLead.stage == "new", SalesLead.archived.is_(False)).all()
    contacted = {lid for (lid,) in db.query(outreach.OutreachEmail.lead_id)
                 .filter(outreach.OutreachEmail.status.in_(["sent", "failed", "draft"])).distinct()}
    fresh = [lead for lead in leads if lead.id not in contacted]
    return {"ready": sum(1 for lead in fresh if _usable(lead)),
            "need_email": sum(1 for lead in fresh if not lead.contact_email or "verify" in (lead.notes or "").lower())}


# ---------------------------------------------------------------------------
# Scanning
# ---------------------------------------------------------------------------

def ensure_scans(db: Session, leads: list[SalesLead], timeout: int = 900) -> dict[int, ThreatScan | None]:
    """Reuse a recent scan per lead or run new ones (two at a time) and wait for them."""
    now = datetime.now(timezone.utc)
    result: dict[int, ThreatScan | None] = {}
    pending: dict[int, int] = {}
    futures = []
    for lead in leads:
        host = outreach._host(lead.website)
        if not host or "." not in host:
            result[lead.id] = None
            continue
        target = (db.query(MonitoredDomain).filter(MonitoredDomain.lead_id == lead.id).first()
                  or db.query(MonitoredDomain).filter(MonitoredDomain.domain == host).first())
        if not target:
            target = MonitoredDomain(domain=host, organisation=lead.organisation, lead_id=lead.id, relationship="prospect")
            db.add(target)
            db.commit()
        recent = db.get(ThreatScan, target.last_scan_id) if target.last_scan_id else None
        finished = recent.finished_at if recent else None
        if finished and finished.tzinfo is None:
            finished = finished.replace(tzinfo=timezone.utc)
        if recent and recent.status == "done" and finished and now - finished < timedelta(days=SCAN_REUSE_DAYS):
            result[lead.id] = recent
            continue
        scan = ThreatScan(domain_id=target.id, trigger="automation", status="queued")
        db.add(scan)
        db.commit()
        pending[lead.id] = scan.id
        futures.append(threat_engine._executor.submit(threat_engine.execute_scan, scan.id))
    if futures:
        wait(futures, timeout=timeout)
    for lead_id, scan_id in pending.items():
        db.expire_all()
        scan = db.get(ThreatScan, scan_id)
        result[lead_id] = scan if scan and scan.status == "done" else None
    return result


# ---------------------------------------------------------------------------
# Follow-up sequence
# ---------------------------------------------------------------------------

def build_followup(lead: SalesLead, step: int, first_subject: str, scan: ThreatScan | None) -> dict:
    first = (lead.contact_name or "").split()[0] if lead.contact_name else ""
    hello = f"Hi {first}," if first else "Hello,"
    sign = ["", "Kind regards,", "Thueman Coke", "Thueman Coke Limited · https://thuemancokelimited.com", "",
            'If you\'d prefer not to hear from us, reply "no thanks" and we won\'t contact you again.']
    top = None
    if scan:
        top = next((f for f in (scan.findings or []) if f["severity"] in ("critical", "high", "medium") and f["category"] != "lookalike"), None)
    if step == 2:
        point = (f"The item I'd look at first is that {outreach._plain(top)}. "
                 "I can send step-by-step fixes your IT team can apply themselves, if that's easier."
                 if top else "I'm happy to run a free external security check on your domain and send you the one-page report.")
        body = [hello, "", f"Just checking my note about {lead.organisation} reached you. {point}", "",
                "Would a 20-minute call this week or next be useful?"]
        subject = f"Re: {first_subject}"
    elif step == 3:
        market = next((m for keys, _, m in outreach.MARKETS if any(k == (lead.country or "").lower() or k in (lead.country or "").lower() for k in keys)), "")
        lookalikes = len([f for f in (scan.findings or []) if f["category"] == "lookalike"]) if scan else 0
        extra = (f" We also found {lookalikes} registered domain(s) that imitate yours, which are often used for fake invoices."
                 if lookalikes else "")
        body = [hello, "", "One useful note rather than a sales pitch. " + (market or
                "Most cyber incidents at growing organisations start with email fraud or stolen passwords, not sophisticated hacking.") + extra,
                "", "Our Threat Monitor watches for new breaches, info-stealer infections, lookalike domains and exploited "
                "vulnerabilities, and alerts you the day something changes, from a fixed monthly fee.",
                "", "Worth a short conversation? Just reply with a convenient time."]
        subject = f"How {lead.sector or 'organisations like yours'} are being targeted" + (f" in {lead.country}" if lead.country else "")
    else:
        body = [hello, "", "I'll close the file on this for now. If it's ever helpful, we'll re-check your domain free of charge: "
                "just reply \"rescan\".", "", f"Wishing you and the {lead.organisation} team every success."]
        subject = f"Re: {first_subject}"
    return {"subject": outreach.single_line(subject, 180), "body": "\n".join(body + sign)}


def due_followups(db: Session, now: datetime) -> tuple[list[tuple[SalesLead, int, str]], list[SalesLead]]:
    due, close = [], []
    leads = db.query(SalesLead).filter(SalesLead.stage == "contacted", SalesLead.archived.is_(False)).all()
    for lead in leads:
        if outreach.is_opted_out(lead) or not lead.contact_email:
            continue
        sent = (db.query(outreach.OutreachEmail).filter(outreach.OutreachEmail.lead_id == lead.id, outreach.OutreachEmail.status == "sent")
                .order_by(outreach.OutreachEmail.id.asc()).all())
        if not sent:
            continue
        last = sent[-1].sent_at if sent[-1].sent_at.tzinfo else sent[-1].sent_at.replace(tzinfo=timezone.utc)
        step = len(sent)
        if step >= 4:
            if now - last >= timedelta(days=CLOSE_AFTER_DAYS):
                close.append(lead)
        elif now - last >= timedelta(days=FOLLOW_UP_GAPS[step]) - timedelta(hours=2):
            due.append((lead, step + 1, sent[0].subject))
    return due, close


# ---------------------------------------------------------------------------
# Daily run
# ---------------------------------------------------------------------------

def _digest(report: dict) -> tuple[str, str]:
    mode = report["mode"]
    lines = [f"TCL daily outreach — {report['date']} ({'sending' if mode == 'send' else 'drafts for approval'})", ""]
    sent = report["new"]
    lines.append(f"New proposals {'sent' if mode == 'send' else 'drafted'}: {len(sent)}")
    for r in sent:
        grade = f"grade {r['grade']} ({r['score']}/100)" if r.get("grade") else "no scan"
        lines.append(f"  • {r['organisation']} ({r.get('country') or '-'}) — {grade} — {r['status']} — {r['to']}")
        lines.append(f"    Subject: {r['subject']}")
    lines += ["", f"Follow-ups {'sent' if mode == 'send' else 'drafted'}: {len(report['follow_ups'])}"]
    lines += [f"  • {r['organisation']} — step {r['step']} — {r['status']}" for r in report["follow_ups"]]
    if report["closed"]:
        lines += ["", f"Closed as no response after the full sequence: {', '.join(report['closed'])}"]
    if report["errors"]:
        lines += ["", "Problems:"] + [f"  • {e}" for e in report["errors"]]
    rw = report["runway"]
    lines += ["", f"Pipeline: {rw['ready']} prospect(s) ready for future runs; {rw['need_email']} need an email address found or verified."]
    if rw["ready"] < report["daily_new"] * 3:
        lines.append("Action: import more prospects (CRM > Import CSV) to keep the daily campaign running.")
    if mode == "draft" and (sent or report["follow_ups"]):
        lines += ["", "Approve drafts: open the Sales CRM, click 'Email proposal' on each lead, review and send."]
    lines += ["", "Sales CRM: https://thuemancokelimited.com/crm.html", "Threat Monitor: https://thuemancokelimited.com/threat.html"]
    subject = (f"[TCL Outreach] {len(sent)} new, {len(report['follow_ups'])} follow-ups"
               + (" — drafts awaiting approval" if mode == "draft" else " sent"))
    return subject, "\n".join(lines)


def _store_draft(db: Session, lead: SalesLead, subject: str, body: str, label: str) -> None:
    db.query(outreach.OutreachEmail).filter(outreach.OutreachEmail.lead_id == lead.id, outreach.OutreachEmail.status == "draft").update({"status": "replaced"})
    db.add(outreach.OutreachEmail(lead_id=lead.id, to_email=lead.contact_email, subject=outreach.single_line(subject, 180), body=body, status="draft"))
    lead.next_action = f"Review and send the automatically drafted {label.lower()}."
    lead.next_action_at = datetime.now(timezone.utc)
    db.commit()


def _deliver_or_draft(db: Session, lead: SalesLead, draft: dict, mode: str, label: str) -> str:
    if mode != "send":
        _store_draft(db, lead, draft["subject"], draft["body"], label)
        return "drafted"
    try:
        outreach.send_to_lead(db, lead, draft["subject"], draft["body"], label=f"{label} (automatic)")
        return "sent"
    except outreach.OutreachRefused as exc:
        return f"skipped: {exc}"
    except Exception:  # noqa: BLE001 - recorded on the outreach log; keep the run going
        logger.warning("Automatic outreach to lead %s failed", lead.id, exc_info=True)
        return "failed"


def run_daily(db: Session, mode: str, daily_new: int, follow_ups: bool = True, now: datetime | None = None,
              notify=None) -> dict:
    now = now or datetime.now(timezone.utc)
    report = {"date": f"{now:%Y-%m-%d}", "mode": mode, "daily_new": daily_new, "new": [], "follow_ups": [], "closed": [], "errors": []}

    if follow_ups:
        due, close = due_followups(db, now)
        for lead, step, first_subject in due:
            if mode == "send" and outreach.sent_last_24h(db) >= outreach.DAILY_CAP:
                report["errors"].append("Daily sending cap reached; remaining follow-ups move to tomorrow.")
                break
            draft = build_followup(lead, step, first_subject, outreach.latest_scan(db, lead))
            status = _deliver_or_draft(db, lead, draft, mode, f"Follow-up {step}")
            report["follow_ups"].append({"lead_id": lead.id, "organisation": lead.organisation, "step": step, "status": status})
        for lead in close:
            lead.stage, lead.probability = "lost", 0
            lead.next_action = "No response to the full sequence. Re-scan and re-approach in 90 days."
            lead.next_action_at = now + timedelta(days=90)
            lead.notes = ((lead.notes or "") + f"\n[{now:%Y-%m-%d}] Closed automatically: no response to 4 emails.").strip()
            report["closed"].append(lead.organisation)
        db.commit()

    room = daily_new
    if mode == "send":
        room = min(room, max(0, outreach.DAILY_CAP - outreach.sent_last_24h(db)))
    leads = new_candidates(db, room)
    scans = ensure_scans(db, leads) if leads else {}
    for lead in leads:
        scan = scans.get(lead.id)
        if lead.website and not scan:
            report["errors"].append(f"{lead.organisation}: the security scan did not complete; the proposal was sent without findings.")
        draft = outreach.build_proposal(lead, scan)
        status = _deliver_or_draft(db, lead, draft, mode, "Proposal email")
        report["new"].append({"lead_id": lead.id, "organisation": lead.organisation, "country": lead.country, "to": lead.contact_email,
                              "subject": draft["subject"], "status": status,
                              "grade": scan.grade if scan else None, "score": scan.score if scan else None})
    for r in report["new"] + report["follow_ups"]:
        if r["status"] == "failed":
            report["errors"].append(f"{r['organisation']}: the email could not be delivered (see the CRM outreach history).")
    report["runway"] = runway(db)

    if notify:
        try:
            notify(*_digest(report))
        except Exception:  # noqa: BLE001
            logger.warning("Outreach digest could not be sent", exc_info=True)
            report["errors"].append("The digest email could not be sent.")
    return report


def send_digest(subject: str, body: str) -> None:
    to = config()["digest_to"]
    if to:
        outreach.deliver(to, subject, body, with_copy=False)


def claim_today(db: Session, now: datetime, mode: str) -> AutomationRun | None:
    run = AutomationRun(run_date=now.date(), trigger="schedule", mode=mode)
    db.add(run)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return None
    return run


def _execute(run_id: int, cfg: dict) -> None:
    db = SessionLocal()
    try:
        run = db.get(AutomationRun, run_id)
        try:
            run.report = run_daily(db, cfg["mode"], cfg["daily_new"], cfg["follow_ups"], notify=send_digest)
            run.status = "done"
        except Exception:  # noqa: BLE001
            logger.error("Daily outreach run failed", exc_info=True)
            db.rollback()
            run = db.get(AutomationRun, run_id)
            run.status = "failed"
        run.finished_at = datetime.now(timezone.utc)
        db.commit()
    finally:
        db.close()


def is_due(now: datetime, cfg: dict) -> bool:
    return cfg["mode"] != "off" and now.hour >= cfg["run_hour_utc"] and not (cfg["weekdays_only"] and now.weekday() >= 5)


def tick(now: datetime | None = None) -> int | None:
    now = now or datetime.now(timezone.utc)
    cfg = config()
    if not is_due(now, cfg):
        return None
    db = SessionLocal()
    try:
        run = claim_today(db, now, cfg["mode"])
        run_id = run.id if run else None
    finally:
        db.close()
    if run_id:
        _execute(run_id, cfg)
    return run_id


def _loop(stop: threading.Event) -> None:
    while not stop.wait(CHECK_EVERY_SECONDS):
        try:
            tick()
        except Exception:  # noqa: BLE001 - keep the scheduler alive
            logger.warning("Outreach automation tick failed", exc_info=True)


def start_automation() -> threading.Event | None:
    global _started
    if _started or config()["mode"] == "off":
        return None
    _started = True
    stop = threading.Event()
    threading.Thread(target=_loop, args=(stop,), name="outreach-automation", daemon=True).start()
    logger.info("Outreach automation started (mode=%s)", config()["mode"])
    return stop


# ---------------------------------------------------------------------------
# API (CRM key)
# ---------------------------------------------------------------------------

router = APIRouter(prefix="/api/crm/automation", tags=["automation"])


def _run_out(r: AutomationRun) -> dict:
    return {"id": r.id, "date": r.run_date, "trigger": r.trigger, "mode": r.mode, "status": r.status,
            "started_at": r.started_at, "finished_at": r.finished_at, "report": r.report}


@router.get("")
def status(db: Session = Depends(get_db)):
    cfg = config()
    now = datetime.now(timezone.utc)
    runs = db.query(AutomationRun).order_by(AutomationRun.id.desc()).limit(10).all()
    nxt = now.replace(hour=cfg["run_hour_utc"], minute=0, second=0, microsecond=0)
    ran_today = any(r.run_date == now.date() for r in runs)
    if ran_today or now >= nxt:
        nxt += timedelta(days=1)
    while cfg["weekdays_only"] and nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return {**{k: v for k, v in cfg.items() if k != "digest_to"}, "digest_configured": bool(cfg["digest_to"]),
            "next_run": nxt if cfg["mode"] != "off" else None, "sent_last_24h": outreach.sent_last_24h(db),
            "daily_cap": outreach.DAILY_CAP, "runway": runway(db), "runs": [_run_out(r) for r in runs]}


@router.post("/run", status_code=202)
def run_now(mode: str = "draft", db: Session = Depends(get_db)):
    """Start a run immediately. Defaults to draft mode; mode=send only works when automatic sending is enabled."""
    cfg = config()
    if mode not in {"draft", "send"}:
        raise HTTPException(400, "Mode must be draft or send.")
    if mode == "send" and cfg["mode"] != "send":
        raise HTTPException(403, "Automatic sending is switched off. Set OUTREACH_AUTOMATION=send on Railway to allow it.")
    if not _manual_lock.acquire(blocking=False):
        raise HTTPException(409, "A run is already in progress.")
    run = AutomationRun(run_date=None, trigger="manual", mode=mode)
    db.add(run)
    db.commit()

    def work(run_id: int) -> None:
        try:
            _execute(run_id, {**cfg, "mode": mode})
        finally:
            _manual_lock.release()

    threading.Thread(target=work, args=(run.id,), name="outreach-manual-run", daemon=True).start()
    return _run_out(run)
