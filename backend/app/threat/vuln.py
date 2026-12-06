"""Passive technology fingerprinting matched against the CISA Known Exploited
Vulnerabilities (KEV) catalogue and end-of-life software versions.

Only the public home page of each live host is fetched, as any visitor would.
Matches mean "this product family has actively exploited flaws; verify your
version", not proof of a vulnerability."""

from __future__ import annotations

import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from ..security import ScanError, fetch_page
from .common import Finding, get_json

KEV_URL = "https://www.cisa.gov/sites/default/files/feeds/known_exploited_vulnerabilities.json"
KEV_TTL = 12 * 3600
MAX_HOSTS = 10

# name -> (regexes over "headers + body", KEV (vendor, product) substrings)
FINGERPRINTS: dict[str, tuple[list[str], list[tuple[str, str]]]] = {
    "WordPress": ([r"wp-content/", r'generator" content="WordPress ?([\d.]+)?'], [("wordpress", "")]),
    "Drupal": ([r'generator" content="Drupal ?([\d.]+)?', r"x-drupal-cache", r"/sites/default/files/"], [("drupal", "drupal")]),
    "Joomla": ([r'generator" content="Joomla!? ?([\d.]+)?'], [("joomla", "joomla")]),
    "Magento": ([r"Magento", r"mage/cookies"], [("magento", ""), ("adobe", "commerce")]),
    "Microsoft Exchange / OWA": ([r"x-owa-version: ([\d.]+)", r"/owa/auth/"], [("microsoft", "exchange")]),
    "Microsoft IIS": ([r"server: microsoft-iis/([\d.]+)"], [("microsoft", "internet information services")]),
    "Apache HTTP Server": ([r"server: apache/([\d.]+)"], [("apache", "http server")]),
    "nginx": ([r"server: nginx/([\d.]+)"], [("nginx", "")]),
    "PHP": ([r"x-powered-by: php/([\d.]+)"], [("php", "php")]),
    "Atlassian Confluence": ([r"confluence-base-url", r"ajs-version-number"], [("atlassian", "confluence")]),
    "Citrix Gateway / ADC": ([r"citrix", r"/vpn/index\.html"], [("citrix", "")]),
    "Fortinet FortiGate": ([r"fortinet", r"fgt_lang"], [("fortinet", "")]),
    "Ivanti Connect Secure": ([r"dana-na", r"ivanti"], [("ivanti", "")]),
    "SonicWall": ([r"sonicwall"], [("sonicwall", "")]),
    "GitLab": ([r"gitlab"], [("gitlab", "gitlab")]),
    "Jenkins": ([r"x-jenkins: ([\d.]+)"], [("jenkins", "")]),
    "jQuery": ([r"jquery[.-]([\d.]+)(?:\.min)?\.js"], []),
}

# Minimum supported versions as of December 2026 (older = end of life / no security fixes).
EOL_MIN = {"PHP": (8, 2), "jQuery": (3, 5), "Drupal": (10, 0), "Joomla": (5, 0), "Microsoft IIS": (10, 0)}

_kev_cache: dict = {"at": 0.0, "data": None}
_kev_lock = threading.Lock()


def load_kev(fetch=get_json) -> list[dict]:
    with _kev_lock:
        if _kev_cache["data"] is not None and time.time() - _kev_cache["at"] < KEV_TTL:
            return _kev_cache["data"]
    try:
        _, data = fetch(KEV_URL, None, 30)
        vulns = (data or {}).get("vulnerabilities", [])
    except Exception:
        vulns = []
    if vulns:
        with _kev_lock:
            _kev_cache.update(at=time.time(), data=vulns)
    return vulns


def _version_tuple(v: str | None) -> tuple[int, ...] | None:
    if not v:
        return None
    nums = re.findall(r"\d+", v)
    return tuple(int(n) for n in nums[:3]) if nums else None


