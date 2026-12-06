"""Offline tests for the TCL Threat Monitor (all network access is faked)."""
import os
import tempfile
import unittest
import urllib.error
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

TMP = Path(tempfile.mkdtemp(prefix="tcl-threat-test-"))
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TMP / "threat.sqlite"))
os.environ["CRM_ADMIN_KEY"] = os.environ.get("CRM_ADMIN_KEY") or "t" * 32
os.environ["THREAT_MONITOR_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.db import SessionLocal  # noqa: E402
from app.main import app, settings  # noqa: E402
from app.threat import engine  # noqa: E402
from app.threat.breach import check_breaches  # noqa: E402
from app.threat.darkweb import check_darkweb  # noqa: E402
from app.threat.common import Finding, clean_domain  # noqa: E402
from app.threat.email_auth import check_email, parse_dmarc, parse_spf  # noqa: E402
from app.threat.lookalike import permutations, split_domain  # noqa: E402
from app.threat.models import MonitoredDomain, ThreatScan  # noqa: E402
from app.threat.monitor import claim_due  # noqa: E402
from app.threat.surface import takeover_risk  # noqa: E402
from app.threat.vuln import fingerprint, kev_matches  # noqa: E402

# Settings may already be cached by another test module, so set the key directly.
settings.crm_admin_key = settings.crm_admin_key or "t" * 32
KEY = {"X-Admin-Key": settings.crm_admin_key}


class FakeDNS:
    """Resolver stand-in driven by a {(name, type): [records]} table."""

    def __init__(self, table=None, nx=()):
        self.table, self.nx = table or {}, set(nx)

    def query(self, name, rtype):
        if name in self.nx:
            return {"Status": 3}
        recs = self.table.get((name, rtype), [])
        return {"Status": 0, "Answer": [{"type": 1, "data": r} for r in recs]}

    def records(self, name, rtype):
        return [] if name in self.nx else list(self.table.get((name, rtype), []))

    def txt(self, name):  # same normalisation as Resolver.txt
        return [r.replace('" "', "").strip('"') for r in self.records(name, "TXT")]

    def exists(self, name):
        return False if name in self.nx else any(self.table.get((name, t)) for t in ("A", "MX", "NS"))


class ParsingTests(unittest.TestCase):
    def test_clean_domain(self):
        self.assertEqual(clean_domain("https://www.Example.co.uk/path"), "example.co.uk")
        for bad in ["localhost", "10.0.0.1", "exa mple.com", ""]:
            with self.assertRaises(ValueError):
                clean_domain(bad)

    def test_spf(self):
        self.assertFalse(parse_spf("v=spf1amxinclude:x.com~all")["valid"])
        p = parse_spf("v=spf1 a mx include:x.com ~all")
        self.assertTrue(p["valid"])
        self.assertEqual(p["all"], "~all")
        self.assertEqual(p["lookups"], 3)

    def test_dmarc(self):
        self.assertEqual(parse_dmarc("v=DMARC1; p=Reject; pct=50; rua=mailto:a@b.c")["policy"], "reject")


class EmailEngineTests(unittest.TestCase):
    def test_spoofable_domain(self):
        dns = FakeDNS({("x.com", "MX"): ["10 mx.x.com."], ("x.com", "TXT"): ['"v=spf1" "a" "~all"']})
        keys = {f.key for f in check_email("x.com", dns)[0]}
        self.assertIn("email:dmarc-missing", keys)
        self.assertIn("email:spf-malformed", keys)

    def test_well_configured_domain(self):
        dns = FakeDNS({
            ("x.com", "MX"): ["10 mx.x.com."], ("x.com", "TXT"): ["v=spf1 include:mail.com -all"],
            ("_dmarc.x.com", "TXT"): ["v=DMARC1; p=reject; rua=mailto:r@x.com"],
            ("google._domainkey.x.com", "TXT"): ["v=DKIM1; p=abc"], ("x.com", "DS"): ["1 13 2 ab"],
            ("x.com", "CAA"): ['0 issue "letsencrypt.org"'],
        })
        self.assertEqual(check_email("x.com", dns)[0], [])


class SurfaceAndLookalikeTests(unittest.TestCase):
    def test_dangling_cname_is_takeover(self):
        dns = FakeDNS(nx={"gone-app.herokuapp.com"})
        info = {"host": "app.x.com", "cname": ["gone-app.herokuapp.com"], "addresses": []}
        self.assertEqual(takeover_risk(info, dns), "gone-app.herokuapp.com")

    def test_live_cname_is_not_takeover(self):
        dns = FakeDNS({("live.herokuapp.com", "A"): ["1.2.3.4"]})
        info = {"host": "app.x.com", "cname": ["live.herokuapp.com"], "addresses": ["1.2.3.4"]}
        self.assertIsNone(takeover_risk(info, dns))

    def test_permutations(self):
        self.assertEqual(split_domain("brand.co.uk"), ("brand", "co.uk"))
        perms = permutations("brand.com")
        for expected in ["bran.com", "brnad.com", "brand.net", "brand-login.com", "b-rand.com"]:
            self.assertIn(expected, perms)
        self.assertNotIn("brand.com", perms)


class VulnTests(unittest.TestCase):
    def test_fingerprint_and_kev(self):
        tech = fingerprint({"server": "Apache/2.4.29", "x-powered-by": "PHP/7.4.3"},
                           '<meta name="generator" content="WordPress 6.1">')
        self.assertEqual(tech["PHP"], "7.4.3")
        self.assertEqual(tech["WordPress"], "6.1")
        kev = [{"vendorProject": "WordPress", "product": "WordPress", "cveID": "CVE-1"},
               {"vendorProject": "Microsoft", "product": "Exchange Server", "cveID": "CVE-2"}]
        self.assertEqual([k["cveID"] for k in kev_matches("WordPress", kev)], ["CVE-1"])


class BreachTests(unittest.TestCase):
    def test_not_configured(self):
        self.assertEqual(check_breaches("x.com", api_key="")[1]["status"], "not_configured")

    def test_exposed_accounts(self):
        def fake(url, headers, timeout):
            if "breacheddomain" in url:
                return 200, {"alice": ["Adobe"], "bob": ["Adobe", "Canva"]}
            return 200, [{"Name": "Adobe", "Title": "Adobe", "DataClasses": ["Email addresses", "Passwords"]},
                         {"Name": "Canva", "Title": "Canva", "DataClasses": ["Email addresses", "Names"]}]
        findings, summary = check_breaches("x.com", fetch=fake, api_key="k")
        self.assertEqual(summary["accounts"], 2)
        self.assertEqual(findings[0].evidence["accounts"], ["alice@x.com", "bob@x.com"])
        self.assertEqual(findings[0].severity, "high")

    def test_unverified_domain(self):
        def fake(url, headers, timeout):
            raise urllib.error.HTTPError(url, 403, "Forbidden", {}, None)
        self.assertEqual(check_breaches("x.com", fetch=fake, api_key="k")[1]["status"], "unverified")


class DarkWebTests(unittest.TestCase):
    def test_infostealers_and_service_breach(self):
        def fake(url, headers, timeout):
            if "hudsonrock" in url:
                return 200, {"employees": 12, "users": 3, "third_parties": 1,
                             "data": {"employees_urls": [{"url": "https://vpn.x.com"}]}}
            return 200, [{"Name": "X", "Title": "X Corp", "BreachDate": "2024-01-01", "PwnCount": 5000,
                          "DataClasses": ["Email addresses", "Passwords"]}]
        findings, summary = check_darkweb("x.com", fetch=fake)
        sev = {f.key: f.severity for f in findings}
        self.assertEqual(sev["darkweb:stealer-employees"], "critical")
        self.assertEqual(sev["darkweb:stealer-users"], "low")
        self.assertEqual(sev["darkweb:service-breach:X"], "high")
        self.assertEqual(summary["status"], "exposed")
        emp = next(f for f in findings if f.key == "darkweb:stealer-employees")
        self.assertEqual(emp.evidence["login_urls"], ["https://vpn.x.com"])

    def test_clean_and_unavailable(self):
        def clean(url, headers, timeout):
            return 200, ({"employees": 0, "users": 0} if "hudsonrock" in url else [])
        self.assertEqual(check_darkweb("x.com", fetch=clean), ([], {"sources": ["hibp_public", "hudson_rock"], "service_breaches": 0,
                                                                    "stealer_employees": 0, "stealer_users": 0,
                                                                    "stealer_third_parties": 0, "status": "clean"}))

        def down(url, headers, timeout):
            raise OSError("down")
        self.assertEqual(check_darkweb("x.com", fetch=down)[1]["status"], "error")


class ScoringTests(unittest.TestCase):
    def test_scores(self):
        self.assertEqual(engine.score_findings([])[:2], (100, "A"))
        score, grade, counts = engine.score_findings([{"severity": "critical"}])
        self.assertEqual((score, grade, counts["critical"]), (75, "C", 1))
        many = [{"severity": "high"}] * 10
        self.assertEqual(engine.score_findings(many)[0], 52)  # capped at 48
        lookalikes = [{"severity": "high", "category": "lookalike"}] * 30
        score, grade, counts = engine.score_findings(lookalikes)
        self.assertEqual((score, counts["high"]), (85, 30))  # capped at 15

    def test_engine_failure_is_isolated(self):
        def boom():
            raise RuntimeError("x")
        ok = Finding("k", "email", "low", "t", "d")
        findings, summary = engine.run_engines("x.com", engines={"a": boom, "b": lambda: ([ok], {}), "vulnerability": lambda: ([], {})})
        self.assertEqual(summary["a"]["status"], "error")
        self.assertEqual([f["key"] for f in findings], ["k"])


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        db = SessionLocal()
        db.query(ThreatScan).delete()
        db.query(MonitoredDomain).delete()
        db.commit()
        db.close()

    def test_requires_crm_key(self):
        self.assertEqual(self.client.get("/api/threat/domains").status_code, 401)

    def test_scan_lifecycle_and_new_findings(self):
        results = iter([
            [{"key": "a", "severity": "high", "category": "email", "title": "A", "detail": "", "recommendation": "", "evidence": {}}],
            [{"key": "a", "severity": "high", "category": "email", "title": "A", "detail": "", "recommendation": "", "evidence": {}},
             {"key": "b", "severity": "medium", "category": "web", "title": "B", "detail": "", "recommendation": "", "evidence": {}}],
        ])
        alerts = []

        def fake_submit(scan_id, notify=None):
            engine.execute_scan(scan_id, runner=lambda d, a: (next(results), {}), notify=lambda t, s, f: alerts.append([x["key"] for x in f]))

        with patch("app.threat.router.submit_scan", fake_submit):
            r = self.client.post("/api/threat/domains", json={"domain": "www.client.com", "monitor_enabled": True}, headers=KEY)
            self.assertEqual(r.status_code, 201)
            first = self.client.get(f"/api/threat/scans/{r.json()['queued_scan_id']}", headers=KEY).json()
            self.assertEqual((first["status"], first["new_finding_keys"]), ("done", []))
            dup = self.client.post("/api/threat/domains", json={"domain": "client.com"}, headers=KEY)
            self.assertEqual(dup.status_code, 409)
            second = self.client.post(f"/api/threat/domains/{r.json()['id']}/scan", headers=KEY).json()
            detail = self.client.get(f"/api/threat/scans/{second['id']}", headers=KEY).json()
        self.assertEqual(detail["new_finding_keys"], ["b"])
        self.assertEqual(alerts, [["b"]])
        listed = self.client.get("/api/threat/domains", headers=KEY).json()
        self.assertEqual(listed[0]["last_scan"]["id"], second["id"])

    def test_scheduler_claims_due_domains_once(self):
        db = SessionLocal()
        past = datetime.now(timezone.utc) - timedelta(minutes=5)
        db.add(MonitoredDomain(domain="due.com", monitor_enabled=True, interval_hours=24, next_scan_at=past))
        db.add(MonitoredDomain(domain="later.com", monitor_enabled=True, interval_hours=24,
                               next_scan_at=datetime.now(timezone.utc) + timedelta(hours=3)))
        db.commit()
        self.assertEqual(len(claim_due(db)), 1)
        self.assertEqual(len(claim_due(db)), 0)
        db.close()


if __name__ == "__main__":
    unittest.main()
