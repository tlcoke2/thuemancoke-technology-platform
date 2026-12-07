# Enterprise readiness review: Thueman Coke Limited

*Reviewed 6 December 2026. Sources: Companies House record, the live site, a Threat Monitor scan of thuemancokelimited.com, and public tender portals.*

## Verdict

The **technology is ahead of the business wrapper.** The platform holds up to enterprise scrutiny: a secure site, Security Lab, Threat Monitor with one-click fixes, CRM, proposal engine and daily automation. What stops a procurement officer or enterprise buyer from shortlisting TCL today is mostly **evidence and paperwork**:

- certifications
- insurance
- case studies
- named people
- policies

Most of it can be fixed in 30–60 days for under £2,000.

| Area | Status | Score |
| --- | --- | --- |
| Legal and company compliance | Up to date: confirmation statement filed 1 April 2026, nothing outstanding | 🟢 |
| Certifications and assurance | None stated | 🔴 |
| Proof (case studies, references, team) | Team of 6 employees and 5 consultants with 15+ years of combined cyber intelligence experience (Leica Biosystems, Sanofi France, NHS England, Gordon Co Legal Services). Not yet shown on the site. | 🟡 |
| Website trust signals | Improved in this branch | 🟡 → 🟢 |
| Own security posture | Strong. The infostealer hit related to the previous site and is resolved. DMARC is at p=quarantine and CAA records are live (verified 6 Dec 2026). MTA-STS (testing mode) and TLS reporting are live (7 Dec 2026). HSTS is 12 months with subdomains and preload, and the domain was submitted to the browser preload list (pending, 7 Dec 2026). DNSSEC is signed at Cloudflare, but the DS record hasn't reached the .com registry yet. | 🟢 |
| Sales engine (CRM, outreach, automation) | Strong | 🟢 |
| Products (Threat Monitor, TEC EPR, Security Lab) | Strong differentiator | 🟢 |
| Public-sector bid readiness | Not yet (no frameworks, policies pack, or capability statement) | 🔴 |

---

## 1. Do this week (blockers)

