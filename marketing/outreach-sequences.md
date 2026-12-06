# Outreach sequences

Placeholders are in `{braces}`. Fill them from the CRM lead and the Threat Monitor report. Personalise the first line every time: one genuine sentence about them (recent news, a service they offer, a post by the MD).

**Before you send:**

1. Run the scan from the CRM ("Security scan").
2. Download the **Client report (PDF)**.
3. Pick the **top 2 findings** in plain English (see "Finding translations" below).
4. Set the CRM stage to *Contacted* and the next action date to +3 days.

---

## Sequence A: snapshot-led (all markets)

### Email 1: day 0

**Subject options** (A/B test them):

- `{Organisation}: 2 things attackers can see today`
- `Quick security snapshot of {domain}`
- `{FirstName}, your email domain can be spoofed`  *(only if DMARC is missing or p=none)*

**Body:**

> Hi {FirstName},
>
> {Personal line, e.g. "Congratulations on the new Montego Bay branch."}
>
> We run passive external checks (only what anyone on the internet can see) for organisations in {sector}. I ran one on {domain} and it graded **{grade}**, with {high_count} high-risk issues. The two I'd fix first:
>
> 1. **{Finding 1 in plain English}**: {one-line consequence}.
> 2. **{Finding 2 in plain English}**: {one-line consequence}.
>
> The one-page report is attached. It's free and there's no obligation. Most of these are quick fixes.
>
> Would a 20-minute call next week be useful to walk through it with you or your IT provider?
>
> {Your name}
> Thueman Coke Limited · thuemancokelimited.com
> *Reply "no thanks" and I won't contact you again.*

### Email 2: day 3 (reply in the same thread)

> Hi {FirstName}, just checking the report reached you. The {Finding 1 short name} issue is the one we see used most often in {invoice fraud / phishing / ransomware} against {sector} firms. Happy to send step-by-step fixes your IT team can apply themselves, if that's easier.

### Email 3: day 7 (new value)

**Subject:** `How {sector} firms are being targeted in {country}`

> Hi {FirstName}, one more useful note rather than a sales pitch. {One sentence on a relevant recent incident or regulation, e.g. "The Office of the Information Commissioner has begun enforcing the Data Protection Act 2020, and organisations must report breaches within 72 hours."}
>
> We also found {lookalike_count} domains registered that imitate {domain}. Lookalikes like these are often used for fake invoices. We can watch them for you continuously and warn you the day one goes live.
>
> Worth 20 minutes? {booking link}

### Email 4: day 14 (breakup)

> Hi {FirstName}, I'll close the file on this for now. If it's helpful later, we re-check {domain} for free any time. Just reply "rescan". Wishing you and the {Organisation} team a good {quarter / season}.

*CRM:* if there's no reply after Email 4, set the stage to Lost with the reason "No response", and set next_action_at to +90 days for a fresh snapshot (new findings are a fresh reason to write).

---

## Market variants for the personal line and close

| Market | Personal or credibility line | Close |
| --- | --- | --- |
| **UK** | "Many of the {sector} firms we speak to are working towards Cyber Essentials, and these items come up in the assessment." | "20 minutes on Teams next week?" |
| **Jamaica / Caribbean** | "As a Jamaican-founded firm working across the UK and the Caribbean, we've seen a sharp rise in spoofed invoices targeting local businesses since {recent incident}." | "Happy to meet in Kingston or over Zoom, whichever suits." Follow up on WhatsApp only if they reply or list a business WhatsApp. |
| **Middle East & Africa** | "With {NDPA 2023 / Kenya DPA / POPIA / UAE PDPL} obligations now enforced, boards are asking for evidence of controls. This report is a quick starting point." | "Shall I set up a short call at a time that works in {Lagos / Nairobi / Dubai}?" |
| **USA / Europe** | "{NIS2 / FTC Safeguards Rule / HIPAA / your cyber-insurance renewal} increasingly asks for exactly these controls (DMARC, MFA, patched public systems)." | "Open to a 20-minute call this week?" |

