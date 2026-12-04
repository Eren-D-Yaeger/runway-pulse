from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)


def test_health_and_java17_monte_carlo():
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["java17_core"]["available"] is True
    assert "4/4_ASSERTIONS_PASSED" in body["java17_core"]["banner"]


def test_baseline_simulation_returns_monotonic_quantiles():
    res = client.post("/api/simulate", json={"cash_k": 450, "mrr_k": 28, "burn_k": 52, "growth_pct": 8, "churn_pct": 3, "new_hires": 0})
    assert res.status_code == 200
    body = res.json()
    assert body["p10_mo"] <= body["p50_mo"] <= body["p90_mo"]
    assert len(body["fan"]) == 25


def test_aggressive_hiring_reduces_p50_runway():
    base = client.post("/api/simulate", json={"new_hires": 0}).json()
    hired = client.post("/api/simulate", json={"new_hires": 4}).json()
    assert hired["p50_mo"] < base["p50_mo"]


def test_high_churn_triggers_risk_alert():
    res = client.post("/api/simulate", json={"growth_pct": 2.0, "churn_pct": 11.0, "new_hires": 2})
    assert res.status_code == 200
    assert res.json()["verdict"] == "HIGH_CASH_OUT_RISK"
