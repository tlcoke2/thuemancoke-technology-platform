import csv
import os
import tempfile
import unittest
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ.setdefault("DATABASE_URL", "sqlite:///" + str(TMP / "crm.sqlite"))
os.environ["CRM_ADMIN_KEY"] = os.environ.get("CRM_ADMIN_KEY") or "t" * 32
os.environ["THREAT_MONITOR_ENABLED"] = "false"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import _lead_host, app, settings  # noqa: E402

settings.crm_admin_key = settings.crm_admin_key or "t" * 32
KEY = {"X-Admin-Key": settings.crm_admin_key}
PROSPECTS = Path(__file__).resolve().parents[2] / "marketing" / "prospects.csv"


def load_prospects():
    with PROSPECTS.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    leads = []
    for r in rows:
        lead = {k: v for k, v in r.items() if v}
        for num in ("estimated_value", "probability"):
            if num in lead:
                lead[num] = float(lead[num]) if num == "estimated_value" else int(lead[num])
        leads.append(lead)
    return leads


class CrmImportTests(unittest.TestCase):
    def test_lead_host(self):
        self.assertEqual(_lead_host("https://www.Example.com/contact"), "example.com")
        self.assertEqual(_lead_host("example.com:8080"), "example.com")
        self.assertEqual(_lead_host(None), "")

    def test_import_prospects_csv_and_dedupe(self):
        leads = load_prospects()
        self.assertGreaterEqual(len(leads), 20)
        with TestClient(app) as client:
            self.assertEqual(client.post("/api/crm/leads/import", json={"leads": leads}).status_code, 401)
            first = client.post("/api/crm/leads/import", json={"leads": leads}, headers=KEY)
            self.assertEqual(first.status_code, 200, first.text)
            created = first.json()["created"]
            self.assertGreater(created, 0)
            again = client.post("/api/crm/leads/import", json={"leads": leads}, headers=KEY).json()
            self.assertEqual(again["created"], 0)
            self.assertEqual(again["skipped"], len(leads))
            # Same website under a different name is still a duplicate.
            dup = dict(leads[0], organisation="Renamed Firm Ltd", contact_email=None)
            r = client.post("/api/crm/leads/import", json={"leads": [dup]}, headers=KEY).json()
            self.assertEqual(r["created"], 0)
            bad = client.post("/api/crm/leads/import", json={"leads": [{"organisation": "X"}]}, headers=KEY)
            self.assertEqual(bad.status_code, 422)


if __name__ == "__main__":
    unittest.main()
