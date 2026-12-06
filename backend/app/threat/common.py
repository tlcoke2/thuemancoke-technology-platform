"""Shared helpers for TCL Threat Monitor engines: DNS-over-HTTPS lookups,
outbound JSON fetches to fixed intelligence sources, and the Finding type."""

from __future__ import annotations

import json
import re
import threading
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass, field

DOH_URL = "https://cloudflare-dns.com/dns-query"
HTTP_TIMEOUT = 8
USER_AGENT = "TCL-ThreatMonitor/1.0 (+https://thuemancokelimited.com/cyber-security.html)"

SEVERITY_ORDER = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")

RR_TYPES = {"A": 1, "NS": 2, "CNAME": 5, "MX": 15, "TXT": 16, "AAAA": 28, "DS": 43, "CAA": 257}


@dataclass
class Finding:
    """One observation from an engine. ``key`` must be stable between scans so
    monitoring can tell new findings from ones already reported."""

    key: str
    category: str
    severity: str
    title: str
    detail: str
    recommendation: str = ""
    evidence: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return asdict(self)


def clean_domain(raw: str) -> str:
    d = (raw or "").strip().lower()
    d = re.sub(r"^[a-z]+://", "", d).split("/")[0].split(":")[0].rstrip(".")
    if d.startswith("www."):
        d = d[4:]
    if not DOMAIN_RE.match(d):
        raise ValueError("Enter a valid domain such as example.com.")
    return d


def get_json(url: str, headers: dict | None = None, timeout: int = HTTP_TIMEOUT, limit: int = 20_000_000):
    """GET JSON from a fixed, trusted intelligence endpoint (never user-supplied hosts)."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 - fixed https hosts only
        status = resp.status
        data = resp.read(limit + 1)
    if len(data) > limit:
        raise ValueError("Response too large")
    return status, (json.loads(data) if data else None)


class Resolver:
    """Small DNS-over-HTTPS client with a per-scan cache (thread-safe)."""

    def __init__(self, fetch=None):
        self._fetch = fetch or get_json
        self._cache: dict[tuple[str, str], dict] = {}
        self._lock = threading.Lock()

    def query(self, name: str, rtype: str) -> dict:
        key = (name.lower(), rtype)
        with self._lock:
            if key in self._cache:
                return self._cache[key]
        url = f"{DOH_URL}?name={urllib.parse.quote(name)}&type={rtype}"
        try:
            _, data = self._fetch(url, {"Accept": "application/dns-json"}, 6)
        except Exception:  # network failure is "unknown", never a crash
            data = {"Status": -1}
        data = data or {"Status": -1}
        with self._lock:
            self._cache[key] = data
        return data

    def records(self, name: str, rtype: str) -> list[str]:
        want = RR_TYPES[rtype]
        return [a["data"] for a in self.query(name, rtype).get("Answer", []) if a.get("type") == want]

    def txt(self, name: str) -> list[str]:
        return [r.replace('" "', "").strip('"') for r in self.records(name, "TXT")]

    def exists(self, name: str) -> bool | None:
        """True if the name has any A/AAAA/MX/NS record, False if NXDOMAIN, None if unknown."""
        status = None
        for rtype in ("A", "NS", "MX"):
            data = self.query(name, rtype)
            status = data.get("Status")
            if status == 3:
                return False
            if data.get("Answer"):
                return True
        return None if status == -1 else False
