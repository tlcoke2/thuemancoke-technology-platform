"""Lookalike (typosquat / impersonation) domain detection using DNS only."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

from .common import DOMAIN_RE, Finding, Resolver

HOMOGLYPHS = {"o": ["0"], "0": ["o"], "l": ["1", "i"], "i": ["1", "l"], "1": ["l", "i"], "e": ["3"], "a": ["4"],
              "s": ["5"], "m": ["rn", "nn"], "w": ["vv"], "d": ["cl"], "g": ["q"], "b": ["6"], "t": ["7"]}
KEYBOARD = {"q": "wa", "w": "qes", "e": "wrd", "r": "etf", "t": "ryg", "y": "tuh", "u": "yij", "i": "uok", "o": "ipl",
            "p": "ol", "a": "qsz", "s": "awdz", "d": "sefx", "f": "drgc", "g": "fthv", "h": "gyjb", "j": "hukn",
            "k": "jilm", "l": "kop", "z": "asx", "x": "zsdc", "c": "xdfv", "v": "cfgb", "b": "vghn", "n": "bhjm", "m": "njk"}
ALT_TLDS = ["com", "net", "org", "co", "io", "info", "biz", "online", "site", "co.uk", "uk", "com.jm", "jm", "us", "eu", "ae", "co.za", "ng", "ke"]
WORDS = ["login", "secure", "support", "portal", "mail", "verify", "account", "online", "group", "ltd"]
MAX_CANDIDATES = 400


def split_domain(domain: str) -> tuple[str, str]:
    parts = domain.split(".")
    if len(parts) >= 3 and parts[-2] in {"co", "com", "org", "net", "gov", "ac"} and len(parts[-1]) == 2:
        return ".".join(parts[:-2]), ".".join(parts[-2:])
    return ".".join(parts[:-1]), parts[-1]


def permutations(domain: str) -> list[str]:
    name, tld = split_domain(domain)
    out: set[str] = set()
    for i in range(len(name)):
        out.add(name[:i] + name[i + 1:])                       # omission
        out.add(name[:i] + name[i] + name[i:])                 # repetition
        if i < len(name) - 1:
            out.add(name[:i] + name[i + 1] + name[i] + name[i + 2:])  # transposition
            out.add(name[:i + 1] + "-" + name[i + 1:])         # hyphenation
        for g in HOMOGLYPHS.get(name[i], []):
            out.add(name[:i] + g + name[i + 1:])
        for k in KEYBOARD.get(name[i], ""):
            out.add(name[:i] + k + name[i + 1:])
    candidates = {f"{n}.{tld}" for n in out if n and not n.startswith("-") and not n.endswith("-")}
    candidates.update(f"{name}.{t}" for t in ALT_TLDS if t != tld)
    candidates.update(f"{name}-{w}.{tld}" for w in WORDS)
    candidates.update(f"{w}-{name}.{tld}" for w in WORDS[:4])
    candidates.discard(domain)
    valid = sorted(c for c in candidates if DOMAIN_RE.match(c))
    # Keep the most plausible first: same TLD, then alternative TLDs.
    valid.sort(key=lambda c: (not c.endswith("." + tld), c))
    return valid[:MAX_CANDIDATES]


def check_lookalikes(domain: str, dns: Resolver, allow: set[str] | None = None) -> tuple[list[Finding], dict]:
    allow = {a.lower() for a in (allow or set())}
    candidates = [c for c in permutations(domain) if c not in allow]

    def probe(c: str):
        if not dns.exists(c):
            return None
        mx = dns.records(c, "MX")
        a = dns.records(c, "A")
        return {"domain": c, "mx": bool(mx), "web": bool(a)}

    with ThreadPoolExecutor(max_workers=16) as pool:
        hits = [h for h in pool.map(probe, candidates) if h]

    name, _ = split_domain(domain)
    findings = []
    for h in hits:
        # Brand + keyword domains (brand-login.com) or the exact brand on another TLD are the most
        # convincing impersonations; single-letter typos of short names are often unrelated businesses.
        cand_name, _ = split_domain(h["domain"])
        convincing = cand_name == name or any(w in cand_name for w in WORDS) or len(name) >= 8
        if h["mx"] and convincing:
            sev, why = "high", "It can receive email and closely imitates your brand, a common phishing or invoice-fraud set-up."
        elif h["mx"] or (h["web"] and convincing):
            sev, why = "medium", "It can receive email or hosts a website that could imitate yours."
        else:
            sev, why = "low", "It is registered but not obviously in use, or may belong to an unrelated business."
        findings.append(Finding(f"lookalike:{h['domain']}", "lookalike", sev, f"Lookalike domain registered: {h['domain']}",
                                f"{h['domain']} resembles {domain}. {why}",
                                "Check ownership (WHOIS); if it is not yours, monitor it, warn staff and clients, and request a takedown through the registrar or hosting provider.",
                                h))
    return findings, {"candidates_checked": len(candidates), "registered": hits}
