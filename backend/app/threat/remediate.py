"""One-click remediation for Threat Monitor findings.

build_plan() turns a scan's findings into concrete actions:

* "auto" actions are DNS changes (SPF, DMARC, CAA, removing dangling CNAMEs)
  and website security headers that can be applied through the Cloudflare
  API in one click when the domain's DNS is on Cloudflare;
* "manual" actions carry exact copy-paste values and steps for anything that
  needs the registrar, the hosting provider or a human decision.

apply_cloudflare() applies selected auto actions with an API token supplied
for that request only (never stored) and returns what changed, including the
previous values, so every change can be reverted."""

from __future__ import annotations

import json
import logging
import re
import urllib.error
import urllib.parse
import urllib.request

from .common import Resolver

logger = logging.getLogger("thueman-coke-api.threat")

CF_API = "https://api.cloudflare.com/client/v4"
CF_CAS = ["letsencrypt.org", "pki.goog", "digicert.com", "sectigo.com", "ssl.com", "comodoca.com"]
SECURITY_HEADERS = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "SAMEORIGIN",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=()",
    "Content-Security-Policy": "frame-ancestors 'self'; upgrade-insecure-requests; object-src 'none'; base-uri 'self'",
}
HEADER_RULE_REF = "tcl_security_headers"
SPF_PROVIDERS = [("outlook.com", "include:spf.protection.outlook.com"), ("google.com", "include:_spf.google.com"),
                 ("googlemail.com", "include:_spf.google.com"), ("zoho", "include:zoho.com"),
                 ("secureserver.net", "include:secureserver.net"), ("mimecast", "include:_netblocks.mimecast.com")]


def dns_provider(domain: str, dns: Resolver) -> str:
    servers = [n.lower().rstrip(".") for n in dns.records(domain, "NS")]
    if servers and all(n.endswith(".ns.cloudflare.com") for n in servers):
        return "cloudflare"
    ns = " ".join(servers)
    for marker, name in (("awsdns", "Amazon Route 53"), ("domaincontrol", "GoDaddy"), ("hostgator", "HostGator"),
                         ("azure-dns", "Azure DNS"), ("googledomains", "Google"), ("registrar-servers", "Namecheap")):
        if marker in ns:
            return name
    return "other"


def _spf_for(mx: list[str]) -> str:
    joined = " ".join(mx).lower()
    includes = sorted({inc for marker, inc in SPF_PROVIDERS if marker in joined})
    return "v=spf1 " + " ".join(["mx", *includes]) + " ~all"


def _action(id_, finding, title, mode, steps, change=None):
    return {"id": id_, "finding": finding, "title": title, "mode": mode, "steps": steps, "change": change}


