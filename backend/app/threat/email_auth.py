"""Email anti-spoofing and DNS integrity checks (SPF, DMARC, DKIM, MX, DNSSEC, CAA)."""

from __future__ import annotations

import re

from .common import Finding, Resolver

DKIM_SELECTORS = ["default", "google", "selector1", "selector2", "k1", "resend", "mail", "dkim", "s1", "s2", "mandrill", "smtp"]


def parse_spf(record: str) -> dict:
    valid = bool(re.match(r"^v=spf1(\s|$)", record, re.I))
    terms = record.split()[1:] if valid else []
    all_term = next((t for t in terms if t.lower().endswith("all")), None)
    lookups = sum(1 for t in terms if re.match(r"^[+~?-]?(include:|a\b|a:|mx\b|mx:|ptr|exists:|redirect=)", t, re.I))
    return {"valid": valid, "all": all_term, "lookups": lookups}


def parse_dmarc(record: str) -> dict:
    tags = {}
    for part in record.split(";"):
        if "=" in part:
            k, v = part.split("=", 1)
            tags[k.strip().lower()] = v.strip()
    return {"policy": tags.get("p", "").lower(), "pct": tags.get("pct", "100"), "rua": tags.get("rua"), "sp": tags.get("sp")}


def check_email(domain: str, dns: Resolver) -> tuple[list[Finding], dict]:
    findings: list[Finding] = []
    mx = dns.records(domain, "MX")
    spf_records = [r for r in dns.txt(domain) if r.lower().startswith("v=spf1")]
    dmarc_records = [r for r in dns.txt(f"_dmarc.{domain}") if r.lower().startswith("v=dmarc1")]
    summary: dict = {"mx": mx, "spf": spf_records, "dmarc": dmarc_records}

    if len(spf_records) == 0:
        findings.append(Finding("email:spf-missing", "email", "high", "No SPF record",
                                f"{domain} publishes no SPF policy, so receivers cannot tell legitimate senders from forgers.",
                                "Publish a single SPF TXT record listing your real mail senders, ending in ~all or -all."))
    elif len(spf_records) > 1:
        findings.append(Finding("email:spf-multiple", "email", "high", "Multiple SPF records",
                                "More than one SPF record makes SPF fail with a permanent error.",
                                "Merge them into one record.", {"records": spf_records}))
    else:
        spf = parse_spf(spf_records[0])
        summary["spf_parsed"] = spf
        if not spf["valid"]:
            findings.append(Finding("email:spf-malformed", "email", "high", "Malformed SPF record",
                                    "The SPF record does not start with 'v=spf1 ' (often caused by splitting it into quoted pieces), so receivers ignore it.",
                                    "Re-enter it as one string, e.g. v=spf1 include:<provider> ~all.", {"record": spf_records[0]}))
        elif not spf["all"] or spf["all"].lstrip("+").lower() in {"all", "?all"}:
            findings.append(Finding("email:spf-permissive", "email", "medium", "SPF does not restrict senders",
                                    f"The policy ends with '{spf['all'] or 'nothing'}', which allows any server to send.",
                                    "End the record with ~all (soft fail) or -all (hard fail).", {"record": spf_records[0]}))
        if spf["lookups"] > 10:
            findings.append(Finding("email:spf-lookups", "email", "medium", "SPF exceeds 10 DNS lookups",
                                    "Receivers stop evaluating after 10 lookups and treat SPF as failed.",
                                    "Flatten or remove unused includes.", {"lookups": spf["lookups"]}))

    if not dmarc_records:
        findings.append(Finding("email:dmarc-missing", "email", "high", "No DMARC policy",
                                "Without DMARC, forged email using this domain is delivered to recipients. This enables invoice fraud and phishing.",
                                "Publish _dmarc TXT 'v=DMARC1; p=none; rua=mailto:<reports>' then move to quarantine/reject."))
    else:
        d = parse_dmarc(dmarc_records[0])
        summary["dmarc_parsed"] = d
        if d["policy"] == "none":
            findings.append(Finding("email:dmarc-monitor", "email", "medium", "DMARC is monitor-only (p=none)",
                                    "Spoofed email is still delivered; DMARC is only collecting reports.",
                                    "After reviewing reports, move to p=quarantine and then p=reject.", {"record": dmarc_records[0]}))
        elif d["policy"] in {"quarantine", "reject"} and d["pct"] not in ("100", ""):
            findings.append(Finding("email:dmarc-pct", "email", "low", "DMARC applies to only part of the mail",
                                    f"pct={d['pct']} means some spoofed mail is not acted on.", "Raise pct to 100.", {"record": dmarc_records[0]}))
        if not d["rua"]:
            findings.append(Finding("email:dmarc-no-reports", "email", "low", "DMARC has no reporting address",
                                    "Without rua reports you cannot see who is sending as your domain.", "Add rua=mailto:<reports address>."))

    dkim_found = [s for s in DKIM_SELECTORS if any("p=" in r for r in dns.txt(f"{s}._domainkey.{domain}"))]
    summary["dkim_selectors"] = dkim_found
    if mx and not dkim_found:
        findings.append(Finding("email:dkim-unseen", "email", "info", "No DKIM key found on common selectors",
                                "DKIM may use a custom selector. Without DKIM, DMARC relies on SPF alone.",
                                "Confirm your mail provider signs outgoing mail with DKIM."))

    signed = bool(dns.records(domain, "DS"))
    summary["dnssec"] = signed
    if not signed:
        findings.append(Finding("dns:dnssec-off", "dns", "low", "DNSSEC not enabled",
                                "DNS answers for this domain are not signed and could be forged in transit.",
                                "Enable DNSSEC at the DNS provider and add the DS record at the registrar."))
    caa = dns.records(domain, "CAA")
    summary["caa"] = caa
    if not caa:
        findings.append(Finding("dns:caa-missing", "dns", "info", "No CAA record",
                                "Any certificate authority may issue certificates for this domain.",
                                "Add CAA records naming the authorities you use."))
    return findings, summary
