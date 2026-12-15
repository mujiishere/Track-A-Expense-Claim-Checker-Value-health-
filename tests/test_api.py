from uuid import uuid4
from fastapi.testclient import TestClient

from src.api import app
from src.llm_client import LLMClient, ProviderCallError

client = TestClient(app)


def test_health_and_version_endpoints():
    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert "status" in r_health.json()

    r_ver = client.get("/version")
    assert r_ver.status_code == 200
    body = r_ver.json()
    assert "commit_sha" in body
    assert "model_version" in body


def test_decide_approve_and_reject_smoke(monkeypatch):
    def _no_network(self, prompt: str, json_mode: bool = True):
        raise ProviderCallError("Offline test mode")

    monkeypatch.setattr(LLMClient, "_call_chain", _no_network)
    uid = uuid4().hex[:8]
    approve_payload = {
        "claim_id": f"CLM-SMOKE-1-{uid}",
        "bill_id": f"BILL-SMOKE-1-{uid}",
        "employee_id": f"EMP-SMK-{uid}",
        "grade": "L2",
        "trip_purpose": "Client visit",
        "travel_start_date": "2026-02-01",
        "travel_end_date": "2026-02-03",
        "bill_text": (
            "Vendor: Udupi Sagar\n"
            f"Bill No: INV-101-{uid}\n"
            "Date: 2026-02-02\n"
            "GSTIN: 29ABCDE1234F1Z5\n"
            "Thali: 650\n"
            "Total: Rs. 650.00"
        ),
    }
    r = client.post("/decide", json=approve_payload)
    assert r.status_code == 200
    assert r.json()["decision"] == "approve"

    reject_payload = dict(approve_payload)
    reject_payload["claim_id"] = f"CLM-SMOKE-2-{uid}"
    reject_payload["bill_id"] = f"BILL-SMOKE-2-{uid}"
    reject_payload["bill_text"] = (
        "Vendor: Spice Garden\n"
        f"Bill No: INV-102-{uid}\n"
        "Date: 2026-02-02\n"
        "GSTIN: 29ABCDE1234F1Z5\n"
        "Dinner: 950\n"
        "Total: Rs. 950.00"
    )
    r2 = client.post("/decide", json=reject_payload)
    assert r2.status_code == 200
    assert r2.json()["decision"] == "reject"
    assert r2.json()["primary_rule_id"] == "M-1"

    if client.get("/health").json().get("database_connected"):
        r_get = client.get(f"/claims/{approve_payload['claim_id']}")
        assert r_get.status_code == 200
        assert r_get.json()["decision"] == "approve"
        assert client.get(f"/claims/DOES-NOT-EXIST-{uid}").status_code == 404


def test_bad_input_returns_4xx_not_500():
    bad_payload = {
        "claim_id": "CLM-BAD",
        "bill_id": "BILL-BAD",
        "employee_id": "EMP-001",
        "trip_purpose": "Client visit",
        "travel_start_date": "2026-02-05",
        "travel_end_date": "2026-02-01",  # invalid range
        "bill_text": "Total: 100",
    }
    r = client.post("/decide", json=bad_payload)
    assert r.status_code == 400