def build_plan(domain: str, findings: list[dict], dns: Resolver | None = None) -> dict:
    dns = dns or Resolver()
    provider = dns_provider(domain, dns)
    keys = {f["key"]: f for f in findings}
    mx = dns.records(domain, "MX")
    spf = [r for r in dns.txt(domain) if r.lower().startswith("v=spf1")]
    dmarc = [r for r in dns.txt(f"_dmarc.{domain}") if r.lower().startswith("v=dmarc1")]
    actions = []

    if "email:spf-missing" in keys:
        value = _spf_for(mx)
        actions.append(_action("spf-create", "email:spf-missing", "Publish an SPF record", "auto",
                               [f"Add a TXT record on {domain} with the value: {value}",
                                "If you send through other services (newsletters, CRM, invoicing), add their include: entries before ~all."],
                               {"op": "create", "type": "TXT", "name": domain, "content": value}))
    if "email:spf-permissive" in keys and spf:
        value = re.sub(r"\s[+?]?all\s*$", "", spf[0].strip()) + " ~all"
        actions.append(_action("spf-restrict", "email:spf-permissive", "Restrict SPF to listed senders", "auto",
                               [f"Change the SPF TXT record on {domain} to: {value}"],
                               {"op": "update", "type": "TXT", "name": domain, "match": spf[0], "content": value}))
    for k in ("email:spf-multiple", "email:spf-malformed", "email:spf-lookups"):
        if k in keys:
            actions.append(_action(k.split(":")[1], k, keys[k]["title"], "manual",
                                   [keys[k]["recommendation"], f"Current records: {' | '.join(spf) or 'none'}"]))

    strict = "v=DMARC1; p=quarantine; adkim=r; aspf=r; fo=1"
    if "email:dmarc-missing" in keys:
        # Start at quarantine only when SPF is in place; otherwise monitor first so legitimate mail is not lost.
        value = strict if spf else "v=DMARC1; p=none; fo=1"
        actions.append(_action("dmarc-create", "email:dmarc-missing", "Publish a DMARC policy", "auto",
                               [f"Add a TXT record on _dmarc.{domain} with the value: {value}",
                                "Add rua=mailto:<reports mailbox> to receive aggregate reports, then move to p=reject once reports are clean."],
                               {"op": "create", "type": "TXT", "name": f"_dmarc.{domain}", "content": value}))
    if dmarc and ("email:dmarc-monitor" in keys or "email:dmarc-pct" in keys):
        value = re.sub(r"p=none", "p=quarantine", dmarc[0], flags=re.I)
        value = re.sub(r";?\s*pct=\d+", "", value, flags=re.I)
        actions.append(_action("dmarc-enforce", "email:dmarc-monitor" if "email:dmarc-monitor" in keys else "email:dmarc-pct",
                               "Enforce the DMARC policy", "auto",
                               [f"Change the TXT record on _dmarc.{domain} to: {value}",
                                "Check DMARC reports first: every legitimate sender must pass SPF or DKIM, or its mail will go to spam."],
                               {"op": "update", "type": "TXT", "name": f"_dmarc.{domain}", "match": dmarc[0], "content": value}))
    if "email:dkim-unseen" in keys:
        actions.append(_action("dkim", "email:dkim-unseen", "Enable DKIM signing", "manual",
                               ["Turn on DKIM in your email platform (Microsoft 365: Defender > Email authentication > DKIM; "
                                "Google Workspace: Admin > Apps > Gmail > Authenticate email) and publish the CNAME/TXT records it gives you."]))
    if "dns:caa-missing" in keys:
        cas = CF_CAS if provider == "cloudflare" else ["letsencrypt.org", "sectigo.com", "digicert.com"]
        actions.append(_action("caa", "dns:caa-missing", "Restrict which authorities may issue certificates", "auto",
                               [f"Add CAA records on {domain}: " + ", ".join(f'0 issue "{ca}"' for ca in cas),
                                "Check which authority issued your current certificates and make sure it is in the list."],
                               {"op": "create", "type": "CAA", "name": domain, "cas": cas}))
    if "dns:dnssec-off" in keys:
        steps = (["In Cloudflare: DNS > Settings > Enable DNSSEC, then add the DS record it shows at your domain registrar."]
                 if provider == "cloudflare" else ["Enable DNSSEC with your DNS host, then add the DS record at your registrar."])
        actions.append(_action("dnssec", "dns:dnssec-off", "Enable DNSSEC", "manual", steps))

    for k, f in keys.items():
        if k.startswith("surface:takeover:"):
            host = k.split(":", 2)[2]
            actions.append(_action(f"takeover-{host}", k, f"Remove dangling record {host}", "auto",
                                   [f"Delete the CNAME record {host} (it points to {f.get('evidence', {}).get('cname', 'a deleted service')}), "
                                    "or re-create the resource it points to."],
                                   {"op": "delete", "type": "CNAME", "name": host}))

    missing_headers = [k.split(":", 1)[1] for k in keys if k.startswith("web:") and k.split(":", 1)[1] in {h.lower() for h in SECURITY_HEADERS}]
    if missing_headers:
        headers = {h: v for h, v in SECURITY_HEADERS.items() if h.lower() in missing_headers}
        actions.append(_action("headers", ",".join(f"web:{h}" for h in missing_headers), "Add website security headers", "auto",
                               ["Cloudflare: Rules > Transform Rules > Modify Response Header > Set static, for all incoming requests:"] +
                               [f"  {h}: {v}" for h, v in headers.items()] +
                               ["Other hosts: add the same headers in the web server or CMS (e.g. .htaccess Header always set ...)."],
                               {"op": "headers", "headers": headers}))

    handled = {a["finding"] for a in actions} | {h for a in actions for h in a["finding"].split(",")}
    for f in findings:
        if f["key"] not in handled and f["category"] not in ("lookalike",) and f["severity"] != "info":
            actions.append(_action(f"manual-{f['key']}", f["key"], f["title"], "manual", [f["recommendation"]]))
    lookalikes = [f for f in findings if f["category"] == "lookalike" and f["severity"] in ("high", "medium")]
    if lookalikes:
        actions.append(_action("lookalikes", "lookalike", f"Act on {len(lookalikes)} lookalike domain(s)", "manual",
                               ["Check ownership with WHOIS; warn finance staff and clients; report phishing use to the registrar's abuse contact "
                                "and to Google Safe Browsing; consider registering the most convincing variants yourself."] +
                               [f"  {f['key'].split(':', 1)[1]}" for f in lookalikes[:15]]))
    for a in actions:
        if a["mode"] == "auto" and provider != "cloudflare":
            a["mode"] = "manual"
    return {"domain": domain, "provider": provider, "auto_available": provider == "cloudflare", "actions": actions}


class CloudflareError(Exception):
    pass


