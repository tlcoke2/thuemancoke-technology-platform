# Security Policy

Thueman Coke Limited takes the security of this website, its API and our clients' data seriously.

## Reporting a vulnerability

Please report suspected vulnerabilities privately using the contact details in
[`/.well-known/security.txt`](https://thuemancokelimited.com/.well-known/security.txt)
or the enquiry form at https://thuemancokelimited.com/#contact (choose "Cybersecurity & Governance").

- Do not open a public GitHub issue for security problems.
- Include the affected URL or endpoint, steps to reproduce and the impact you observed.
- We aim to acknowledge reports within 3 working days and to keep you informed until the issue is resolved.
- Please do not access or modify other people's data, degrade the service, or run automated scans that generate heavy traffic.

We will not pursue action against good-faith research that follows these guidelines.

## Controls in this repository

| Area | Control |
| --- | --- |
| Website | Pre-rendered static site on GitHub Pages behind Cloudflare; strict Content-Security-Policy; no third-party trackers, ads or font services; `security.txt` |
| API | Security headers on every response (HSTS, CSP, X-Frame-Options, nosniff, Referrer-Policy, Permissions-Policy); OpenAPI docs disabled in production; strict Pydantic validation |
| Abuse protection | Per-IP rate limits on the contact form (5 per 10 min, 20 per day) and Security Lab scanner (10 per hour); CRM key lockout after 8 failed attempts in 15 minutes; spam honeypot field |
| Security Lab scanner | Outbound requests only to public IP addresses on ports 80/443, DNS-pinned connections (no DNS rebinding), no credentials or IP-literal targets, redirects re-validated, 6-second timeouts, response bodies never read |
| Email | Header-injection-safe subject lines for enquiry notifications |
| Container | Runs as an unprivileged user, no server version banner |
| Supply chain | CodeQL analysis on every push and weekly; Dependabot for npm, pip and GitHub Actions |
| Secrets | `.env` files and local databases are git-ignored; the CRM key lives only in Railway |

## Production hardening checklist (owner actions)

These settings live outside the code and must be applied in the provider dashboards.

### 1. Cloudflare response headers for the website

GitHub Pages cannot send security headers, and a `<meta>` CSP cannot cover framing or HSTS.
In Cloudflare → **Rules → Transform Rules → Modify Response Header**, create a rule for
`(http.host eq "thuemancokelimited.com" or http.host eq "www.thuemancokelimited.com")` that **sets**:

```text
Strict-Transport-Security: max-age=31536000; includeSubDomains
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=(), payment=()
Cross-Origin-Opener-Policy: same-origin
```

Also enable: **SSL/TLS → Edge Certificates → Always Use HTTPS**, **Minimum TLS Version 1.2**,
and **Automatic HTTPS Rewrites**. Then run the Security Lab website scan on
`thuemancokelimited.com` and confirm an A grade.

### 2. Email anti-spoofing (DNS in Cloudflare)

- **Fix the SPF record.** It is currently stored as separate quoted strings
  (`"v=spf1" "a" "mx" ...`), which receivers join without spaces, making it invalid.
  Replace it with a single string listing only the services that really send mail for the domain, for example:
  `v=spf1 a mx include:websitewelcome.com ~all`
- **Add DMARC.** Create a TXT record at `_dmarc` with `v=DMARC1; p=none; rua=mailto:<reporting address>`
  (Cloudflare → Email → DMARC Management can provide a free reporting address). After two to four weeks
  of clean reports, move to `p=quarantine` and then `p=reject`.
- **Enable DNSSEC** in Cloudflare → DNS → Settings, then add the DS record at the registrar (HostGator).
- Optional: add a CAA record limiting certificate issuance to the authorities you use.

### 3. Railway (API)

- Set `APP_ENV=production` so interactive API docs stay disabled.
- Use a long random `CRM_ADMIN_KEY` (at least 32 characters) and rotate it if it may have been shared.
- Keep `ALLOWED_ORIGINS` limited to the production website origins.
- Prefer routing all API traffic through Cloudflare (proxied DNS record) so the client IP used for rate limiting is reliable.

### 4. GitHub

- Enable **secret scanning** and **push protection** (Settings → Code security).
- Protect `main` with required reviews and required CodeQL checks.