---

## Sequence B: warm or inbound (website enquiry, Security Lab user, referral)

> Hi {FirstName}, thanks for {running the Security Lab check on {domain} / getting in touch / {Referrer}'s introduction}. I've gone a step further and run our full external assessment. The report is attached ({grade}, {total} findings, {high_count} high).
>
> Here's how we'd fix it:
>
> - **This week:** {quick wins}
> - **This month:** {medium items}
> - **Ongoing:** continuous monitoring, so you hear about new breaches, lookalike domains and exploited vulnerabilities before attackers use them.
>
> I can take you through it on {two time options}. {booking link}

---

## Sequence C: existing clients (cross-sell monitoring)

> Hi {FirstName}, as part of looking after {Organisation}'s {website / systems}, we've run our new Threat Monitor on {domain}. It graded {grade}, and the full report is attached. With monitoring switched on we would re-check weekly, watch for staff accounts appearing in breaches, and alert you the day a lookalike domain goes live. It's {price}/month. Want me to switch it on?

---

## LinkedIn

- **Connection note** (under 300 characters):
  > Hi {FirstName}, I help {sector} firms in {country} see what attackers can see about them (email spoofing, exposed systems, leaked credentials). I'd value connecting.
- **After they accept** (send nothing for 2 days, then):
  > Thanks for connecting, {FirstName}. I ran our free external check on {domain} and found a couple of items worth knowing about, nothing alarming. Happy to send the one-page report over if useful?
- **Comment strategy:** before connecting, leave 2–3 genuine comments on their posts over a week.

---

## Cold call or WhatsApp voice script (90 seconds)

> "Hi {FirstName}, it's {Name} from Thueman Coke. I'll be quick. We do free external security checks for {sector} companies. I ran one on {domain} and found that {Finding 1 in plain English}. That's commonly used for {invoice fraud}. I can email you the one-page report: is {email} the best address? … Great. Would a 20-minute walkthrough next {day} work?"

**Objections:**

| They say | You say |
| --- | --- |
| "We have an IT company." | "Great. This is designed to hand straight to them. Most IT providers focus on keeping things running, not on watching the dark web or lookalike domains. We work alongside them." |
| "We're too small to be targeted." | "Most attacks are automated: they scan for weaknesses, not company size. Small firms are usually hit through email fraud, which is exactly what the report shows." |
| "No budget." | "The fixes in the report are mostly free settings. If you want ongoing monitoring later, it starts at {price} a month, less than one fraudulent invoice." |
| "Send me information." | "I'll send the report now, and I'll call {day} to answer questions. Does morning or afternoon suit?" |

---

## Finding translations (technical to plain English)

| Finding key starts with | Plain English | Consequence line |
| --- | --- | --- |
| `email:dmarc-missing` / `dmarc-monitor` | Anyone can send emails that look like they come from your domain | Criminals use this to send fake invoices to your clients and suppliers |
| `email:spf-missing` / `spf-permissive` | Your domain doesn't tell mail servers who is allowed to send for you | Spoofed and phishing emails are more likely to reach inboxes |
| `surface:takeover` | A forgotten subdomain points to a service anyone could claim | An attacker could host a phishing page on your own web address |
| `surface:nonprod` | Test or admin systems are visible on the internet | These are often less protected and are a common way in |
| `tls:expired` / `tls:expiring` | A security certificate has expired or is about to | Visitors see security warnings, and some services stop working |
| `vuln:kev` | Your website runs software with weaknesses that criminals are actively exploiting (CISA list) | This is how many ransomware attacks begin |
| `vuln:eol` | Software on your site is no longer supported with security fixes | New weaknesses will never be patched |
| `lookalike:` (high) | Someone has registered a domain that imitates yours and can receive email | It's a ready-made tool for impersonating you |
| `web:` headers | Your website is missing standard browser protections | Raises the risk of click-jacking and content injection |
| `breach:` (clients only) | Staff email addresses appear in known data breaches | Reused passwords let attackers into email and cloud systems |
