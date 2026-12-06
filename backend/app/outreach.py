"""Personalised proposal emails to CRM prospects.

A proposal is built from the lead (sector, country, interest) and, when one
exists, the latest Threat Monitor scan of the lead's website. Nothing is sent
automatically: the CRM shows a preview that a person edits and sends one at a
time. Every send is logged, capped per day and updates the lead."""

from __future__ import annotations

import json
import os
import re
import smtplib
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr, make_msgid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base, get_db
from .models import SalesLead
from .security import single_line
from .settings import get_settings
from .threat.models import MonitoredDomain, ThreatScan

DEFAULT_FROM = "Thueman Coke <Thueman.coke@thuemancokelimited.com>"
DAILY_CAP = int(os.getenv("OUTREACH_DAILY_CAP", "40"))
SITE = "https://thuemancokelimited.com"
NOT_CONFIGURED = "Email sending is not configured: set RESEND_API_KEY (recommended) or the SMTP settings on Railway."


class SendingNotConfigured(RuntimeError):
    pass


class OutreachEmail(Base):
    __tablename__ = "outreach_emails"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    lead_id: Mapped[int] = mapped_column(Integer, index=True)
    to_email: Mapped[str] = mapped_column(String(255))
    subject: Mapped[str] = mapped_column(String(255))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="sent")
    provider_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    error: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


# Sector -> (pain points, the TCL services that answer them). Services mirror thuemancokelimited.com.
SECTOR_PLAYS = [
    (("legal", "law"), "client confidentiality, conveyancing and invoice fraud, and secure document handling",
     ["Cybersecurity & governance: email spoofing protection (DMARC), MFA and Cyber Essentials / data-protection readiness",
      "Dark-web and breach monitoring for your staff accounts and your firm's name",
      "A secure client and staff portal for documents, matters and e-signatures (we built one for a legal practice)",
      "Cloud, backup and business-continuity planning so a ransomware incident never stops the practice"]),
    (("account", "finance", "microfinance", "bank"), "payment and invoice fraud, regulatory expectations and customer trust",
     ["Cybersecurity & governance: identity and MFA, DMARC enforcement, security baselines and regulator-ready policies",
      "Continuous dark-web, info-stealer and lookalike-domain monitoring with takedown support",
      "Data architecture and reporting dashboards that turn your systems into usable management information",
      "AI and workflow automation for onboarding, document handling and reconciliations"]),
    (("logistic", "freight", "supply"), "spoofed invoices and changed bank details, which are the most common fraud against freight and logistics firms",
     ["Email and identity hardening (SPF, DKIM, DMARC, MFA) to stop invoice and payment-diversion fraud",
      "Lookalike-domain monitoring so you know the day someone registers a domain to impersonate you",
      "Workflow automation, integrations and live operations dashboards (shipments, documents, billing)",
      "Secure networks, VPN and multi-site connectivity for offices, warehouses and ports"]),
    (("health", "medical", "diagnostic", "lab", "clinic"), "patient-data protection, ransomware resilience and connected clinical systems",
     ["Cybersecurity & governance for healthcare: hardening, backups and incident readiness",
      "Healthcare technology: EPR/LIMS integration, diagnostics workflows and digital patient services",
      "Dark-web and breach monitoring for staff accounts and patient-facing systems",
      "Cloud, server and resilience planning so clinical services keep running"]),
    (("association", "trade"), "member trust and the fraud risks your members face every day",
     ["A members' webinar: 'What attackers can see about your business in 10 minutes', with live free scans",
      "Discounted Threat Monitor packages for member organisations",
      "Websites, member portals and digital promotion for the association itself"]),
]
DEFAULT_PLAY = ("growing cyber threats, ageing systems and the pressure to do more with the same team",
                ["Cybersecurity & governance: security baselines, identity, hardening and data-protection readiness",
                 "Dark-web, breach and lookalike-domain monitoring",
                 "Custom applications, client portals and workflow automation",
                 "Cloud, servers, networks and modern websites with SEO and analytics"])

