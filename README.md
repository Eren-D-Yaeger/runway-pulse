# RunwayPulse

**Offline Seeded Monte Carlo Startup Runway & Burn Stress-Tester** built for **Ryze Hacks 2026 (\$2,720)**.

## Architecture
- **Java 17 Core (`java/RunwaySim.java`)**: Deterministic seeded 5,000-path Monte Carlo cash-flow simulator computing P10/P50/P90 runway and 18-month survival probability under hiring & churn shocks (`4/4` assertions).
- **Python FastAPI + SQLite WAL (`backend/app.py`)**: Local REST API (`/api/health`, `/api/simulate`) with persistent simulation ledger.
- **TypeScript Financial-Broadsheet UI (`web/` & `docs/`)**: Interactive SVG P10–P90 cash fan chart, stress presets, and zero-backend GitHub Pages parity.
