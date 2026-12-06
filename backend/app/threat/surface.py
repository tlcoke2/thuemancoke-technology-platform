"""External attack-surface discovery from public sources only:
certificate-transparency logs, DNS and ordinary HTTPS visits."""

from __future__ import annotations

import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from ..security import ScanError, _fetch, scan_website
from .common import Finding, Resolver, get_json

MAX_HOSTS = 150
MAX_HTTPS_CHECKS = 20
CERT_WARN_DAYS = 21

# CNAME targets that can be claimed by anyone when the resource behind them is deleted.
TAKEOVER_SUFFIXES = (
    "github.io", "herokuapp.com", "herokudns.com", "azurewebsites.net", "cloudapp.net", "cloudapp.azure.com",
    "trafficmanager.net", "blob.core.windows.net", "azureedge.net", "s3.amazonaws.com", "s3-website",
    "elasticbeanstalk.com", "pantheonsite.io", "ghost.io", "surge.sh", "bitbucket.io", "myshopify.com",
    "netlify.app", "netlify.com", "vercel.app", "readme.io", "wordpress.com", "zendesk.com", "helpscoutdocs.com",
    "freshdesk.com", "webflow.io", "unbouncepages.com", "fly.dev", "onrender.com", "up.railway.app",
)
NON_PROD = re.compile(r"(^|[.-])(dev|develop|staging|stage|test|testing|qa|uat|old|backup|bak|beta|demo|tmp|temp|admin|internal|vpn|jenkins|gitlab|grafana|kibana)([.-]|\d|$)")


def ct_subdomains(domain: str, fetch=get_json) -> tuple[set[str], str]:
    """Hostnames seen in certificate-transparency logs (crt.sh, then CertSpotter)."""
    names: set[str] = set()
    try:
        _, rows = fetch(f"https://crt.sh/?q={urllib.parse.quote('%.' + domain)}&output=json", None, 25)
        for row in rows or []:
            for n in str(row.get("name_value", "")).split("\n"):
                names.add(n.strip().lower().lstrip("*.").rstrip("."))
        source = "crt.sh"
    except Exception:
        try:
            _, rows = fetch(f"https://api.certspotter.com/v1/issuances?domain={domain}&include_subdomains=true&expand=dns_names", None, 20)
            for row in rows or []:
                for n in row.get("dns_names", []):
                    names.add(n.strip().lower().lstrip("*.").rstrip("."))
            source = "certspotter"
        except Exception:
            source = "unavailable"
    names = {n for n in names if n == domain or n.endswith("." + domain)}
    names.update({domain, "www." + domain})
    return names, source


def _resolve(host: str, dns: Resolver) -> dict:
    cname = [c.rstrip(".").lower() for c in dns.records(host, "CNAME")]
    a = dns.records(host, "A") + dns.records(host, "AAAA")
    status = dns.query(host, "A").get("Status")
    return {"host": host, "cname": cname, "addresses": a, "nxdomain": status == 3}


def takeover_risk(info: dict, dns: Resolver) -> str | None:
    """Return the dangling CNAME target if a hostname points at a claimable service that no longer exists."""
    for target in info["cname"]:
        if any(target == s or target.endswith("." + s) or s in target for s in TAKEOVER_SUFFIXES):
            if dns.query(target, "A").get("Status") == 3 or (not info["addresses"]):
                return target
    return None


def _https(host: str) -> dict:
    try:
        status, _, _, tls = _fetch(f"https://{host}/")
        return {"host": host, "status": status, **tls}
    except ScanError as exc:
        return {"host": host, "error": str(exc)}


def check_surface(domain: str, dns: Resolver, fetch=get_json, https=_https, web=scan_website) -> tuple[list[Finding], dict]:
    findings: list[Finding] = []
    names, source = ct_subdomains(domain, fetch)
    hosts = sorted(names, key=lambda h: (h.count("."), h))[:MAX_HOSTS]
    with ThreadPoolExecutor(max_workers=12) as pool:
        resolved = list(pool.map(lambda h: _resolve(h, dns), hosts))
    live = [r for r in resolved if r["addresses"] or r["cname"]]

    for info in resolved:
        target = takeover_risk(info, dns)
        if target:
            findings.append(Finding(f"surface:takeover:{info['host']}", "surface", "critical",
                                    f"Possible subdomain takeover: {info['host']}",
                                    f"{info['host']} points (CNAME) to {target}, which no longer exists. An attacker could claim it and serve phishing pages or steal cookies on your domain.",
                                    "Remove the DNS record or re-create the resource it points to.", {"cname": target}))
    for info in live:
        if info["host"] != domain and NON_PROD.search(info["host"].removesuffix("." + domain)):
            findings.append(Finding(f"surface:nonprod:{info['host']}", "surface", "low",
                                    f"Non-production or admin host is publicly resolvable: {info['host']}",
                                    "Development, staging and admin systems are frequent entry points because they are patched less often.",
                                    "Restrict access with VPN, IP allow-lists or SSO, or remove the DNS record if unused."))

    candidates = [r["host"] for r in live if r["addresses"]][:MAX_HTTPS_CHECKS]
    with ThreadPoolExecutor(max_workers=6) as pool:
        https_results = list(pool.map(https, candidates))
    for r in https_results:
        days = r.get("days_remaining")
        if r.get("error") and "certificate" in r["error"]:
            findings.append(Finding(f"tls:invalid:{r['host']}", "tls", "high", f"Invalid HTTPS certificate on {r['host']}",
                                    "Visitors see a security warning and traffic may be intercepted.",
                                    "Install a valid certificate (e.g. via your CDN or Let's Encrypt) or remove the host."))
        elif days is not None and days < 0:
            findings.append(Finding(f"tls:expired:{r['host']}", "tls", "high", f"Expired certificate on {r['host']}",
                                    f"The certificate expired {abs(days)} day(s) ago.", "Renew the certificate and enable auto-renewal."))
        elif days is not None and days < CERT_WARN_DAYS:
            findings.append(Finding(f"tls:expiring:{r['host']}", "tls", "medium", f"Certificate expiring soon on {r['host']}",
                                    f"The certificate expires in {days} day(s).", "Renew now and confirm auto-renewal is working."))

    web_result = None
    try:
        web_result = web(domain)
        for check in web_result["checks"]:
            if check["passed"] is False:
                sev = "medium" if check["id"] in {"https", "http-redirect", "strict-transport-security", "content-security-policy"} else "low"
                if check["id"] == "https":
                    sev = "high"
                findings.append(Finding(f"web:{check['id']}", "web", sev, f"Website: {check['label']} missing",
                                        check["why"], "Add the header at your web server or CDN (see the TCL hardening guide).",
                                        {"url": web_result["final_url"]}))
    except ScanError as exc:
        findings.append(Finding("web:unreachable", "web", "info", "Main website could not be scanned", str(exc)))

    summary = {"ct_source": source, "hosts_found": len(hosts), "hosts_live": len(live),
               "hosts": [{"host": r["host"], "cname": r["cname"][:1], "addresses": r["addresses"][:3]} for r in live],
               "https": https_results, "web": web_result}
    return findings, summary
