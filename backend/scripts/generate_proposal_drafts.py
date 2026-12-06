"""Write marketing/proposal-emails.md from marketing/prospects.csv using the CRM proposal builder.

Run from backend/:  python scripts/generate_proposal_drafts.py
"""
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("DATABASE_URL", "sqlite://")

from app.models import SalesLead  # noqa: E402
from app.outreach import build_proposal  # noqa: E402

rows = list(csv.DictReader((ROOT / "marketing" / "prospects.csv").open(encoding="utf-8")))
out = ["# Proposal email drafts", "",
       "Generated from `marketing/prospects.csv` by the CRM proposal builder (`backend/app/outreach.py`). "
       "In the CRM, **Email proposal** builds the same draft and adds the prospect's Threat Monitor findings once "
       "they have been scanned, so scan first for the strongest email. Review, edit and send each one yourself.", ""]
ready = 0
for r in rows:
    lead = SalesLead(**{k: (v or None) for k, v in r.items() if k not in ("estimated_value", "probability")})
    d = build_proposal(lead)
    notes = (r["notes"] or "").lower()
    status = ("Ready to send" if r["contact_email"] and "verify" not in notes
              else "Verify email first" if r["contact_email"] else "No email yet: find the published address")
    ready += status == "Ready to send"
    out += [f"## {r['organisation']} ({r['country']})", "", f"- **To:** {r['contact_email'] or '—'}",
            f"- **Status:** {status}", f"- **Subject:** {d['subject']}", "", "```text", d["body"], "```", ""]
(ROOT / "marketing" / "proposal-emails.md").write_text("\n".join(out), encoding="utf-8")
print(f"{len(rows)} drafts; {ready} ready to send")
