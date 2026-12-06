import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TMP = Path(tempfile.mkdtemp())
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TMP / "outreach.sqlite"))
os.environ["CRM_ADMIN_KEY"] = os.environ.get("CRM_ADMIN_KEY") or "t" * 32
os.environ["THREAT_MONITOR_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app import outreach  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.main import app, settings  # noqa: E402
from app.models import SalesLead  # noqa: E402
from app.threat.models import MonitoredDomain, ThreatScan  # noqa: E402

settings.crm_admin_key = settings.crm_admin_key or "t" * 32
KEY = {"X-Admin-Key": settings.crm_admin_key}


def make_lead(**kw):
    db = SessionLocal()
    data = dict(organisation="Acme Freight Ltd", contact_name="Jane Doe", contact_email="ops@acme-freight.example",
                website="https://www.acme-freight.example", sector="Logistics & Supply Chain", country="Jamaica")
    data.update(kw)
    lead = SalesLead(**data)
    db.add(lead)
    db.commit()
    lead_id = lead.id
    db.close()
    return lead_id


class BuilderTests(unittest.TestCase):
    def test_sector_market_and_pricing(self):
        lead = SalesLead(organisation="Acme Freight Ltd", contact_name="Jane Doe", sector="Logistics", country="Jamaica")
        d = outreach.build_proposal(lead)
        self.assertTrue(d["body"].startswith("Dear Jane,"))
        self.assertIn("invoice", d["body"])
        self.assertIn("Data Protection Act 2020", d["body"])
        self.assertIn("US$2,450", d["body"])
        self.assertIn("no thanks", d["body"])
        uk = outreach.build_proposal(SalesLead(organisation="Smith Solicitors", sector="Legal", country="United Kingdom"))
        self.assertIn("£1,950", uk["body"])
        self.assertIn("Cyber Essentials", uk["body"])
        self.assertTrue(uk["body"].startswith("Dear Smith Solicitors team,"))

    def test_scan_findings_included(self):
        scan = ThreatScan(id=1, grade="C", score=62, status="done", findings=[
            {"key": "email:dmarc-missing", "category": "email", "severity": "high", "title": "No DMARC"},
            {"key": "lookalike:acme.co", "category": "lookalike", "severity": "high", "title": "Lookalike"}])
        d = outreach.build_proposal(SalesLead(organisation="Acme", website="acme.example", country="Kenya"), scan)
        self.assertIn("graded C (62/100)", d["body"])
        self.assertIn("Anyone can send email", d["body"])
        self.assertNotIn("Lookalike", d["body"])
        self.assertIn("1 security items", d["subject"])
        self.assertIn("Kenya Data Protection Act", d["body"])

    def test_vulnerability_bullets_name_product_and_dedupe(self):
        f = lambda k: {"key": k, "category": "vulnerability", "severity": "high", "title": k}
        scan = ThreatScan(id=2, grade="D", score=43, status="done",
                          findings=[f("vuln:kev:WordPress"), f("vuln:kev:PHP"), f("vuln:kev:WordPress")])
        body = outreach.build_proposal(SalesLead(organisation="Acme", website="acme.example"), scan)["body"]
        self.assertIn("runs WordPress", body)
        self.assertIn("runs PHP", body)
        self.assertEqual(body.count("runs WordPress"), 1)


class SendTests(unittest.TestCase):
    def test_preview_send_and_lead_update(self):
        lead_id = make_lead()
        db = SessionLocal()
        target = MonitoredDomain(domain="acme-freight.example", lead_id=lead_id)
        db.add(target)
        db.flush()
        scan = ThreatScan(domain_id=target.id, status="done", grade="B", score=80, findings=[], summary={}, counts={})
        db.add(scan)
        db.flush()
        target.last_scan_id = scan.id
        db.commit()
        db.close()
        with TestClient(app) as client:
            self.assertEqual(client.get(f"/api/crm/leads/{lead_id}/outreach").status_code, 401)
            p = client.get(f"/api/crm/leads/{lead_id}/outreach", headers=KEY).json()
            self.assertEqual(p["to"], "ops@acme-freight.example")
            self.assertEqual(p["scan"]["grade"], "B")
            self.assertIn("Thueman.coke@thuemancokelimited.com", p["from"])
            body = {"subject": p["subject"], "body": p["body"], "confirm": False}
            self.assertEqual(client.post(f"/api/crm/leads/{lead_id}/outreach/send", json=body, headers=KEY).status_code, 400)
            body["confirm"] = True
            with patch.object(outreach, "deliver", return_value="msg-1") as deliver:
                r = client.post(f"/api/crm/leads/{lead_id}/outreach/send", json=body, headers=KEY)
            self.assertEqual(r.status_code, 200, r.text)
            deliver.assert_called_once()
            self.assertEqual(deliver.call_args.args[0], "ops@acme-freight.example")
            again = client.get(f"/api/crm/leads/{lead_id}/outreach", headers=KEY).json()
            self.assertTrue(any("already been sent" in w for w in again["warnings"]))
        db = SessionLocal()
        lead = db.get(SalesLead, lead_id)
        self.assertEqual(lead.stage, "contacted")
        self.assertIsNotNone(lead.next_action_at)
        self.assertIn("Proposal email sent", lead.notes)
        db.close()

    def test_opted_out_failure_and_cap(self):
        opted = make_lead(organisation="Opted Ltd", contact_email="a@opted.example", notes="Opted out 2026-12-01")
        failing = make_lead(organisation="Fail Ltd", contact_email="a@fail.example")
        body = {"subject": "Hello there", "body": "x" * 60, "confirm": True}
        with TestClient(app) as client:
            self.assertEqual(client.post(f"/api/crm/leads/{opted}/outreach/send", json=body, headers=KEY).status_code, 409)
            with patch.object(outreach, "deliver", side_effect=outreach.SendingNotConfigured(outreach.NOT_CONFIGURED)):
                r = client.post(f"/api/crm/leads/{failing}/outreach/send", json=body, headers=KEY)
            self.assertEqual(r.status_code, 502)
            self.assertIn("not configured", r.json()["detail"])
            with patch.object(outreach, "DAILY_CAP", 0):
                self.assertEqual(client.post(f"/api/crm/leads/{failing}/outreach/send", json=body, headers=KEY).status_code, 429)


if __name__ == "__main__":
    unittest.main()