MARKETS = [
    (("jamaica", "trinidad", "barbados", "bahamas", "caribbean", "cayman", "guyana"), "USD",
     "With the Data Protection Act 2020 now enforced by the Information Commissioner and recent high-profile incidents across the region,"
     " boards are asking for evidence that controls are in place."),
    (("united kingdom", "uk", "england", "scotland", "wales"), "GBP",
     "Cyber Essentials is increasingly required by clients, insurers and public-sector buyers, and UK businesses lose millions every year to invoice fraud."),
    (("nigeria",), "USD", "With the Nigeria Data Protection Act 2023 and CBN cybersecurity guidelines, regulators now expect documented controls and breach readiness."),
    (("kenya",), "USD", "With the Kenya Data Protection Act 2019 actively enforced by the ODPC, organisations need demonstrable security controls."),
    (("south africa",), "USD", "With POPIA enforcement by the Information Regulator, demonstrable security controls are now a legal expectation."),
    (("united arab emirates", "uae", "saudi", "qatar"), "USD", "With the PDPL and national cybersecurity controls in force, regulators and partners expect evidence of security."),
    (("united states", "usa", "us"), "USD", "Cyber-insurance renewals, the FTC Safeguards Rule and client due-diligence questionnaires now ask for exactly these controls."),
]
PRICES = {"GBP": ("£1,950", "£149", "£395"), "USD": ("US$2,450", "US$189", "US$495"), "EUR": ("€2,250", "€175", "€450")}

PLAIN = {
    "email:dmarc-missing": "anyone can send email that appears to come from your domain (no DMARC policy)",
    "email:dmarc-monitor": "your DMARC policy only monitors, so spoofed emails using your domain are still delivered",
    "email:spf-missing": "your domain does not declare which servers may send its email (no SPF record)",
    "email:spf-permissive": "your SPF record is too permissive and lets unauthorised servers send as you",
    "surface:takeover": "a forgotten subdomain points to a service that someone else could claim (subdomain takeover)",
    "darkweb:stealer-employees": "credentials from staff devices infected with info-stealer malware are circulating on dark-web markets",
    "darkweb:service-breach": "data from your own service appears in a public breach",
    "vuln:kev": "your public website runs software with vulnerabilities that criminals are actively exploiting",
    "vuln:eol": "your website runs software that no longer receives security updates",
    "tls:expired": "a security certificate on one of your sites has expired",
    "tls:invalid": "one of your sites presents an invalid security certificate",
    "lookalike": "domains imitating yours have been registered and can receive email",
}


def _plain(f: dict) -> str:
    key = f["key"]
    if key.startswith(("vuln:kev:", "vuln:eol:")):
        product = key.split(":", 2)[2]
        return (f"your public website runs {product}, which has vulnerabilities criminals are actively exploiting"
                if key.startswith("vuln:kev:") else f"your website runs an end-of-life version of {product} that no longer receives security fixes")
    for prefix, text in PLAIN.items():
        if key.startswith(prefix):
            return text
    return f["title"][0].lower() + f["title"][1:]


def _host(website: str | None) -> str:
    host = re.sub(r"^[a-z]+://", "", (website or "").strip().lower()).split("/")[0].split(":")[0]
    return host[4:] if host.startswith("www.") else host


def latest_scan(db: Session, lead: SalesLead) -> ThreatScan | None:
    host = _host(lead.website)
    target = (db.query(MonitoredDomain).filter(MonitoredDomain.lead_id == lead.id).first()
              or (db.query(MonitoredDomain).filter(MonitoredDomain.domain == host).first() if host else None))
    if not target or not target.last_scan_id:
        return None
    scan = db.get(ThreatScan, target.last_scan_id)
    return scan if scan and scan.status == "done" else None


