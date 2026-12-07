from __future__ import annotations

import json
import math
import random
import sqlite3
import subprocess
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent.parent
JAVA_DIR = ROOT / "java"
WEB_DIR = ROOT / "web"
DB_PATH = ROOT / "data" / "runway_ledger.sqlite3"
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="RunwayPulse Startup Cash-Flow Stress Tester", version="1.0.0")


@app.exception_handler(RequestValidationError)
async def _safe_validation_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    safe_errors = [
        {"loc": list(e.get("loc", [])), "msg": str(e.get("msg", "")), "type": str(e.get("type", ""))}
        for e in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": safe_errors})
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS sim_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at REAL NOT NULL,
                cash_k REAL NOT NULL,
                mrr_k REAL NOT NULL,
                burn_k REAL NOT NULL,
                new_hires INTEGER NOT NULL,
                p50_mo REAL NOT NULL,
                survival_18m_pct REAL NOT NULL
            )
            """
        )


init_db()


class SimRequest(BaseModel):
    cash_k: float = Field(default=450.0, ge=10.0, le=5000.0, allow_inf_nan=False)
    mrr_k: float = Field(default=28.0, ge=0.0, le=500.0, allow_inf_nan=False)
    burn_k: float = Field(default=52.0, ge=5.0, le=500.0, allow_inf_nan=False)
    growth_pct: float = Field(default=8.0, ge=-10.0, le=40.0, allow_inf_nan=False)
    churn_pct: float = Field(default=3.0, ge=0.0, le=25.0, allow_inf_nan=False)
    new_hires: int = Field(default=0, ge=0, le=12)
    hire_cost_k: float = Field(default=8.5, ge=2.0, le=25.0, allow_inf_nan=False)


def run_monte_carlo(req: SimRequest, paths: int = 800) -> dict[str, Any]:
    rng = random.Random(20261210)
    horizon = 24
    monthly_cash_paths: list[list[float]] = [[] for _ in range(horizon + 1)]
    runways: list[float] = []
    survived_18 = 0

    for _ in range(paths):
        cash = req.cash_k
        mrr = req.mrr_k
        burn = req.burn_k + req.new_hires * req.hire_cost_k
        rw = float(horizon)
        dead = False
        monthly_cash_paths[0].append(cash)
        for m in range(1, horizon + 1):
            if dead:
                monthly_cash_paths[m].append(0.0)
                continue
            z = rng.gauss(0.0, 1.0)
            eff_g = (req.growth_pct / 100.0) + z * 0.025
            eff_c = max(0.005, (req.churn_pct / 100.0) - z * 0.008)
            mrr = max(0.0, mrr * (1.0 + eff_g - eff_c))
            net = mrr - burn
            prev_cash = cash
            cash += net
            if cash <= 0.0:
                rw = (m - 1.0) + max(0.0, prev_cash / max(1e-6, -net))
                dead = True
                cash = 0.0
            monthly_cash_paths[m].append(round(cash, 1))
        if rw > 18.0 or (not dead and rw >= 18.0):
            survived_18 += 1
        runways.append(rw)

    runways.sort()
    p10 = round(runways[int(paths * 0.10)], 1)
    p50 = round(runways[paths // 2], 1)
    p90 = round(runways[int(paths * 0.90)], 1)
    surv18 = round((survived_18 * 100.0) / paths, 1)

    fan = []
    for m in range(horizon + 1):
        arr = sorted(monthly_cash_paths[m])
        fan.append(
            {
                "month": m,
                "p10": arr[int(paths * 0.10)],
                "p50": arr[paths // 2],
                "p90": arr[int(paths * 0.90)],
            }
        )

    verdict = (
        "DEFAULT_ALIVE_BUFFER"
        if surv18 >= 85.0
        else ("FUNDRAISE_WINDOW_NOW" if surv18 >= 50.0 else "HIGH_CASH_OUT_RISK")
    )
    return {
        "p10_mo": p10,
        "p50_mo": p50,
        "p90_mo": p90,
        "survival_18m_pct": surv18,
        "monthly_burn_k": round(req.burn_k + req.new_hires * req.hire_cost_k, 1),
        "verdict": verdict,
        "fan": fan,
        "disclaimer": "Deterministic seeded Monte Carlo financial modeling tool — not licensed investment or accounting advice.",
    }


def probe_java() -> dict[str, Any]:
    if not (JAVA_DIR / "RunwaySim.class").exists():
        return {"available": False}
    try:
        proc = subprocess.run(
            ["java", "-cp", str(JAVA_DIR), "RunwaySim", "--bench"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        )
        lines = [ln.strip() for ln in proc.stdout.splitlines() if ln.strip()]
        return {"available": True, "banner": lines[0], "metrics": json.loads(lines[-1])}
    except Exception as exc:
        return {"available": False, "error": str(exc)}


@app.get("/api/health")
def health() -> dict[str, Any]:
    return {"ok": True, "service": "RunwayPulse", "offline_mode": True, "java17_core": probe_java()}


@app.post("/api/simulate")
def simulate(req: SimRequest) -> dict[str, Any]:
    res = run_monte_carlo(req)
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO sim_runs (created_at, cash_k, mrr_k, burn_k, new_hires, p50_mo, survival_18m_pct) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (time.time(), req.cash_k, req.mrr_k, req.burn_k, req.new_hires, res["p50_mo"], res["survival_18m_pct"]),
        )
    return res


if (WEB_DIR / "dist").exists():
    app.mount("/dist", StaticFiles(directory=str(WEB_DIR / "dist")), name="dist")


@app.get("/styles.css")
def styles_css() -> FileResponse:
    return FileResponse(WEB_DIR / "styles.css")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html")
