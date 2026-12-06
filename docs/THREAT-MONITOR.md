# TCL Threat Monitor

Internal tool for running passive external threat assessments on prospects and clients, and for monitoring client domains continuously.

- **Dashboard:** https://thuemancokelimited.com/threat.html (same admin key as the Sales CRM; `noindex`, disallowed in `robots.txt`)
- **API:** `/api/threat/*` on the Railway API, protected by `CRM_ADMIN_KEY`
- **Storage:** Railway PostgreSQL tables `threat_domains` and `threat_scans`, created automatically on start
- **Code:** `backend/app/threat/`, tests in `backend/tests/test_threat_monitor.py`

## What a scan checks

| Engine | Source | Finds |
| --- | --- | --- |
| Email & DNS | DNS-over-HTTPS | Missing/malformed SPF, DMARC policy, DKIM, DNSSEC, CAA |
| Attack surface | Certificate-transparency logs (crt.sh, CertSpotter), DNS, ordinary HTTPS visits | Subdomains, **dangling CNAMEs (subdomain takeover)**, exposed dev/admin hosts, invalid or expiring certificates, website security headers |
| Lookalike domains | DNS | Registered typo/impersonation domains; brand + keyword domains that receive email are rated high |
| Vulnerability watch | Public home pages + CISA KEV catalogue | Detected software (WordPress, Exchange, Citrix, Fortinet, PHP, etc.), actively exploited CVEs for those products, end-of-life versions, version banners |
| Dark-web / breach exposure | Have I Been Pwned v3 domain search | Staff accounts in known breaches and what data was exposed |

All checks are **passive**: they read only public information and never log in, probe ports or attempt exploits, so they can be run on prospects. Breach data is only available for domains verified in your HIBP dashboard, so it applies to clients who let you verify their domain (a DNS TXT record or an email to their security contact).

## Scoring

Score starts at 100. Penalties per finding: critical 25, high 12, medium 5, low 2, with caps per severity. Lookalike domains (registered by third parties) can cost at most 15 points in total. Grade: A ≥ 90, B ≥ 75, C ≥ 60, D ≥ 40, otherwise F. Any critical finding limits the grade to C.

## Monitoring and alerts

Tick **Continuous monitoring** for a client to re-scan every day, week or month. A scheduler in the API process checks every 10 minutes and claims each due domain atomically. When a re-scan finds new medium-or-worse issues, an email goes to `THREAT_ALERT_TO` (or `CONTACT_TO_EMAIL`) through Resend (`RESEND_API_KEY`) or the existing SMTP settings. Alerts go to the TCL team only; you decide what to send the client.

## Railway settings

| Variable | Purpose |
| --- | --- |
| `HIBP_API_KEY` | Enables breach monitoring (Have I Been Pwned subscription) |
| `THREAT_ALERT_TO` / `THREAT_ALERT_FROM` | Alert recipient and sender (sender must be a verified Resend or SMTP address) |
| `RESEND_API_KEY` | Optional; otherwise SMTP settings are used |
| `THREAT_MONITOR_ENABLED` | `false` to stop scheduled scans; defaults on in production |

Keep the API at **one replica** unless you move the scheduler to a separate worker (the atomic claim prevents duplicates, but each replica would poll).

## Sales workflow

1. In the CRM, click **Security scan** on a lead with a website. The Threat Monitor opens pre-filled.
2. Run the scan (about a minute), open **Report**, then **Client report (PDF)**.
3. Send the PDF with the outreach email "We found N issues attackers can see on <domain>" (see `marketing/`).
4. When they sign, change the relationship to **Client**, tick **authorisation on file**, verify their domain in HIBP and switch on monitoring.
