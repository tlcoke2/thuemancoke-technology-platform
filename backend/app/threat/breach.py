"""Dark-web / breach exposure via the Have I Been Pwned v3 API.

The domain search API only returns data for domains verified in the HIBP
dashboard of the subscription that owns the API key, so each client domain
must be verified there first. Without a key the engine reports
"not configured" instead of failing the scan."""

from __future__ import annotations

import os
import urllib.error
import urllib.parse

from .common import Finding, get_json

HIBP_BASE = "https://haveibeenpwned.com/api/v3"
SENSITIVE_CLASSES = {"Passwords", "Password hints", "Credit cards", "Bank account numbers", "Security questions and answers",
                     "Auth tokens", "Government issued IDs", "Passport numbers", "Social security numbers", "Partial credit card data"}


def _hibp(path: str, key: str, fetch=get_json):
    return fetch(f"{HIBP_BASE}/{path}", {"hibp-api-key": key, "user-agent": "TCL-ThreatMonitor"}, 15)


def check_breaches(domain: str, fetch=get_json, api_key: str | None = None) -> tuple[list[Finding], dict]:
    key = api_key if api_key is not None else os.getenv("HIBP_API_KEY", "")
    if not key:
        return [], {"status": "not_configured",
                    "message": "Set HIBP_API_KEY on Railway and verify the client domain in the HIBP dashboard to enable breach monitoring."}
    try:
        _, data = _hibp(f"breacheddomain/{urllib.parse.quote(domain)}", key, fetch)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return [], {"status": "clean", "accounts": 0}
        if exc.code in (401, 403):
            return [], {"status": "unverified",
                        "message": "HIBP refused the request: the API key is invalid or this domain is not verified in your HIBP dashboard."}
        return [], {"status": "error", "message": f"HIBP returned HTTP {exc.code}."}
    except Exception:
        return [], {"status": "error", "message": "HIBP could not be reached."}

    data = data or {}
    try:
        _, catalogue = _hibp("breaches", key, fetch)
        details = {b["Name"]: b for b in catalogue or []}
    except Exception:
        details = {}

    breach_accounts: dict[str, list[str]] = {}
    for alias, names in data.items():
        for n in names:
            breach_accounts.setdefault(n, []).append(alias)

    findings = []
    for name, aliases in sorted(breach_accounts.items(), key=lambda kv: -len(kv[1])):
        info = details.get(name, {})
        classes = info.get("DataClasses", [])
        sensitive = sorted(SENSITIVE_CLASSES.intersection(classes))
        sev = "high" if "Passwords" in classes or sensitive else "medium"
        findings.append(Finding(
            f"breach:{name}", "breach", sev,
            f"{len(aliases)} account(s) exposed in the {info.get('Title', name)} breach",
            f"Breach date {info.get('BreachDate', 'unknown')}. Data exposed: {', '.join(classes[:8]) or 'not listed'}.",
            "Reset passwords for the affected accounts, check for reuse across business systems, and enforce MFA.",
            {"accounts": sorted(f"{a}@{domain}" for a in aliases)[:200], "data_classes": classes, "breach": name},
        ))
    return findings, {"status": "exposed" if findings else "clean", "accounts": len(data),
                      "breaches": len(breach_accounts)}
