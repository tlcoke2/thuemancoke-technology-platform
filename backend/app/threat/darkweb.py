"""Free dark-web exposure checks that need no subscription.

* Have I Been Pwned public breach catalogue (no key): has the organisation's
  own website or service been breached?
* Hudson Rock Cavalier OSINT API (free): computers infected with info-stealer
  malware whose stolen credentials include logins to this domain. Credentials
  from info-stealer logs are sold on dark-web markets and are a leading cause
  of ransomware and account takeover.

Both are queried with the domain name only and return aggregate data, so they
are safe to run on prospects."""

from __future__ import annotations

import urllib.parse
from datetime import datetime, timezone

from .common import Finding, get_json

HIBP_BREACHES = "https://haveibeenpwned.com/api/v3/breaches?domain="
HUDSON_ROCK = "https://cavalier.hudsonrock.com/api/json/v2/osint-tools/search-by-domain?domain="


def _service_breaches(domain: str, fetch) -> tuple[list[Finding], dict]:
    _, data = fetch(HIBP_BREACHES + urllib.parse.quote(domain), {}, 15)
    findings = []
    now = datetime.now(timezone.utc)
    for b in data or []:
        classes = b.get("DataClasses") or []
        try:
            age_years = (now - datetime.fromisoformat(b.get("BreachDate", "1970-01-01")).replace(tzinfo=timezone.utc)).days / 365
        except ValueError:
            age_years = 99
        sev = "high" if "Passwords" in classes and age_years <= 5 else "medium"
        findings.append(Finding(
            f"darkweb:service-breach:{b.get('Name')}", "breach", sev,
            f"{b.get('Title', b.get('Name'))} breach: {int(b.get('PwnCount') or 0):,} accounts from this organisation's own service",
            f"Breach date {b.get('BreachDate', 'unknown')}. Data exposed: {', '.join(classes[:8]) or 'not listed'}. "
            "The data is circulating publicly and is used for credential-stuffing and phishing.",
            "Confirm all affected users were notified and passwords reset, enforce MFA and check the breach-notification "
            "obligations that apply (e.g. UK GDPR, Jamaica DPA 2020).",
            {"breach": b.get("Name"), "date": b.get("BreachDate"), "accounts": b.get("PwnCount"), "data_classes": classes},
        ))
    return findings, {"service_breaches": len(findings)}


def _infostealers(domain: str, fetch) -> tuple[list[Finding], dict]:
    _, data = fetch(HUDSON_ROCK + urllib.parse.quote(domain), {}, 25)
    data = data or {}
    employees = int(data.get("employees") or 0)
    users = int(data.get("users") or 0)
    third = int(data.get("third_parties") or 0)
    urls = [u.get("url") for u in ((data.get("data") or {}).get("employees_urls") or [])[:10] if u.get("url")]
    findings = []
    if employees:
        findings.append(Finding(
            "darkweb:stealer-employees", "breach", "critical" if employees >= 10 else "high",
            f"{employees} staff computer(s) infected with info-stealer malware",
            f"Credentials for {domain} systems were stolen from {employees} infected employee device(s) and appear in "
            "info-stealer logs traded on dark-web markets. Saved passwords, session cookies and VPN or email logins are "
            "typically included, which can bypass passwords and sometimes MFA.",
            "Identify and reimage the infected devices, reset every password saved on them, revoke active sessions and "
            "tokens, enforce phishing-resistant MFA and deploy endpoint protection (EDR).",
            {"employees": employees, "login_urls": urls},
        ))
    if users:
        findings.append(Finding(
            "darkweb:stealer-users", "breach", "medium" if users >= 10 else "low",
            f"{users} customer or user account(s) for this domain found in info-stealer logs",
            f"People who log in to {domain} services had their devices infected and their credentials for this site stolen.",
            "Enforce MFA for customer accounts, monitor for credential-stuffing and force resets for affected accounts.",
            {"users": users},
        ))
    return findings, {"stealer_employees": employees, "stealer_users": users, "stealer_third_parties": third}


def check_darkweb(domain: str, fetch=get_json) -> tuple[list[Finding], dict]:
    findings: list[Finding] = []
    summary: dict = {"sources": []}
    for name, fn in (("hibp_public", _service_breaches), ("hudson_rock", _infostealers)):
        try:
            f, s = fn(domain, fetch)
            findings += f
            summary.update(s)
            summary["sources"].append(name)
        except Exception:  # noqa: BLE001 - one source failing must not fail the scan
            summary.setdefault("unavailable", []).append(name)
    summary["status"] = "exposed" if findings else ("clean" if summary["sources"] else "error")
    return findings, summary