def build_proposal(lead: SalesLead, scan: ThreatScan | None = None) -> dict:
    text = f"{lead.sector or ''} {lead.service_interest or ''} {lead.organisation}".lower()
    pains, services = next(((p, s) for keys, p, s in SECTOR_PLAYS if any(k in text for k in keys)), DEFAULT_PLAY)
    country = (lead.country or "").lower()
    currency, market_line = next(((c, m) for keys, c, m in MARKETS if any(k == country or k in country for k in keys)),
                                 ((lead.currency or "GBP").upper(), ""))
    sprint, essentials, pro = PRICES.get(currency, PRICES["GBP"])
    first = (lead.contact_name or "").split()[0] if lead.contact_name else ""
    greeting = f"Dear {first}," if first else f"Dear {lead.organisation} team,"
    domain = _host(lead.website)
    is_partner = "association" in text or "trade" in text

    lines = [greeting, ""]
    lines.append(f"I'm Thueman Coke of Thueman Coke Limited, a technology and cyber security firm "
                 f"working with organisations across the UK, Jamaica and the Caribbean, Africa and North America. I'm writing because firms like "
                 f"{lead.organisation} face real pressure around {pains}.")
    lines.append("")
    serious = []
    if scan:
        serious, seen = [], set()
        for f in scan.findings or []:
            if f["severity"] in ("critical", "high", "medium") and f["category"] != "lookalike" and _plain(f) not in seen:
                seen.add(_plain(f))
                serious.append(f)
        serious = serious[:3]
        lines.append(f"Before writing, we ran a free, passive external check on {domain}: the kind of public information any attacker can see, "
                     f"with nothing accessed or tested. It graded {scan.grade} ({scan.score}/100).")
        if serious:
            lines.append("The items I would prioritise:")
            lines += [f"  • {_plain(f)[0].upper() + _plain(f)[1:]}" for f in serious]
        lines.append("I'm happy to send the full one-page report free of charge.")
        lines.append("")
    if market_line:
        lines += [market_line, ""]
    if is_partner:
        lines.append("I'd like to propose a partnership that gives your members practical protection:")
    else:
        lines.append(f"Here is how we could help {lead.organisation}:")
    lines += [f"  • {s}" for s in services]
    lines.append("")
    if not is_partner:
        lines += [
            "A simple way to start:",
            f"  1. Free exposure snapshot{' (already done, see above)' if scan else ''} and a 20-minute call to walk through it.",
            f"  2. Threat Assessment & Hardening Sprint: a two-week review of identity, email, cloud, backups and endpoints, "
            f"with the top five issues fixed. Fixed price {sprint}.",
            f"  3. Continuous Threat Monitor: monitoring for new breaches, info-stealer exposure, lookalike domains and exploited "
            f"vulnerabilities, from {essentials}/month ({pro}/month with dark-web monitoring of staff accounts and DMARC management).",
            "",
            "Our founding-client offer gives 30% off the Sprint when combined with 12 months of monitoring, for the first ten clients in each region.",
            "",
        ]
    lines += [
        "Would a 20-minute call next week be useful? Simply reply with a time that suits you, and I'll send an invitation.",
        "",
        "Kind regards,",
        "",
        "Thueman Coke",
        "Thueman Coke Limited",
        f"{SITE} · Free security check: {SITE}/#security-lab",
        "",
        "You are receiving this because your organisation's contact details are publicly listed. "
        "If you'd prefer not to hear from us, reply \"no thanks\" and we won't contact you again.",
    ]
    if scan and serious:
        subject = f"{lead.organisation}: {len(serious)} security items worth fixing, and how we can help"
    elif is_partner:
        subject = f"Partnership proposal: protecting {lead.organisation} members from cyber fraud"
    else:
        subject = f"Proposal for {lead.organisation}: secure, modern IT without the overhead"
    return {"subject": single_line(subject, 180), "body": "\n".join(lines),
            "scan": {"grade": scan.grade, "score": scan.score, "id": scan.id} if scan else None}


def _warnings(lead: SalesLead, sent_before: int) -> list[str]:
    w = []
    notes = (lead.notes or "").lower()
    if "opted out" in notes or "no thanks" in notes:
        w.append("This contact has opted out. Do not send.")
    if "verify" in notes:
        w.append("The notes say this email address needs verifying on the organisation's own website before sending.")
    if sent_before:
        w.append(f"A proposal email has already been sent to this lead {sent_before} time(s).")
    if not lead.website:
        w.append("No website: the email cannot include a free security snapshot.")
    return w


def outreach_address() -> str:
    return re.sub(r"^.*<|>$", "", os.getenv("OUTREACH_FROM") or DEFAULT_FROM).strip()


