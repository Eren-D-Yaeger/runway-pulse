from fastapi.testclient import TestClient

from backend.app import app

client = TestClient(app)


def test_health_and_java17_monte_carlo():
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["ok"] is True
    assert body["java17_core"]["available"] is True
    assert "5/5_ASSERTIONS_PASSED" in body["java17_core"]["banner"]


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


def test_insolvent_paths_never_recover_and_stress_is_non_degenerate():
    res = client.post("/api/simulate", json={"cash_k": 450, "mrr_k": 28, "burn_k": 52, "growth_pct": 8, "churn_pct": 3, "new_hires": 3, "hire_cost_k": 8.5})
    assert res.status_code == 200
    body = res.json()
    assert body["p10_mo"] < body["p50_mo"] < body["p90_mo"]
    # Once P10 cash hits 0, it must stay 0 permanently (never zombie-recover)
    fan = body["fan"]
    hit_zero = False
    for pt in fan:
        if hit_zero:
            assert pt["p10"] == 0.0
        if pt["p10"] == 0.0:
            hit_zero = True
    # Overflow float at raw HTTP JSON boundary -> clean 422
    r_inf = client.post("/api/simulate", content=b'{"cash_k": 1e309}', headers={"Content-Type": "application/json"})
    assert r_inf.status_code == 422