def fingerprint(headers: dict, body: str) -> dict[str, str | None]:
    blob = "\n".join(f"{k}: {v}" for k, v in headers.items()).lower() + "\n" + body[:262_144]
    found: dict[str, str | None] = {}
    for name, (patterns, _) in FINGERPRINTS.items():
        for pat in patterns:
            m = re.search(pat, blob, re.I)
            if m:
                found[name] = (m.group(1) if m.groups() and m.group(1) else found.get(name))
                break
    return found


def kev_matches(product: str, kev: list[dict]) -> list[dict]:
    keys = FINGERPRINTS[product][1]
    out = []
    for v in kev:
        vendor, prod = v.get("vendorProject", "").lower(), v.get("product", "").lower()
        if any(kv in vendor and kp in prod for kv, kp in keys):
            out.append(v)
    return sorted(out, key=lambda v: v.get("dateAdded", ""), reverse=True)


def check_vulnerabilities(hosts: list[str], fetch=get_json, page=fetch_page) -> tuple[list[Finding], dict]:
    def visit(h: str):
        try:
            return h, page(f"https://{h}/")
        except ScanError:
            return h, None

    with ThreadPoolExecutor(max_workers=5) as pool:
        pages = [p for p in pool.map(visit, hosts[:MAX_HOSTS]) if p[1]]

    tech: dict[str, dict] = {}
    for host, p in pages:
        for product, version in fingerprint(p["headers"], p["body"]).items():
            entry = tech.setdefault(product, {"hosts": set(), "versions": set()})
            entry["hosts"].add(host)
            if version:
                entry["versions"].add(version)

    kev = load_kev(fetch) if tech else []
    findings: list[Finding] = []
    for product, entry in sorted(tech.items()):
        versions = sorted(entry["versions"])
        hosts_list = sorted(entry["hosts"])
        floor = EOL_MIN.get(product)
        old = [v for v in versions if floor and (_version_tuple(v) or (99,)) < floor]
        if old:
            findings.append(Finding(f"vuln:eol:{product}", "vulnerability", "high", f"End-of-life {product} {', '.join(old)}",
                                    f"{product} {', '.join(old)} no longer receives security fixes (found on {', '.join(hosts_list[:5])}).",
                                    f"Upgrade {product} to a supported release.", {"hosts": hosts_list, "versions": old}))
        matches = kev_matches(product, kev) if FINGERPRINTS[product][1] else []
        if matches:
            ransomware = [m for m in matches if m.get("knownRansomwareCampaignUse") == "Known"]
            recent = matches[:5]
            findings.append(Finding(
                f"vuln:kev:{product}", "vulnerability", "high" if ransomware else "medium",
                f"{product} has {len(matches)} actively exploited vulnerabilities (CISA KEV)",
                f"Detected on {', '.join(hosts_list[:5])}{' (version ' + ', '.join(versions) + ')' if versions else ''}. "
                f"{len(ransomware)} of these are known to be used in ransomware campaigns. Most recent: "
                + "; ".join(f"{m['cveID']} ({m.get('dateAdded', '')})" for m in recent) + ".",
                "Confirm the installed version is patched against each listed CVE and enable automatic updates.",
                {"hosts": hosts_list, "versions": versions, "cves": [m["cveID"] for m in matches[:25]]},
            ))
        if versions and product in {"Apache HTTP Server", "nginx", "PHP", "Microsoft IIS", "Jenkins", "Microsoft Exchange / OWA"}:
            findings.append(Finding(f"vuln:banner:{product}", "vulnerability", "low", f"{product} version disclosed",
                                    f"Response headers reveal {product} {', '.join(versions)}, helping attackers pick exploits.",
                                    "Hide version numbers in server headers.", {"hosts": hosts_list}))
    summary = {"pages_checked": len(pages), "kev_entries": len(kev),
               "technologies": {k: {"hosts": sorted(v["hosts"]), "versions": sorted(v["versions"])} for k, v in tech.items()}}
    return findings, summary
