"""Email alerts for new monitoring findings, sent to the TCL team (never to
the monitored organisation automatically)."""

from __future__ import annotations

import json
import os
import smtplib
import urllib.request
from email.message import EmailMessage

from ..security import single_line
from ..settings import get_settings


def _body(target, scan, findings) -> str:
    lines = [f"TCL Threat Monitor: {len(findings)} new finding(s) for {target.domain}",
             f"Organisation: {target.organisation or '-'}", f"Score: {scan.score}/100 (grade {scan.grade})", ""]
    for f in findings:
        lines += [f"[{f['severity'].upper()}] {f['title']}", f"  {f['detail']}", f"  Action: {f['recommendation']}", ""]
    lines.append("Open the Threat Monitor to review: https://thuemancokelimited.com/threat.html")
    return "\n".join(lines)


def send_alert(target, scan, findings) -> None:
    settings = get_settings()
    to = os.getenv("THREAT_ALERT_TO") or settings.contact_to_email
    sender = os.getenv("THREAT_ALERT_FROM") or settings.from_email or settings.smtp_username
    if not to or not sender:
        return
    subject = single_line(f"[Threat Monitor] {len(findings)} new issue(s) for {target.domain}", 180)
    body = _body(target, scan, findings)

    resend_key = os.getenv("RESEND_API_KEY", "")
    if resend_key:
        req = urllib.request.Request(
            "https://api.resend.com/emails",
            data=json.dumps({"from": sender, "to": [to], "subject": subject, "text": body}).encode(),
            headers={"Authorization": f"Bearer {resend_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15):  # noqa: S310 - fixed Resend endpoint
            return

    if not (settings.smtp_host and settings.smtp_username and settings.smtp_password):
        return
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = subject, sender, to
    msg.set_content(body)
    if settings.smtp_use_ssl:
        with smtplib.SMTP_SSL(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as smtp:
            smtp.starttls()
            smtp.login(settings.smtp_username, settings.smtp_password)
            smtp.send_message(msg)
