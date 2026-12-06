# Daily sales automation

Every weekday the API runs the sales routine on its own and records everything in the Sales CRM.

## What happens each day

At `OUTREACH_RUN_HOUR_UTC` (default 13:00 UTC: 1 pm UK, 8 am Jamaica, 4 pm Nairobi), on weekdays:

1. **Follow-ups.** Prospects who haven't replied get the next email in the sequence:
   - step 2 after 3 days, a short check-in that mentions their top finding
   - step 3 after 7 days, a useful note on their market's regulation and any lookalike domains
   - step 4 after 14 days, a polite close

   Seven days after step 4, a lead with no reply is closed as *Lost: no response*, with a reminder to re-approach in 90 days.
2. **New prospects.** Up to `OUTREACH_DAILY_NEW` leads at stage *New* are picked, highest estimated value first. A lead qualifies only if it has a contact email, isn't marked "verify" and hasn't opted out.
   - Each website is scanned by the Threat Monitor. A scan under 30 days old is reused.
   - The personalised proposal is built from the scan findings.
3. **Delivery** depends on `OUTREACH_AUTOMATION`:
   - `send`: emails go from `OUTREACH_FROM` (Thueman.coke@thuemancokelimited.com), with a copy to `OUTREACH_BCC`. The lead moves to *Contacted*, the email is logged, and the next follow-up date is set.
   - `draft`: the email is saved as a draft on the lead, and the lead's next action becomes "Review and send". In the CRM, **Email proposal** opens the draft so you can send it in one click.
   - `off` (default): nothing runs.
4. **Digest.** You get one email at `OUTREACH_DIGEST_TO` (default `CONTACT_TO_EMAIL`). It lists:
   - every proposal and follow-up, with each prospect's security grade
   - leads closed for no response
   - problems, such as a failed scan or a bounce
   - how many prospects are left. It warns when fewer than 3 days' worth remain.

The CRM's **Daily outreach automation** panel shows the mode, the next run, emails sent in the last 24 hours and recent runs. It also has **Run now** buttons: *drafts* is always allowed; *send* only when automatic sending is on.

## Replies, opt-outs and bounces

All mail to `@thuemancokelimited.com` arrives through Resend Inbound, at the webhook `/api/webhooks/resend/inbound`.

- **A reply to the outreach address** is matched to the CRM lead, by sender email or company domain, and forwarded to you, labelled *Prospect reply* or *Prospect opted out*.
  - **A normal reply** moves the lead to *Follow-up* with the next action "respond personally", which stops automatic follow-ups.
  - **"No thanks", "unsubscribe", "remove me" and similar** in the sender's own text (quoted text is ignored) mark the lead *Opted out / Lost*. Nothing more is sent.
  - **Out-of-office replies** are noted, and the sequence continues.
  - **"rescan"** creates a task to send a fresh report.
- **Bounces:** subscribe the same Resend webhook to `email.bounced`. The lead is flagged for review and skipped until the address is fixed.
- `enquiries@thuemancokelimited.com` is forwarded exactly as before.

## Switching it on (Railway → API service → Variables)

1. Make sure sending works: `RESEND_API_KEY` is set, thuemancokelimited.com is verified in Resend, and one manual **Email proposal** send has succeeded.
2. Check the inbound webhook is set (`RESEND_INBOUND_WEBHOOK_SECRET`, `RESEND_INBOUND_API_KEY`), so replies reach you and update the CRM.
3. Start with `OUTREACH_AUTOMATION=draft` for a few days and review the drafts and the digest.
4. Switch to `OUTREACH_AUTOMATION=send` when you're happy with them. Keep `OUTREACH_DAILY_NEW` at about 10 for the first two weeks to warm up the sending domain, then raise it gradually. `OUTREACH_DAILY_CAP` (default 40) is a hard ceiling across manual and automatic sends.
5. Keep the pipeline topped up: import prospects (CRM → **Import CSV**). Only use published business addresses.

| Variable | Default | Purpose |
| --- | --- | --- |
| `OUTREACH_AUTOMATION` | `off` | `off`, `draft` or `send` |
| `OUTREACH_DAILY_NEW` | `10` | New prospects per day (maximum 40) |
| `OUTREACH_RUN_HOUR_UTC` | `13` | Hour (UTC) after which the daily run starts |
| `OUTREACH_WEEKDAYS_ONLY` | `true` | Skip Saturdays and Sundays |
| `OUTREACH_FOLLOW_UPS` | `true` | Send sequence steps 2–4 |
| `OUTREACH_DIGEST_TO` | `CONTACT_TO_EMAIL` | Where the daily digest goes |
| `OUTREACH_DAILY_CAP` | `40` | Maximum emails in any 24 hours |

## Safeguards

- Each day runs at most once: it is claimed with a unique `automation_runs` row, so restarts and extra replicas can't double-send.
- Opted-out, bounced, unverified and already-contacted leads are never emailed automatically.
- Every email carries an opt-out line. Every send is logged in `outreach_emails` and noted on the lead.
- Scans are passive. Prospects never receive breach details about named staff.