def deliver(to: str, subject: str, body: str, with_copy: bool = True) -> str | None:
    """Send through Resend (preferred) or SMTP; returns a provider message id when available.
    with_copy=False skips the BCC copy to the TCL team (used for internal digests)."""
    settings = get_settings()
    sender = os.getenv("OUTREACH_FROM") or DEFAULT_FROM
    reply_to = os.getenv("OUTREACH_REPLY_TO") or outreach_address()
    bcc = (os.getenv("OUTREACH_BCC") or settings.contact_to_email) if with_copy else None
    resend_key = os.getenv("RESEND_API_KEY", "")
    if resend_key:
        payload = {"from": sender, "to": [to], "subject": subject, "text": body, "reply_to": reply_to}
        if bcc:
            payload["bcc"] = [bcc]
        req = urllib.request.Request("https://api.resend.com/emails", data=json.dumps(payload).encode(), method="POST",
                                     headers={"Authorization": f"Bearer {resend_key}", "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=20) as resp:  # noqa: S310 - fixed Resend endpoint
            return (json.loads(resp.read() or b"{}") or {}).get("id")
    if not (settings.smtp_host and settings.smtp_username and settings.smtp_password):
        raise SendingNotConfigured(NOT_CONFIGURED)
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"], msg["Reply-To"] = subject, sender, to, reply_to
    if bcc:
        msg["Bcc"] = bcc
    msg["Message-ID"] = make_msgid(domain="thuemancokelimited.com")
    msg.set_content(body)
    smtp_cls = smtplib.SMTP_SSL if settings.smtp_use_ssl else smtplib.SMTP
    with smtp_cls(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if not settings.smtp_use_ssl:
            smtp.starttls()
        smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(msg)
    return msg["Message-ID"]


router = APIRouter(prefix="/api/crm/leads", tags=["outreach"])


class SendIn(BaseModel):
    subject: str = Field(min_length=3, max_length=180)
    body: str = Field(min_length=50, max_length=20000)
    confirm: bool = False


def _lead(db: Session, lead_id: int) -> SalesLead:
    lead = db.get(SalesLead, lead_id)
    if not lead:
        raise HTTPException(404, "Lead not found.")
    return lead


def sent_count(db: Session, lead_id: int) -> int:
    return db.query(OutreachEmail).filter(OutreachEmail.lead_id == lead_id, OutreachEmail.status == "sent").count()


def sent_last_24h(db: Session) -> int:
    since = datetime.now(timezone.utc) - timedelta(hours=24)
    return db.query(func.count(OutreachEmail.id)).filter(OutreachEmail.sent_at >= since, OutreachEmail.status == "sent").scalar() or 0


def is_opted_out(lead: SalesLead) -> bool:
    return "opted out" in (lead.notes or "").lower()


class OutreachRefused(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def send_to_lead(db: Session, lead: SalesLead, subject: str, body: str, label: str = "Proposal email") -> OutreachEmail:
    """Send one email to a lead, log it and advance the lead. Raises OutreachRefused or the delivery error."""
    if not lead.contact_email:
        raise OutreachRefused(400, "This lead has no contact email.")
    if is_opted_out(lead):
        raise OutreachRefused(409, "This contact has opted out.")
    if sent_last_24h(db) >= DAILY_CAP:
        raise OutreachRefused(429, f"Daily outreach limit of {DAILY_CAP} emails reached; this protects the domain's sending reputation.")
    subject = single_line(subject, 180)
    record = OutreachEmail(lead_id=lead.id, to_email=lead.contact_email, subject=subject, body=body)
    try:
        record.provider_id = deliver(lead.contact_email, subject, body)
    except Exception as exc:
        record.status, record.error = "failed", str(exc)[:500]
        db.add(record)
        db.commit()
        raise
    now = datetime.now(timezone.utc)
    db.add(record)
    db.query(OutreachEmail).filter(OutreachEmail.lead_id == lead.id, OutreachEmail.status == "draft").update({"status": "replaced"})
    step = sent_count(db, lead.id) + 1
    lead.last_contacted_at = now
    if lead.stage == "new":
        lead.stage, lead.probability = "contacted", max(lead.probability or 0, 20)
    gaps = {1: 3, 2: 4, 3: 7}
    lead.next_action = (f"Automatic follow-up {step + 1} due." if step < 4 else "Sequence complete: close as no response if there is no reply.")
    lead.next_action_at = now + timedelta(days=gaps.get(step, 7))
    lead.notes = ((lead.notes or "") + f"\n[{now:%Y-%m-%d}] {label} sent: {subject}").strip()
    db.commit()
    return record


@router.get("/{lead_id}/outreach")
def preview(lead_id: int, db: Session = Depends(get_db)):
    lead = _lead(db, lead_id)
    sent_before = sent_count(db, lead.id)
    draft = build_proposal(lead, latest_scan(db, lead))
    saved = (db.query(OutreachEmail).filter(OutreachEmail.lead_id == lead.id, OutreachEmail.status == "draft")
             .order_by(OutreachEmail.id.desc()).first())
    if saved:
        draft = {**draft, "subject": saved.subject, "body": saved.body}
    return {**draft, "to": lead.contact_email, "from": os.getenv("OUTREACH_FROM") or DEFAULT_FROM,
            "auto_draft": bool(saved), "warnings": _warnings(lead, sent_before), "history": [
                {"subject": e.subject, "status": e.status, "sent_at": e.sent_at}
                for e in db.query(OutreachEmail).filter(OutreachEmail.lead_id == lead.id).order_by(OutreachEmail.id.desc()).limit(5)]}


@router.post("/{lead_id}/outreach/send")
def send(lead_id: int, payload: SendIn, db: Session = Depends(get_db)):
    lead = _lead(db, lead_id)
    if not payload.confirm:
        raise HTTPException(400, "Confirm the send explicitly.")
    try:
        record = send_to_lead(db, lead, payload.subject, payload.body)
    except OutreachRefused as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        public = (NOT_CONFIGURED if isinstance(exc, SendingNotConfigured)
                  else "The email provider rejected the message; check the sender domain is verified and try again.")
        raise HTTPException(502, f"The email could not be sent: {public}") from exc
    return {"ok": True, "to": lead.contact_email, "provider_id": record.provider_id, "sent_today": sent_last_24h(db), "daily_cap": DAILY_CAP}


# ---------------------------------------------------------------------------
# Replies and bounces (called from the Resend inbound webhook)
# ---------------------------------------------------------------------------

OPT_OUT = re.compile(r"\b(no,? thanks?|no thank you|unsubscribe|remove me|take me off|stop (emailing|contacting)|not interested|"
                     r"opt(ed)?[- ]?out|do not (contact|email)|don'?t (contact|email))\b", re.I)
AUTO_REPLY = re.compile(r"(out of (the )?office|automatic reply|auto[- ]?reply|autoreply|on (annual )?leave|away from (the|my) office)", re.I)
RESCAN = re.compile(r"\brescan\b", re.I)
QUOTE_START = re.compile(r"^\s*(>|On .{0,200}wrote:|-{2,}\s*Original Message|From:\s|Sent from my )", re.I | re.M)


def new_text(body: str) -> str:
    """The part of a reply the sender wrote, without the quoted original."""
    m = QUOTE_START.search(body or "")
    return (body[:m.start()] if m else (body or ""))[:4000]


def find_lead(db: Session, sender: str) -> SalesLead | None:
    sender = (sender or "").strip().lower()
    if not sender or "@" not in sender:
        return None
    lead = (db.query(SalesLead).filter(func.lower(SalesLead.contact_email) == sender, SalesLead.archived.is_(False))
            .order_by(SalesLead.id.desc()).first())
    if lead:
        return lead
    domain = sender.split("@", 1)[1]
    matches = [lead for lead in db.query(SalesLead).filter(SalesLead.archived.is_(False), SalesLead.website.is_not(None)).all()
               if _host(lead.website) == domain]
    return matches[0] if len(matches) == 1 else None


def record_reply(db: Session, sender: str, subject: str, body: str) -> tuple[str, SalesLead | None]:
    """Classify a prospect's reply and update the CRM. Returns (kind, lead); kind is
    opt_out, auto_reply, rescan, reply or unknown (no matching lead)."""
    lead = find_lead(db, sender)
    if not lead:
        return "unknown", None
    now = datetime.now(timezone.utc)
    text = new_text(body)
    snippet = single_line(text, 300)
    if AUTO_REPLY.search(subject or "") or AUTO_REPLY.search(text[:600]):
        kind = "auto_reply"
        lead.notes = ((lead.notes or "") + f"\n[{now:%Y-%m-%d}] Automatic reply received: {snippet}").strip()
    elif OPT_OUT.search(text):
        kind = "opt_out"
        lead.stage, lead.probability = "lost", 0
        lead.next_action, lead.next_action_at = None, None
        lead.notes = ((lead.notes or "") + f"\n[{now:%Y-%m-%d}] Opted out by reply: {snippet}").strip()
    else:
        kind = "rescan" if RESCAN.search(text) else "reply"
        lead.stage, lead.probability = "follow_up", max(lead.probability or 0, 30)
        lead.next_action = ("Prospect asked for a fresh security scan: run it and send the report."
                            if kind == "rescan" else "Prospect replied: respond personally and book the discovery call.")
        lead.next_action_at = now
        lead.notes = ((lead.notes or "") + f"\n[{now:%Y-%m-%d}] Reply received: {snippet}").strip()
    lead.last_contacted_at = now
    db.query(OutreachEmail).filter(OutreachEmail.lead_id == lead.id, OutreachEmail.status == "draft").update({"status": "replaced"})
    db.commit()
    return kind, lead


def record_bounce(db: Session, address: str, reason: str = "") -> SalesLead | None:
    address = (address or "").strip().lower()
    lead = (db.query(SalesLead).filter(func.lower(SalesLead.contact_email) == address).order_by(SalesLead.id.desc()).first()
            if address else None)
    if not lead:
        return None
    now = datetime.now(timezone.utc)
    lead.classification = "review"
    lead.next_action = "The email address bounced: find a working published address."
    lead.next_action_at = now
    lead.notes = ((lead.notes or "") + f"\n[{now:%Y-%m-%d}] Email bounced ({single_line(reason, 120) or 'no reason given'}): "
                  "verify the address before contacting again.").strip()
    db.commit()
    return lead
