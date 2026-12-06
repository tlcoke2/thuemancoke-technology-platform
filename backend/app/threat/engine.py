"""Runs all Threat Monitor engines for a domain, scores the result and
records which findings are new since the previous completed scan."""

from __future__ import annotations

import logging
import traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

from ..db import SessionLocal
from .breach import check_breaches
from .common import SEVERITY_ORDER, Finding, Resolver
from .darkweb import check_darkweb
from .email_auth import check_email
from .lookalike import check_lookalikes
from .models import MonitoredDomain, ThreatScan
from .surface import check_surface
from .vuln import check_vulnerabilities

logger = logging.getLogger("thueman-coke-api.threat")

PENALTY = {"critical": 25, "high": 12, "medium": 5, "low": 2, "info": 0}
PENALTY_CAP = {"critical": 60, "high": 48, "medium": 25, "low": 10, "info": 0}

# At most two scans at once: each one already fans out DNS and HTTPS work.
_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="threat-scan")


LOOKALIKE_CAP = 15  # third-party registrations: worth flagging, but not the organisation's own weakness
CATEGORY_RANK = {"breach": 0, "surface": 1, "vulnerability": 2, "email": 3, "tls": 4, "web": 5, "dns": 6, "lookalike": 7}


def score_findings(findings: list[dict]) -> tuple[int, str, dict]:
    counts = {s: 0 for s in SEVERITY_ORDER}
    own = {s: 0 for s in SEVERITY_ORDER}
    lookalike_penalty = 0
    for f in findings:
        counts[f["severity"]] = counts.get(f["severity"], 0) + 1
        if f.get("category") == "lookalike":
            lookalike_penalty += PENALTY[f["severity"]]
        else:
            own[f["severity"]] += 1
    penalty = sum(min(own[s] * PENALTY[s], PENALTY_CAP[s]) for s in own) + min(lookalike_penalty, LOOKALIKE_CAP)
    score = max(0, 100 - penalty)
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D" if score >= 40 else "F"
    if own["critical"] and grade in {"A", "B"}:
        grade = "C"
    return score, grade, counts


def run_engines(domain: str, allowlist: set[str] | None = None, engines=None) -> tuple[list[dict], dict]:
    """Run every engine; one failing engine is recorded but does not fail the scan."""
    dns = Resolver()
    engines = engines or {
        "email": lambda: check_email(domain, dns),
        "surface": lambda: check_surface(domain, dns),
        "lookalike": lambda: check_lookalikes(domain, dns, allowlist),
        "breach": lambda: check_breaches(domain),
        "darkweb": lambda: check_darkweb(domain),
    }
    findings: list[Finding] = []
    summary: dict = {}
    for name, fn in engines.items():
        try:
            f, s = fn()
            findings.extend(f)
            summary[name] = s
        except Exception as exc:  # noqa: BLE001 - isolate engine failures
            logger.warning("Threat engine %s failed for %s: %s", name, domain, exc)
            summary[name] = {"status": "error", "message": "This check could not be completed."}

    if "vulnerability" not in summary:
        live = [h["host"] for h in (summary.get("surface") or {}).get("hosts", []) if h.get("addresses")]
        try:
            f, s = check_vulnerabilities(live or [domain])
            findings.extend(f)
            summary["vulnerability"] = s
        except Exception as exc:  # noqa: BLE001
            logger.warning("Threat engine vulnerability failed for %s: %s", domain, exc)
            summary["vulnerability"] = {"status": "error", "message": "This check could not be completed."}

    ordered = sorted((f.as_dict() for f in findings), key=lambda f: (-SEVERITY_ORDER[f["severity"]], CATEGORY_RANK.get(f["category"], 9), f["title"]))
    return ordered, summary


def previous_keys(db, domain_id: int, before_id: int) -> set[str] | None:
    prev = (db.query(ThreatScan)
            .filter(ThreatScan.domain_id == domain_id, ThreatScan.status == "done", ThreatScan.id < before_id)
            .order_by(ThreatScan.id.desc()).first())
    return {f["key"] for f in prev.findings or []} if prev else None


def execute_scan(scan_id: int, runner=run_engines, notify=None) -> None:
    db = SessionLocal()
    try:
        scan = db.get(ThreatScan, scan_id)
        if not scan:
            return
        target = db.get(MonitoredDomain, scan.domain_id)
        scan.status = "running"
        db.commit()
        allow = {a.strip() for a in (target.allowlist or "").replace("\n", ",").split(",") if a.strip()}
        findings, summary = runner(target.domain, allow)
        score, grade, counts = score_findings(findings)
        prev = previous_keys(db, target.id, scan.id)
        new_keys = [] if prev is None else [f["key"] for f in findings if f["key"] not in prev]
        scan.findings, scan.summary, scan.score, scan.grade, scan.counts = findings, summary, score, grade, counts
        scan.new_finding_keys = new_keys
        scan.status = "done"
        scan.finished_at = datetime.now(timezone.utc)
        target.last_scan_id = scan.id
        db.commit()
        if notify and new_keys and target.monitor_enabled:
            serious = [f for f in findings if f["key"] in set(new_keys) and SEVERITY_ORDER[f["severity"]] >= SEVERITY_ORDER["medium"]]
            if serious:
                try:
                    notify(target, scan, serious)
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Threat alert failed for %s: %s", target.domain, exc)
    except Exception:
        logger.error("Threat scan %s failed: %s", scan_id, traceback.format_exc(limit=3))
        db.rollback()
        scan = db.get(ThreatScan, scan_id)
        if scan:
            scan.status = "failed"
            scan.error = "The scan failed unexpectedly. Try again later."
            scan.finished_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()


def submit_scan(scan_id: int, notify=None) -> None:
    _executor.submit(execute_scan, scan_id, run_engines, notify)