def safe_cf_message(exc: Exception) -> str:
    """A fixed, user-safe description of a Cloudflare failure (raw error text is only logged)."""
    text = str(exc).lower()
    if any(w in text for w in ("auth", "token", "header", "permission", "forbidden", "unauthor")):
        return "Cloudflare rejected the API token. Check it is valid and has Zone DNS Edit and Transform Rules Edit for this zone."
    if "zone" in text:
        return "The token cannot see a Cloudflare zone for this domain."
    if "already exists" in text or "identical" in text:
        return "Cloudflare reports the record already exists."
    return "Cloudflare refused this change. Review it in the Cloudflare dashboard."


def _cf(method: str, path: str, token: str, body=None, opener=urllib.request.urlopen):
    req = urllib.request.Request(CF_API + path, method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"})
    try:
        with opener(req, timeout=20) as resp:  # noqa: S310 - fixed Cloudflare API host
            data = json.loads(resp.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            data = json.loads(exc.read() or b"{}")
        except Exception:  # noqa: BLE001
            data = {}
        if exc.code == 404 and method == "GET":
            return None
        msg = "; ".join(e.get("message", "") for e in data.get("errors", [])) or f"HTTP {exc.code}"
        raise CloudflareError(msg) from exc
    if not data.get("success", True):
        raise CloudflareError("; ".join(e.get("message", "") for e in data.get("errors", [])) or "Cloudflare refused the request")
    return data.get("result")


def _zone(domain: str, token: str, cf) -> str:
    parts = domain.split(".")
    for i in range(len(parts) - 1):
        name = ".".join(parts[i:])
        zones = cf("GET", f"/zones?name={urllib.parse.quote(name)}", token) or []
        if zones:
            return zones[0]["id"]
    raise CloudflareError("This token cannot see a Cloudflare zone for the domain. Use a token with Zone:DNS:Edit for it.")


def _apply_dns(zone: str, change: dict, token: str, cf) -> dict:
    name, rtype = change["name"], change["type"]
    existing = cf("GET", f"/zones/{zone}/dns_records?type={rtype}&name={urllib.parse.quote(name)}", token) or []
    if change["op"] == "create":
        if rtype == "CAA":
            have = {(r.get("data") or {}).get("value") for r in existing}
            made = [cf("POST", f"/zones/{zone}/dns_records", token,
                       {"type": "CAA", "name": name, "ttl": 3600, "data": {"flags": 0, "tag": "issue", "value": ca}})["id"]
                    for ca in change["cas"] if ca not in have]
            return {"created": made}
        content = change["content"]
        clash = [r for r in existing if r["content"].strip('"').lower().split()[0:1] == content.lower().split()[0:1]]
        if clash:
            return {"skipped": "A record of this kind already exists; review it manually.", "existing": clash[0]["content"]}
        rec = cf("POST", f"/zones/{zone}/dns_records", token, {"type": rtype, "name": name, "content": content, "ttl": 3600})
        return {"created": [rec["id"]]}
    if change["op"] == "update":
        target = next((r for r in existing if r["content"].strip('"') == change["match"]), None)
        if not target:
            return {"skipped": "The record changed since the scan; re-scan and try again."}
        cf("PATCH", f"/zones/{zone}/dns_records/{target['id']}", token, {"content": change["content"]})
        return {"updated": target["id"], "previous": target["content"]}
    if change["op"] == "delete":
        removed = []
        for r in existing:
            cf("DELETE", f"/zones/{zone}/dns_records/{r['id']}", token)
            removed.append({"id": r["id"], "previous": f"{r['name']} CNAME {r['content']}"})
        return {"deleted": removed}
    raise CloudflareError("Unknown change")


def _apply_headers(zone: str, headers: dict, token: str, cf) -> dict:
    path = f"/zones/{zone}/rulesets/phases/http_response_headers_transform/entrypoint"
    current = cf("GET", path, token)
    rules = [r for r in (current or {}).get("rules", []) if r.get("ref") != HEADER_RULE_REF]
    keep = [{k: r[k] for k in ("id", "ref", "action", "action_parameters", "expression", "description", "enabled") if k in r} for r in rules]
    keep.append({"ref": HEADER_RULE_REF, "description": "Security headers (TCL Threat Monitor)", "expression": "true", "enabled": True,
                 "action": "rewrite",
                 "action_parameters": {"headers": {h: {"operation": "set", "value": v} for h, v in headers.items()}}})
    cf("PUT", path, token, {"rules": keep})
    return {"headers_set": list(headers)}


def apply_cloudflare(domain: str, actions: list[dict], token: str, cf=None) -> list[dict]:
    cf = cf or _cf
    zone = _zone(domain, token, cf)
    results = []
    for a in actions:
        change = a.get("change") or {}
        try:
            out = _apply_headers(zone, change["headers"], token, cf) if change.get("op") == "headers" else _apply_dns(zone, change, token, cf)
            results.append({"id": a["id"], "ok": "skipped" not in out, **out})
        except CloudflareError as exc:
            logger.warning("Cloudflare fix %s failed for %s: %s", a["id"], domain, exc)
            results.append({"id": a["id"], "ok": False, "error": safe_cf_message(exc)})
    return results
