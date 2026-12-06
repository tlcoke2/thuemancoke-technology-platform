"""Security controls shared by the API: headers, rate limiting and a safe
outbound website scanner used by the public Security Lab demo."""

from __future__ import annotations

import http.client
import ipaddress
import re
import socket
import ssl
import threading
import time
from collections import defaultdict, deque
from urllib.parse import urljoin, urlsplit

from fastapi import HTTPException, Request
from starlette.middleware.base import BaseHTTPMiddleware

# ---------------------------------------------------------------------------
# Security headers
# ---------------------------------------------------------------------------

SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-site",
    # The API only ever returns JSON, so nothing may be loaded or framed.
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Cache-Control": "no-store",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        # Do not advertise the server stack.
        if "server" in response.headers:
            del response.headers["server"]
        return response


# ---------------------------------------------------------------------------
# Rate limiting (in-memory, per client IP, per bucket)
# ---------------------------------------------------------------------------

def client_ip(request: Request) -> str:
    # Railway and Cloudflare sit in front of the app. Cloudflare's header is
    # the most trustworthy; fall back to the left-most forwarded address.
    cf = request.headers.get("cf-connecting-ip")
    if cf:
        return cf.strip()
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str, limit: int, window_seconds: int) -> None:
        now = time.monotonic()
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] > window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                retry = int(window_seconds - (now - hits[0])) + 1
                raise HTTPException(
                    status_code=429,
                    detail="Too many requests. Please try again later.",
                    headers={"Retry-After": str(retry)},
                )
            hits.append(now)
            if len(self._hits) > 50_000:  # bound memory under attack
                self._hits.clear()

    def count(self, key: str, window_seconds: int) -> int:
        now = time.monotonic()
        with self._lock:
            hits = self._hits.get(key)
            if not hits:
                return 0
            while hits and now - hits[0] > window_seconds:
                hits.popleft()
            return len(hits)

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)


limiter = RateLimiter()


def rate_limit(bucket: str, limit: int, window_seconds: int):
    """FastAPI dependency factory."""

    def dependency(request: Request) -> None:
        limiter.check(f"{bucket}:{client_ip(request)}", limit, window_seconds)

    return dependency


# ---------------------------------------------------------------------------
# Header injection guard for outbound email
# ---------------------------------------------------------------------------

def single_line(value: str | None, max_len: int = 200) -> str:
    if not value:
        return ""
    return " ".join(value.replace("\r", " ").replace("\n", " ").split())[:max_len]


# ---------------------------------------------------------------------------
# Website security scanner (SSRF-safe)
# ---------------------------------------------------------------------------

CHECKED_HEADERS = [
    ("strict-transport-security", "HSTS", "Forces browsers to use HTTPS and blocks downgrade attacks.", 20),
    ("content-security-policy", "Content-Security-Policy", "Limits where scripts can load from, the main defence against XSS.", 20),
    ("x-frame-options", "Clickjacking protection", "Stops other sites embedding your pages to trick visitors.", 10),
    ("x-content-type-options", "MIME sniffing protection", "Stops browsers treating uploads or data as executable content.", 10),
    ("referrer-policy", "Referrer-Policy", "Prevents private URLs leaking to third parties.", 10),
    ("permissions-policy", "Permissions-Policy", "Switches off camera, microphone and other powerful features you do not use.", 10),
]

MAX_REDIRECTS = 4
USER_AGENT = "TCL-SecurityLab/1.0 (+https://thuemancokelimited.com/#security-lab)"
TIMEOUT = 6


class ScanError(ValueError):
    pass


