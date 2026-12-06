import json
import os
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

TMP = Path(tempfile.mkdtemp())
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TMP / "auto.sqlite"))
os.environ["CRM_ADMIN_KEY"] = os.environ.get("CRM_ADMIN_KEY") or "t" * 32
os.environ["THREAT_MONITOR_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app import automation, outreach, resend_inbound  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app, settings  # noqa: E402
from app.models import SalesLead  # noqa: E402
from app.threat.models import ThreatScan  # noqa: E402

settings.crm_admin_key = settings.crm_admin_key or "t" * 32
KEY = {"X-Admin-Key": settings.crm_admin_key}
_n = [0]


def lead(db, **kw):
    _n[0] += 1
    n = _n[0]
    data = dict(organisation=f"Prospect {n} Ltd", contact_name="Sam Lee", contact_email=f"sam@p{n}.example",
                website=f"https://p{n}.example", sector="Logistics", country="Jamaica", stage="new", classification="genuine",
                estimated_value=1000 + n)
    data.update(kw)
    obj = SalesLead(**data)
    db.add(obj)
    db.commit()
    return obj


def clear(db):
    db.query(outreach.OutreachEmail).delete()
    db.query(SalesLead).delete()
    db.query(automation.AutomationRun).delete()
    db.commit()


def fake_scans(db, leads, timeout=900):
    return {l.id: ThreatScan(id=900 + l.id, grade="C", score=64, status="done", findings=[
        {"key": "email:dmarc-missing", "category": "email", "severity": "high", "title": "No DMARC"}]) for l in leads}


class ReplyTests(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        clear(self.db)
        self.lead = lead(self.db, contact_email="Jane@Acme.example", website="https://www.acme.example", stage="contacted")

    def tearDown(self):
        self.db.close()

    def test_quoted_footer_is_not_an_opt_out(self):
        body = "Yes please, send the report and let's talk Tuesday.\n\nOn Mon, Thueman Coke wrote:\n> reply \"no thanks\" and we won't contact you again."
        kind, found = outreach.record_reply(self.db, "jane@acme.example", "Re: Proposal", body)
        self.assertEqual((kind, found.id), ("reply", self.lead.id))
        self.assertEqual(found.stage, "follow_up")
        self.assertIn("respond personally", found.next_action)

    def test_opt_out_auto_reply_rescan_and_unknown(self):
        self.assertEqual(outreach.record_reply(self.db, "jane@acme.example", "Re: x", "No thanks.\n> quoted")[0], "opt_out")
        self.db.refresh(self.lead)
        self.assertEqual(self.lead.stage, "lost")
        self.assertTrue(outreach.is_opted_out(self.lead))
        other = lead(self.db, contact_email="ops@beta.example", website="https://beta.example", stage="contacted")
        self.assertEqual(outreach.record_reply(self.db, "ops@beta.example", "Automatic reply: Out of office", "Back Monday")[0], "auto_reply")
        self.db.refresh(other)
        self.assertEqual(other.stage, "contacted")
        # Different person at the same domain still matches the lead.
        self.assertEqual(outreach.record_reply(self.db, "md@beta.example", "Re: x", "Please rescan us next month")[0], "rescan")
        self.assertEqual(outreach.record_reply(self.db, "who@nowhere.example", "Hi", "Hello")[0], "unknown")

    def test_bounce(self):
        bounced = outreach.record_bounce(self.db, "jane@acme.example", "Mailbox does not exist")
        self.assertEqual(bounced.classification, "review")
        self.assertIn("bounced", bounced.notes)
        self.assertFalse(automation._usable(bounced))


class DailyRunTests(unittest.TestCase):
    def setUp(self):
        self.db = SessionLocal()
        clear(self.db)

    def tearDown(self):
        self.db.close()

    def test_candidates_skip_unverified_opted_out_and_no_email(self):
        good = lead(self.db)
        lead(self.db, notes="verify on site")
        lead(self.db, notes="Opted out")
        lead(self.db, contact_email=None)
        lead(self.db, stage="contacted")
        self.assertEqual([l.id for l in automation.new_candidates(self.db, 10)], [good.id])

    def test_draft_mode_drafts_and_digest(self):
        a, b = lead(self.db), lead(self.db)
        digests = []
        with patch.object(automation, "ensure_scans", side_effect=fake_scans), patch.object(outreach, "deliver") as deliver:
            report = automation.run_daily(self.db, "draft", 5, notify=lambda s, body: digests.append((s, body)))
        deliver.assert_not_called()
        self.assertEqual({r["status"] for r in report["new"]}, {"drafted"})
        self.assertEqual(self.db.query(outreach.OutreachEmail).filter_by(status="draft").count(), 2)
        self.db.refresh(a)
        self.assertEqual(a.stage, "new")
        self.assertIn("Review and send", a.next_action)
        self.assertIn("drafts awaiting approval", digests[0][0])
        self.assertIn("grade C (64/100)", digests[0][1])
        # Drafted leads are not re-drafted the next day.
        self.assertEqual(automation.new_candidates(self.db, 10), [])
        with TestClient(app) as client:
            p = client.get(f"/api/crm/leads/{b.id}/outreach", headers=KEY).json()
        self.assertTrue(p["auto_draft"])

    def test_send_mode_respects_cap_and_records(self):
        leads = [lead(self.db) for _ in range(3)]
        with patch.object(automation, "ensure_scans", side_effect=fake_scans), \
                patch.object(outreach, "deliver", return_value="id") as deliver, patch.object(outreach, "DAILY_CAP", 2):
            report = automation.run_daily(self.db, "send", 10)
        self.assertEqual(deliver.call_count, 2)
        self.assertEqual([r["status"] for r in report["new"]], ["sent", "sent"])
        self.db.refresh(leads[2])
        sent_ids = {r["lead_id"] for r in report["new"]}
        for l in leads:
            self.db.refresh(l)
            self.assertEqual(l.stage, "contacted" if l.id in sent_ids else "new")
        self.assertIn("automatic", self.db.get(SalesLead, next(iter(sent_ids))).notes)

    def test_follow_up_sequence_and_close(self):
        now = datetime.now(timezone.utc)
        a = lead(self.db, stage="contacted")
        self.db.add(outreach.OutreachEmail(lead_id=a.id, to_email=a.contact_email, subject="Proposal for A", body="x",
                                           status="sent", sent_at=now - timedelta(days=3, hours=1)))
        b = lead(self.db, stage="contacted")
        for i in range(4):
            self.db.add(outreach.OutreachEmail(lead_id=b.id, to_email=b.contact_email, subject=f"s{i}", body="x",
                                               status="sent", sent_at=now - timedelta(days=30 - i)))
        c = lead(self.db, stage="contacted")
        self.db.add(outreach.OutreachEmail(lead_id=c.id, to_email=c.contact_email, subject="Proposal C", body="x",
                                           status="sent", sent_at=now - timedelta(days=1)))
        self.db.commit()
        with patch.object(outreach, "deliver", return_value="id") as deliver, patch.object(automation, "ensure_scans", side_effect=fake_scans):
            report = automation.run_daily(self.db, "send", 0)
        self.assertEqual([(r["lead_id"], r["step"], r["status"]) for r in report["follow_ups"]], [(a.id, 2, "sent")])
        self.assertEqual(deliver.call_args.args[1], "Re: Proposal for A")
        self.assertEqual(report["closed"], [b.organisation])
        self.db.refresh(b)
        self.assertEqual(b.stage, "lost")

    def test_ensure_scans_runs_and_reuses(self):
        from app.threat import engine as threat_engine
        from app.threat.models import MonitoredDomain

        def fake_execute(scan_id, runner=None, notify=None):
            db = SessionLocal()
            scan = db.get(ThreatScan, scan_id)
            scan.status, scan.grade, scan.score, scan.findings = "done", "B", 80, []
            scan.finished_at = datetime.now(timezone.utc)
            target = db.get(MonitoredDomain, scan.domain_id)
            target.last_scan_id = scan.id
            db.commit()
            db.close()

        a = lead(self.db, website="https://scan-a.example")
        nosite = lead(self.db, website=None)
        with patch.object(threat_engine, "execute_scan", side_effect=fake_execute) as ex:
            first = automation.ensure_scans(self.db, [a, nosite])
            second = automation.ensure_scans(self.db, [a])
        self.assertEqual(first[a.id].grade, "B")
        self.assertIsNone(first[nosite.id])
        self.assertEqual(second[a.id].id, first[a.id].id)
        self.assertEqual(ex.call_count, 1)
        target = self.db.query(MonitoredDomain).filter_by(domain="scan-a.example").one()
        self.assertEqual((target.lead_id, target.relationship), (a.id, "prospect"))

    def test_followup_copy(self):
        l = SalesLead(organisation="Acme", contact_name="Jo Bloggs", country="Kenya", sector="Logistics")
        self.assertIn("Kenya Data Protection Act", automation.build_followup(l, 3, "S", None)["body"])
        self.assertEqual(automation.build_followup(l, 4, "S", None)["subject"], "Re: S")
        self.assertTrue(automation.build_followup(l, 2, "S", None)["body"].startswith("Hi Jo,"))

    def test_claim_once_per_day_and_due(self):
        now = datetime(2026, 12, 7, 14, tzinfo=timezone.utc)  # Monday
        self.assertIsNotNone(automation.claim_today(self.db, now, "draft"))
        self.assertIsNone(automation.claim_today(self.db, now, "draft"))
        cfg = {"mode": "send", "run_hour_utc": 13, "weekdays_only": True}
        self.assertTrue(automation.is_due(now, cfg))
        self.assertFalse(automation.is_due(now.replace(hour=12), cfg))
        self.assertFalse(automation.is_due(datetime(2026, 12, 6, 14, tzinfo=timezone.utc), cfg))  # Sunday
        self.assertFalse(automation.is_due(now, {**cfg, "mode": "off"}))

    def test_api_status_and_send_guard(self):
        with TestClient(app) as client:
            self.assertEqual(client.get("/api/crm/automation").status_code, 401)
            s = client.get("/api/crm/automation", headers=KEY).json()
            self.assertEqual(s["mode"], "off")
            self.assertIsNone(s["next_run"])
            self.assertEqual(client.post("/api/crm/automation/run?mode=send", headers=KEY).status_code, 403)
            with patch.object(automation, "_execute") as ex:
                r = client.post("/api/crm/automation/run?mode=draft", headers=KEY)
                self.assertEqual(r.status_code, 202)
                for _ in range(50):
                    if ex.called:
                        break
                    import time
                    time.sleep(0.02)
                self.assertTrue(ex.called)


class InboundRoutingTests(unittest.TestCase):
    def setUp(self):
        db = SessionLocal()
        clear(db)
        self.lead_id = lead(db, contact_email="cfo@client.example", stage="contacted").id
        db.close()

    def test_reply_to_outreach_address_updates_crm_and_forwards(self):
        raw = (b"From: cfo@client.example\r\nTo: Thueman.coke@thuemancokelimited.com\r\nSubject: Re: Proposal\r\n"
               b"Content-Type: text/plain\r\n\r\nInterested, call me Thursday.\r\n")
        sent = []

        def fake_fetch(request, limit, *, stage):
            if stage == "receive_metadata":
                return json.dumps({"to": ["Thueman Coke <thueman.coke@thuemancokelimited.com>"], "from": "cfo@client.example",
                                   "subject": "Re: Proposal", "raw": {"download_url": "https://files.example/raw"}}).encode()
            if stage == "download_original":
                return raw
            sent.append(json.loads(request.data))
            return b"{}"

        with patch.object(resend_inbound, "fetch", side_effect=fake_fetch):
            resend_inbound.forward_message("id-1", "key", "TCL <noreply@thuemancokelimited.com>", "owner@example.com")
        self.assertEqual(sent[0]["subject"], "Prospect reply: Re: Proposal")
        self.assertIn(f"CRM lead #{self.lead_id}", sent[0]["text"])
        db = SessionLocal()
        self.assertEqual(db.get(SalesLead, self.lead_id).stage, "follow_up")
        db.close()

    def test_enquiries_unchanged_and_other_aliases_ignored(self):
        sent = []

        def fake_fetch(request, limit, *, stage, to=("enquiries@thuemancokelimited.com",)):
            if stage == "receive_metadata":
                return json.dumps({"to": list(to), "from": "a@b.example", "subject": "Hello",
                                   "raw": {"download_url": "https://files.example/raw"}}).encode()
            if stage == "download_original":
                return b"From: a@b.example\r\nSubject: Hello\r\nContent-Type: text/plain\r\n\r\nHi\r\n"
            sent.append(json.loads(request.data))
            return b"{}"

        with patch.object(resend_inbound, "fetch", side_effect=fake_fetch):
            resend_inbound.forward_message("id-2", "key", "TCL <noreply@thuemancokelimited.com>", "owner@example.com")
        self.assertEqual(sent[0]["subject"], "Enterprise enquiry: Hello")
        sent.clear()
        with patch.object(resend_inbound, "fetch", side_effect=lambda r, l, *, stage: fake_fetch(r, l, stage=stage, to=("sales@x.example",))):
            resend_inbound.forward_message("id-3", "key", "TCL <noreply@thuemancokelimited.com>", "owner@example.com")
        self.assertEqual(sent, [])


if __name__ == "__main__":
    unittest.main()
