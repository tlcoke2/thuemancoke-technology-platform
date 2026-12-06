import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

TMP = Path(tempfile.mkdtemp())
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TMP / "fix.sqlite"))
os.environ["CRM_ADMIN_KEY"] = os.environ.get("CRM_ADMIN_KEY") or "t" * 32
os.environ["THREAT_MONITOR_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app, settings  # noqa: E402
from app.threat import remediate, router as threat_router  # noqa: E402
from app.threat.models import MonitoredDomain, ThreatFix, ThreatScan  # noqa: E402

settings.crm_admin_key = settings.crm_admin_key or "t" * 32
KEY = {"X-Admin-Key": settings.crm_admin_key}


class FakeDNS:
    def __init__(self, records):
        self.r = records

    def records(self, name, rtype):
        return self.r.get((name, rtype), [])

    def txt(self, name):
        return self.records(name, "TXT")


def F(key, category="email", severity="high", title="t", rec="r", evidence=None):
    return {"key": key, "category": category, "severity": severity, "title": title, "recommendation": rec, "evidence": evidence or {}}


CF_NS = {("x.com", "NS"): ["ada.ns.cloudflare.com."]}


class PlanTests(unittest.TestCase):
    def test_email_dns_and_headers_on_cloudflare(self):
        dns = FakeDNS({**CF_NS, ("x.com", "MX"): ["0 x-com.mail.protection.outlook.com."]})
        plan = remediate.build_plan("x.com", [F("email:spf-missing"), F("email:dmarc-missing"), F("dns:caa-missing", "dns", "low"),
                                              F("web:x-frame-options", "web", "medium"),
                                              F("surface:takeover:old.x.com", "surface", "critical", evidence={"cname": "gone.azurewebsites.net"}),
                                              F("lookalike:x-login.com", "lookalike")], dns)
        acts = {a["id"]: a for a in plan["actions"]}
        self.assertTrue(plan["auto_available"])
        self.assertEqual(acts["spf-create"]["change"]["content"], "v=spf1 mx include:spf.protection.outlook.com ~all")
        self.assertIn("p=none", acts["dmarc-create"]["change"]["content"])  # no SPF yet -> monitor first
        self.assertEqual(acts["takeover-old.x.com"]["change"], {"op": "delete", "type": "CNAME", "name": "old.x.com"})
        self.assertEqual(list(acts["headers"]["change"]["headers"]), ["X-Frame-Options"])
        self.assertEqual(acts["lookalikes"]["mode"], "manual")
        self.assertTrue(all(a["mode"] == "auto" for k, a in acts.items() if k != "lookalikes"))

    def test_enforce_existing_and_manual_elsewhere(self):
        dns = FakeDNS({("x.com", "NS"): ["ns1.domaincontrol.com."], ("x.com", "TXT"): ["v=spf1 include:a.com ?all"],
                       ("_dmarc.x.com", "TXT"): ["v=DMARC1; p=none; pct=50; rua=mailto:r@x.com"]})
        plan = remediate.build_plan("x.com", [F("email:spf-permissive"), F("email:dmarc-monitor"), F("vuln:eol:PHP", "vulnerability")], dns)
        acts = {a["id"]: a for a in plan["actions"]}
        self.assertEqual(plan["provider"], "GoDaddy")
        self.assertFalse(plan["auto_available"])
        self.assertEqual(acts["spf-restrict"]["change"]["content"], "v=spf1 include:a.com ~all")
        self.assertEqual(acts["dmarc-enforce"]["change"]["content"], "v=DMARC1; p=quarantine; rua=mailto:r@x.com")
        self.assertIn("manual-vuln:eol:PHP", acts)
        self.assertTrue(all(a["mode"] == "manual" for a in plan["actions"]))


class FakeCF:
    def __init__(self):
        self.calls = []
        self.records = {("TXT", "_dmarc.x.com"): [{"id": "d1", "content": '"v=DMARC1; p=none"', "name": "_dmarc.x.com"}],
                        ("CNAME", "old.x.com"): [{"id": "c1", "content": "gone.azurewebsites.net", "name": "old.x.com"}]}

    def __call__(self, method, path, token, body=None):
        self.calls.append((method, path, body))
        if path.startswith("/zones?name="):
            return [{"id": "z1"}] if path.split("=", 1)[1] == "x.com" else []
        if "/dns_records?" in path and method == "GET":
            q = dict(p.split("=") for p in path.split("?")[1].split("&"))
            return self.records.get((q["type"], q["name"]), [])
        if path.endswith("/entrypoint") and method == "GET":
            return {"rules": [{"id": "keep1", "ref": "other", "action": "rewrite", "expression": "true", "action_parameters": {}}]}
        if method == "POST":
            return {"id": "new1"}
        return {}


class ApplyTests(unittest.TestCase):
    def test_apply_create_update_delete_headers(self):
        cf = FakeCF()
        actions = [
            {"id": "spf-create", "change": {"op": "create", "type": "TXT", "name": "x.com", "content": "v=spf1 mx ~all"}},
            {"id": "dmarc-enforce", "change": {"op": "update", "type": "TXT", "name": "_dmarc.x.com", "match": "v=DMARC1; p=none",
                                               "content": "v=DMARC1; p=quarantine"}},
            {"id": "stale", "change": {"op": "update", "type": "TXT", "name": "_dmarc.x.com", "match": "v=DMARC1; p=other", "content": "z"}},
            {"id": "takeover", "change": {"op": "delete", "type": "CNAME", "name": "old.x.com"}},
            {"id": "headers", "change": {"op": "headers", "headers": {"X-Frame-Options": "SAMEORIGIN"}}},
        ]
        res = {r["id"]: r for r in remediate.apply_cloudflare("x.com", actions, "tok", cf=cf)}
        self.assertEqual(res["spf-create"]["created"], ["new1"])
        self.assertEqual(res["dmarc-enforce"]["previous"], '"v=DMARC1; p=none"')
        self.assertFalse(res["stale"]["ok"])
        self.assertEqual(res["takeover"]["deleted"][0]["id"], "c1")
        put = next(c for c in cf.calls if c[0] == "PUT")
        self.assertEqual([r.get("ref") for r in put[2]["rules"]], ["other", "tcl_security_headers"])

    def test_safe_messages(self):
        self.assertIn("rejected the API token", remediate.safe_cf_message(remediate.CloudflareError("Invalid request headers")))
        self.assertNotIn("secret", remediate.safe_cf_message(remediate.CloudflareError("internal secret detail")))

    def test_no_zone(self):
        cf = FakeCF()
        with self.assertRaises(remediate.CloudflareError):
            remediate._zone("other.org", "tok", lambda *a, **k: [])


class ApiTests(unittest.TestCase):
    def setUp(self):
        db = SessionLocal()
        d = MonitoredDomain(domain=f"fix{id(self)}.example", authorised=False)
        db.add(d)
        db.flush()
        s = ThreatScan(domain_id=d.id, status="done", grade="C", score=60, findings=[F("email:dmarc-missing")], summary={}, counts={})
        db.add(s)
        db.commit()
        self.domain_id, self.scan_id = d.id, s.id
        db.close()

    def test_plan_and_apply_rules(self):
        plan = {"domain": "x", "provider": "cloudflare", "auto_available": True,
                "actions": [{"id": "dmarc-create", "mode": "auto", "finding": "email:dmarc-missing", "change": {"op": "create"}}]}
        body = {"scan_id": self.scan_id, "action_ids": ["dmarc-create"], "cloudflare_token": "t" * 40, "confirm": True}
        with TestClient(app) as client, patch.object(threat_router, "build_plan", return_value=plan), \
                patch.object(threat_router, "submit_scan") as submit:
            got = client.get(f"/api/threat/scans/{self.scan_id}/fixes", headers=KEY).json()
            self.assertFalse(got["authorised"])
            url = f"/api/threat/domains/{self.domain_id}/fixes/apply"
            self.assertEqual(client.post(url, json=body, headers=KEY).status_code, 403)
            client.patch(f"/api/threat/domains/{self.domain_id}", json={"authorised": True}, headers=KEY)
            self.assertEqual(client.post(url, json={**body, "confirm": False}, headers=KEY).status_code, 400)
            with patch.object(threat_router, "apply_cloudflare", return_value=[{"id": "dmarc-create", "ok": True, "created": ["r1"]}]) as ap:
                r = client.post(url, json=body, headers=KEY)
            self.assertEqual(r.status_code, 200, r.text)
            self.assertEqual(ap.call_args.args[2], "t" * 40)
            self.assertIsNotNone(r.json()["rescan_id"])
            submit.assert_called_once()
            with patch.object(threat_router, "build_plan", return_value={**plan, "auto_available": False}):
                self.assertEqual(client.post(url, json=body, headers=KEY).status_code, 409)
        db = SessionLocal()
        fix = db.query(ThreatFix).filter(ThreatFix.domain_id == self.domain_id).one()
        self.assertNotIn("t" * 40, str(fix.results))  # token never stored
        db.close()


if __name__ == "__main__":
    unittest.main()