def _public_ip(host: str) -> str:
    try:
        infos = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except socket.gaierror as exc:
        raise ScanError("That domain could not be found.") from exc
    addresses = {info[4][0] for info in infos}
    for addr in addresses:
        ip = ipaddress.ip_address(addr.split("%")[0])
        if not ip.is_global or ip.is_multicast:
            raise ScanError("Only public websites can be scanned.")
    # Prefer IPv4 for compatibility.
    return sorted(addresses, key=lambda a: ":" in a)[0]


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection to a pre-validated IP, with SNI/cert checks on the host
    name. Pinning the IP closes the DNS-rebinding gap between check and use."""

    def __init__(self, host: str, ip: str, port: int):
        super().__init__(host, port, timeout=TIMEOUT, context=ssl.create_default_context())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host: str, ip: str, port: int):
        super().__init__(host, port, timeout=TIMEOUT)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


def normalise_target(raw: str) -> str:
    raw = (raw or "").strip()
    if not raw:
        raise ScanError("Enter a website address.")
    if "://" not in raw:
        raw = "https://" + raw
    parts = urlsplit(raw)
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ScanError("Enter a valid website address, for example example.com.")
    if parts.username or parts.password:
        raise ScanError("Addresses containing credentials are not allowed.")
    if parts.port not in (None, 80, 443):
        raise ScanError("Only standard web ports (80 and 443) can be scanned.")
    host = parts.hostname.lower().rstrip(".")
    try:
        ipaddress.ip_address(host.strip("[]"))
        is_ip = True
    except ValueError:
        is_ip = False
    if is_ip:
        raise ScanError("Enter a domain name rather than an IP address.")
    if "." not in host or len(host) > 253:
        raise ScanError("Enter a valid public domain name.")
    return f"{parts.scheme}://{host}{parts.path or '/'}"


def _fetch(url: str) -> tuple[int, dict[str, str], str | None, dict]:
    status, headers, location, tls, _ = _request(url, 0)
    return status, headers, location, tls


def fetch_page(url: str, max_body: int = 262_144) -> dict:
    """GET a public URL (SSRF-safe, redirects re-validated) and return the
    final status, headers, TLS details and at most ``max_body`` bytes of body."""
    current = normalise_target(url) if "://" not in url else url
    normalise_target(current)  # validates scheme, host and port
    for _ in range(MAX_REDIRECTS + 1):
        status, headers, location, tls, body = _request(current, max_body)
        if status in (301, 302, 303, 307, 308) and location:
            current = normalise_target(urljoin(current, location))
            continue
        break
    return {"url": current, "status": status, "headers": headers, "tls": tls,
            "body": body.decode("utf-8", "replace")}


def _request(url: str, max_body: int) -> tuple[int, dict[str, str], str | None, dict, bytes]:
    parts = urlsplit(url)
    host = parts.hostname or ""
    port = parts.port or (443 if parts.scheme == "https" else 80)
    ip = _public_ip(host)
    conn_cls = _PinnedHTTPSConnection if parts.scheme == "https" else _PinnedHTTPConnection
    conn = conn_cls(host, ip, port)
    tls: dict = {}
    try:
        path = parts.path or "/"
        if parts.query:
            path += "?" + parts.query
        conn.request("GET", path, headers={
            "Host": host,
            "User-Agent": USER_AGENT,
            "Accept": "text/html,*/*;q=0.5",
        })
        resp = conn.getresponse()
        headers = {k.lower(): v for k, v in resp.getheaders()}
        if parts.scheme == "https" and conn.sock is not None:
            tls = {"version": conn.sock.version()}
            cert = conn.sock.getpeercert() or {}
            if cert.get("notAfter"):
                expires = ssl.cert_time_to_seconds(cert["notAfter"])
                tls["days_remaining"] = int((expires - time.time()) // 86400)
        location = headers.get("location")
        body = resp.read(max_body) if max_body else b""
        return resp.status, headers, location, tls, body
    except ssl.SSLError as exc:
        raise ScanError("The site's HTTPS certificate could not be verified.") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise ScanError("The site did not respond in time.") from exc
    finally:
        conn.close()


HSTS_RECOMMENDED = 15_552_000  # 180 days


def _hsts_result(value: str, why: str, weight: int) -> tuple[bool | None, str, int]:
    """max-age=0 tells browsers to forget HSTS, so it is a failure, not a pass.
    A short max-age is a partial pass (passed=None renders as a warning)."""
    match = re.search(r"max-age\s*=\s*\"?(\d+)", value, re.I)
    age = int(match.group(1)) if match else 0
    if age <= 0:
        return False, "HSTS is switched off (max-age=0 or missing). Set a max-age of at least 6 months.", 0
    if age < HSTS_RECOMMENDED:
        days = age // 86400
        return None, f"max-age is only {days} day(s). Raise it to at least 6 months (15552000).", weight // 2
    return True, why, weight


def scan_website(raw: str) -> dict:
    url = normalise_target(raw)
    redirects: list[str] = []
    https_redirect = None

    # Check whether plain HTTP is upgraded to HTTPS.
    host = urlsplit(url).hostname
    try:
        status, headers, location, _ = _fetch(f"http://{host}/")
        https_redirect = bool(location and location.lower().startswith("https://"))
    except ScanError:
        https_redirect = None

    status = 0
    headers: dict[str, str] = {}
    tls: dict = {}
    current = url
    for _ in range(MAX_REDIRECTS + 1):
        status, headers, location, tls = _fetch(current)
        if status in (301, 302, 303, 307, 308) and location:
            nxt = normalise_target(urljoin(current, location))
            redirects.append(nxt)
            current = nxt
            continue
        break

    checks = []
    score = 0
    for key, label, why, weight in CHECKED_HEADERS:
        present = key in headers
        if key == "x-frame-options" and not present:
            present = "frame-ancestors" in headers.get("content-security-policy", "")
        if key == "strict-transport-security" and present:
            present, why, earned = _hsts_result(headers[key], why, weight)
            score += earned
        elif present:
            score += weight
        checks.append({"id": key, "label": label, "passed": present, "why": why,
                       "value": headers.get(key, "")[:300]})

    uses_https = urlsplit(current).scheme == "https"
    checks.insert(0, {"id": "https", "label": "HTTPS with a valid certificate", "passed": uses_https,
                      "why": "Encrypts traffic and proves the site is genuine.",
                      "value": tls.get("version", "") if uses_https else ""})
    if uses_https:
        score += 10
    checks.insert(1, {"id": "http-redirect", "label": "HTTP upgrades to HTTPS", "passed": bool(https_redirect),
                      "why": "Visitors who type the address without https:// are protected too.",
                      "value": ""})
    if https_redirect:
        score += 5

    leaks = [h for h in ("server", "x-powered-by", "x-aspnet-version") if h in headers
             and any(ch.isdigit() for ch in headers[h])]
    checks.append({"id": "banner", "label": "No software version disclosure", "passed": not leaks,
                   "why": "Version numbers help attackers pick known exploits.",
                   "value": ", ".join(f"{h}: {headers[h]}" for h in leaks)[:300]})
    if not leaks:
        score += 5

    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 55 else "D" if score >= 35 else "F"
    return {
        "target": url,
        "final_url": current,
        "status": status,
        "redirects": redirects,
        "score": min(score, 100),
        "grade": grade,
        "tls": tls,
        "checks": checks,
    }