1. **Keep Companies House filings current.** The confirmation statement was filed on 1 April 2026 and nothing is outstanding. The next accounts are due by 30 November 2027. Buyers' due-diligence checks (Dun & Bradstreet, Creditsafe, onboarding) look at this record, so keep a recent Companies House printout ready to attach to bids.
2. **Domain email and DNS security: fixed on 6 December 2026.** A security firm with spoofable email fails the buyer's first check, so these were applied in Cloudflare and checked on the live DNS:
   - **DMARC: done.** Moved from `p=none` to `p=quarantine`, keeping the Cloudflare DMARC reporting address. **Next step:** move to `p=reject` around 20 December 2026 if the reports show no genuine mail failing.
   - **CAA: done.** Only Let's Encrypt, Google Trust Services, Sectigo/Comodo, DigiCert and SSL.com may issue certificates, with incident reports going to `enquiries@thuemancokelimited.com`.
   - **DNSSEC: enabled, pending the registry.** Cloudflare is signing the zone, and the DS record has been added at the registrar (Launchpad.com / HostGator). It hadn't reached the .com registry after 6 hours, so it is on hold. To finish it, either ask HostGator support to submit the DS record to Verisign, or move the domain to Cloudflare Registrar, where DNSSEC is one click. In the meantime, MTA-STS, CAA and HSTS cover the main risks DNSSEC addresses.
   - **MTA-STS and TLS reporting: done on 7 December 2026, in testing mode.** The policy is served at `https://mta-sts.thuemancokelimited.com/.well-known/mta-sts.txt` from the [tlcoke2/thuemancoke-mta-sts](https://github.com/tlcoke2/thuemancoke-mta-sts) repository. Daily TLS reports go to `enquiries@thuemancokelimited.com`. **Next step:** around 14 December 2026, if the reports show no failures, change `mode: testing` to `mode: enforce` and update the `id` in the `_mta-sts` TXT record.
   - **HSTS: done on 7 December 2026.** The header is now `max-age=31536000; includeSubDomains; preload`, and hstspreload.org reports the domain as eligible with no errors or warnings. **Submitted to hstspreload.org on 7 December 2026; status: pending.** Inclusion in Chromium's preload list usually takes a few weeks, and it reaches the other browsers with their next releases. Keep the HSTS settings in Cloudflare unchanged while it's pending, because a changed header gets the submission dropped. From now on, every new subdomain must serve HTTPS before it goes live.
   - **Registrar account:** 2FA is on, and the old portal DNS records are gone.
3. **Infostealer finding: resolved.** The leaked credentials for `portal.thuemancokelimited.com` and the WordPress admin belonged to the previous site setup. All credentials and security settings have since been changed. Keep a short written record of this, because tenders ask, "Have you had a security incident in the last 3 years?"
4. **Use the company email publicly.** Done in this branch: the site now shows `enquiries@thuemancokelimited.com` instead of the Hotmail address. Also send all tender correspondence from `thueman.coke@thuemancokelimited.com`.

## 2. Do in the next 30 days (shortlisting essentials)

*Update 6 December 2026: the director confirms the concerns raised in this review have been addressed. Add the evidence (certificate numbers, insurance limits, case studies and referees) to the capability statement and the EOI so buyers can see it.*

| Item | Why buyers need it | Cost / effort |
| --- | --- | --- |
| **Cyber Essentials** (then **Cyber Essentials Plus**) | Mandatory for UK central government contracts that handle personal data, and expected for almost all UK public-sector cyber work. A cyber firm without it is usually screened out. | About £320 + VAT for CE; £1,500–£3,000 for CE+ |
| **Professional indemnity insurance**, £1m–£5m, plus **cyber liability** and **public liability** | Tenders ask for certificates. A World Bank-funded DBOT will expect PI of at least the contract value. | About £600–£2,500 a year |
| **Policy pack** (one PDF): information security, data protection, business continuity, modern slavery statement, anti-bribery, equality and diversity, environmental / carbon reduction plan (PPN 06/21), health and safety, whistleblowing | Every UK selection questionnaire (PSQ) and most international EOIs ask for these | 2–3 days of writing; a template can be drafted |
| **Capability statement** (2 pages) | Attach to every EOI and supplier registration | See `procurement/CAPABILITY-STATEMENT.md` |
| **Three case studies** with named clients (or anonymised with permission) and outcomes in numbers | Shortlisting criteria are "demonstrated experience". Without evidence the score is zero. | Draft from TEC EPR, legal portal, past infrastructure and healthcare work |
| **Two or three referees** who will take a call | Required by most PSQs and EOIs | Ask past clients now |
| **About / team page** with Thueman Coke's bio, qualifications and certifications (e.g. CISSP, CISM, ISO 27001 LI, ITIL) and named associates | Buyers buy people. "Key experts" are scored at the RFP stage. | Half a day |
| **DUNS number** (free) and supplier registrations | Required by the World Bank / UN (UNGM), US (SAM.gov) and many Caribbean portals | Free; 1–2 weeks |
| **VAT registration** check | Required above £90k turnover. Public buyers expect a VAT number on invoices. | Free |
| **Registered office service** (optional) | The registered office is currently a residential address that must legally appear on the website. A virtual office (about £100 a year) keeps the home address private. | About £100 a year |

## 3. Do in the next 90 days (to win, not just qualify)

- **ISO/IEC 27001 certification.** This is the enterprise and international equivalent of Cyber Essentials Plus. Plan for 4–6 months and about £6k–£12k for a micro firm. The policies above are the starting point.
- **Get on frameworks so buyers can contract without a full tender:**
  - **CCS Cyber Security Services 3 (DPS)**, open to new suppliers until February 2029
  - **G-Cloud** (list Threat Monitor as SaaS, plus cloud support)
  - **Digital Outcomes (DOS)**
  - In the Caribbean: register on **GOJEP** (Jamaica), the **OECS**, **CDB** and **CARICOM IMPACS** supplier lists, plus **UNGM** and **World Bank STEP** notifications
- **Delivery model.** TCL delivers with its own team of 6 employees and 5 attached consultants. Line up suppliers so bids can price technology quickly:
  - a tooling reseller (SIEM / case management / EDR) for hardware and licences
  - an in-region hosting provider for interim platforms
- **Price book.** Publish standard day rates (consultant, senior consultant, principal) and product tiers (Threat Monitor per domain per month) so bids are quick and consistent.
- **Bid library.** Reusable answers in `procurement/` covering methodology, quality, social value, data protection, security, mobilisation and exit.

## 4. Website and marketing (technical review)

**Already good:**
- prerendered SEO
- structured data
- CSP and security headers
- security.txt
- cookie consent
- a privacy notice
- sitemap
- fast static hosting behind Cloudflare
- a working enquiry form that forwards through Resend

**Fixed in this branch:**
- Company number 14690507, place of registration and registered office in the footer and in the JSON-LD. The Companies Act requires them on a company website.
- New `terms.html` (terms of business) and `accessibility.html` (WCAG 2.2 AA statement). Both are linked from the footer and listed in the sitemap.
- The public contact address changed from Hotmail to `enquiries@thuemancokelimited.com` on every public page, in security.txt and in CRM proposal footers.

**Still to do (content, which needs your input):**
- An about/team page with photo and credentials.
- Case studies and testimonials with logos.
- Certification and insurance badges once obtained.
- A "Public sector" page listing frameworks, DUNS, policies on request, and the downloadable capability statement.
- A booking link (Calendly or Microsoft Bookings) to replace "email us".
- An analytics tool that respects consent, so marketing results can be measured.

## 5. Commercial engine

**Strong:** daily automated prospecting, scanning, proposal emails, reply and opt-out handling, CRM stages, and a daily digest. Keep it in `draft` mode until the domain email fixes above are live, so outreach doesn't land in spam.

**Gaps:**
- **Pricing:** no published monitoring price yet. Set it (for example £49, £149 and £399 a month per domain tier).
- **Contracts:** no MSA/SOW template. The terms of business are the base. Create a one-page SOW and a DPA template.
- **Payments:** no card or direct debit for monthly monitoring. Add Stripe or GoCardless when ready.
- **Pipeline reporting:** add monthly bid/win metrics to the digest.

## 6. Procurement pipeline

| Opportunity | Buyer | Fit | Deadline | Action |
| --- | --- | --- | --- | --- |
| **Government CIRT DBOT + National CIRT framework (EOI)** | Government of Saint Lucia (World Bank-funded, CARDTP) | Strong: TCL bids as a sole firm with its own 11-person team | **8 Jan 2027, 11:59 pm ECT** | **Bid pack drafted:** `procurement/saint-lucia-cirt/`. Map TCL-contracted assignments to the 9 criteria and collect reference letters. |
| Cyber Security Services 3 DPS | Crown Commercial Service (UK) | Very good: the route to UK public-sector cyber work | Open until 11 Feb 2029 | Apply after Cyber Essentials and the insurance are in place |
| Automated pen-testing / vulnerability platform | Social Care Wales | Excellent fit for Threat Monitor | Conflicting dates (9 Jan 2027 vs 5 Oct 2026): **check on Sell2Wales** | Check now; if open, bid Threat Monitor plus a partner pen-test |
| Penetration testing service | The Senedd (Welsh Parliament) | Good if partnered with a CREST pen-test firm | About 15 Jan 2027 (aggregator): **check** | Check eligibility (CREST / CHECK usually required) |
| Managed SOC services | UKRI / STFC | Needs SOC partner | About 9 Jan 2027 | Subcontract role only |
| CIRT and SOC (RFI, 2025) | Jamaica ICT Authority (eGov) | Strategic: home market | Watch for the tender after the RFI | Register on GOJEP and set alerts |

Tenders found earlier that had already closed (for example the GOJEP data protection consultancy awarded in March 2026, and the Bermuda MDR RFP) are left out.
