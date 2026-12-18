# GridSathi — AI-Driven Energy Demand Forecasting & Smart Demand-Side Coordination

GridSathi is a local, zero-API-key energy forecasting and demand-side coordination platform built in Python (**FastAPI**, **XGBoost**, **pandas**, **NumPy**, **SciPy**) with a build-free **React 18 + Tailwind + Recharts** web cockpit served directly by FastAPI.

## Current Build Status: Complete Platform (Layers 1–5 + Puma Optimizer + Validation Exports)
- **Layer 1 — Data & Load Forecasting (`backend/data_service.py`, `backend/forecast_service.py`)**:
  - Deterministic 1-year (8,760 hours) synthetic Bengaluru residential community demand generator (`seed=42`, cooling load above 24°C, weekly/seasonal patterns, 14 logged injected anomalies).
  - Real Indian CSV ingestion (`data/kaggle_india/*.csv` inspection/loader + UI upload) supporting schema auto-mapping (e.g., Delhi 5-minute `datetime, Power demand, temp` and Grid-India exports), timestamp deduplication, missing-value linear interpolation (`<=10%`), sub-hourly-to-1h resampling, and zero-load-safe MAPE calculation.
  - Editable Time-of-Day tariff in Indian Rupees (`22:00–06:00 ₹5`, `06:00–18:00 ₹7`, `18:00–22:00 ₹9`).
  - Native `xgboost.train` regression with strictly zero-leakage features (`hour`, `weekday`, `month`, `temperature_c`, `cooling_degree_hours`, `lag_24h`, `lag_168h`, `rolling_mean_24h`, `rolling_mean_7d`), chronological 70/15/15 split, per-hour 95% finite-sample split conformal intervals, and high-uncertainty flagging.
- **Layer 2 — SCADA 2×2 Digital Twin (`backend/scada_service.py`)**:
  - Commercial building Chiller × AC 2×2 factorial experiment (5 noisy replicates per cell) with dynamic `scipy.stats.f` two-way ANOVA (`F`, `p`, `F_crit`), virtual PLC relays enforcing a 5-minute minimum dwell time (`1x/10x/60x` demo speed-up) and max 6 switches/hour, coupled directly with Scheduler AC switching.
- **Layer 3 — Smart Scheduler, Trust Gate, Puma Optimizer & 50-Home Community Rebound Guard (`backend/scheduler_service.py`, `backend/puma_optimizer.py`, `backend/rebound_service.py`)**:
  - 7 editable appliances (2 Critical, 2 Shiftable, 3 Controllable) over a `0.4 kW` household base load, vectorized exhaustive benchmark optimizer, pure-NumPy MO-DQN (`_NumpyMLP` with replay buffer, soft target network, and infeasible action masking across `Save money`, `Balanced`, `Comfort first` presets), Pareto frontier, Trust Gate (`<=2h` cap & forced approval under high uncertainty), and JSON Decision History (`data/decision_history.json`).
  - **Puma Optimizer (`backend/puma_optimizer.py`)**: Published metaheuristic (Abdollahzadeh et al., 2024 — Inexperienced dual Explore/Exploit calibration + Experienced adaptive phase switching) exposed via `POST /api/scheduler/puma-tune` to tune MO-DQN reward weights `(w_cost, w_par, w_disc)` and route the tuned schedule through the Trust Gate.
  - **Headline Innovation — 50-Household Community Rebound Guard**: Compares No Optimization, Selfish Bill-Only, and sequential aggregate-only Rebound Guard against an assumed transformer capacity (`85%` of Normal Day unoptimized peak), respecting every household's locks and windows.
- **Layer 4 — EV Fleet Governance & PV-BESS Simulation (`backend/grid_service.py`)**:
  - 10–100 EVs (`Uncoordinated`, `Coordinated`, `Priority`), radial feeder voltage drop `ΔV% = (P·R + Q·X)/V² × 100` against `2.8%` target and `5.0%` outer limit, illustrative local frequency deviation index (`±0.04 Hz` target), and hourly PV-BESS simulation enforcing a hard `40%` SoC reserve floor and tariff-saving vs estimated degradation check.
- **Layer 5 — Budget Sentinel, Anomaly Audit, Health Score, Copilot & Validation Exports (`backend/health_service.py`, `backend/report_service.py`, `backend/state_service.py`)**:
  - 15-day to 30-day budget projection with greedy fractional-knapsack trimmer (never trimming Critical or Locked appliances), pure-NumPy Isolation Forest anomaly audit, 0–100 Energy Health Score (`A+` through `D`), live rule-based XAI Copilot, and **Results & Validation** page with live **PDF, CSV, JSON, and Markdown** report exports.
- **Currency Policy**: All electricity pricing, tariffs, budgets, and costs across GridSathi use **Indian Rupees (`₹` / `INR`) only** (never USD).

---

## Installation & Environment Configuration

- **Python**: `3.12` (tested on Python `3.12.10`)
- **Environment**: Local execution, zero external API keys required.
- **Windows Application Control Note**: Always invoke Python modules via `python -m ...` (avoid running `pip.exe` or `uvicorn.exe` directly, and do not run Vite/esbuild/npm builds).

Install pinned dependencies from `requirements.txt`:
```powershell
cd C:\Users\prana\Desktop\gridsathi
python -m pip install -r requirements.txt
```

Verify dependency consistency:
```powershell
python -m pip check
```

---

## Startup Instructions (Backend + Frontend)

The FastAPI backend serves both the REST API and the build-free React frontend (`/` and `/static/*`) on the same port:

```powershell
cd C:\Users\prana\Desktop\gridsathi
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open in your browser:
- **Frontend Cockpit:** `http://127.0.0.1:8000`
- **Interactive Swagger API Docs:** `http://127.0.0.1:8000/docs`

*(No separate frontend build or Node dev server is required.)*

---

## Project Folder Structure

```text
gridsathi/
├── backend/
│   ├── main.py                 # FastAPI app, REST endpoints & static frontend serving
│   ├── state_service.py        # Single shared GridSathiState across all 5 layers
│   ├── data_service.py         # Synthetic Bengaluru data, Indian Kaggle CSV preprocessing & ToD tariffs
│   ├── forecast_service.py     # Zero-leakage XGBoost STLF & per-hour 95% split conformal bounds
│   ├── scheduler_service.py    # Exhaustive Benchmark, NumPy MO-DQN, Pareto frontier & Trust Gate
│   ├── puma_optimizer.py       # Puma Optimizer (Abdollahzadeh et al., 2024) weight tuner
│   ├── rebound_service.py      # 50-household Community Rebound Guard simulator
│   ├── scada_service.py        # 2×2 Factorial ANOVA (SciPy) & virtual PLC relay interlocks
│   ├── grid_service.py         # 10–100 EV fleet feeder ΔV% & PV-BESS 40% SoC reserve simulator
│   ├── health_service.py       # 15d→30d Budget Sentinel, NumPy Isolation Forest & Health Score
│   └── report_service.py       # Pure-Python PDF, CSV, JSON & Markdown validation report builder
├── frontend/
│   ├── index.html              # Tailwind Play CDN + React 18 UMD + Recharts 2.12.7 + htm 3.1.1
│   ├── styles.css              # Dark-navy glassmorphic theme & tabular numeric styles
│   ├── api.js                  # REST API client & Blob file downloader
│   ├── app.js                  # Root SPA state, toast notifications & page routing
│   ├── components/
│   │   ├── Icons.js            # Inline crisp SVG icons
│   │   └── Shell.js            # Responsive sidebar, top scenario/status bar & Copilot drawer
│   └── pages/
│       ├── OverviewPage.js     # Page 1: Operations Overview & editable ToD tariff
│       ├── ForecastPage.js     # Page 2: Load Forecast, diagnostics, Kaggle loader & CSV upload
│       ├── SchedulerPage.js    # Page 3: MO-DQN, Benchmark, Puma Optimizer, Trust Gate & Rebound Guard
│       ├── ScadaPage.js        # Page 4: SCADA 2×2 ANOVA & PLC relay dwell/wear interlocks
│       ├── GridPage.js         # Page 5: EV Fleet Governance & Rooftop PV-BESS
│       ├── HealthPage.js       # Page 6: Budget Sentinel, Isolation Forest & Energy Health Score
│       └── ResultsPage.js      # Page 7: Validation summary charts, observations & PDF/CSV/JSON/MD exports
├── data/
│   ├── demand_1yr.csv          # Deterministic 8,760-hour synthetic Bengaluru dataset
│   ├── injected_anomalies.json # Ground-truth log of 14 injected anomalies
│   ├── decision_history.json   # Persisted Trust Gate Accept/Reject/Edit audit log
│   └── kaggle_india/           # Drop folder for real Indian electricity demand CSVs
├── tests/
│   ├── test_stage1.py          # Data, zero-leakage forecast, conformal coverage, Kaggle resampling
│   ├── test_stage2.py          # Benchmark, MO-DQN, Trust Gate, Decision History, Copilot
│   ├── test_stage3.py          # 50-home Rebound Guard & scenario coupling
│   ├── test_stage4.py          # SCADA ANOVA/relays, EV/PV 40% SoC, Budget, Isolation Forest, Results
│   ├── test_stage5_puma.py     # Puma Optimizer weight tuning & Trust Gate integration
│   └── test_stage6_integration.py # PDF/CSV/JSON/MD exports, dirty Indian CSV preprocessing & API smoke tests
├── requirements.txt            # Pinned Python 3.12 runtime dependencies
└── README.md
```

---

## REST API Reference

| Method | Endpoint | Purpose |
|---|---|---|
| `GET` | `/api/health` | Backend liveness, active scenario, dataset source & row count |
| `GET` | `/api/state` | Shared metadata, tariff tiers, date range, preprocessing report & `kaggle_india` scan |
| `GET` | `/api/overview` | Operations Overview KPIs, next-24h forecast & synopsis reference values |
| `GET` | `/api/forecast?test_window_hours=168` | Measured forecast metrics, test actual-vs-predicted & per-hour conformal table |
| `POST` | `/api/scenario` | Switch active scenario (`Normal Day`, `Heatwave`, `EV Charging Rush`, `Budget Overrun`) |
| `POST` | `/api/forecast/config` | Update conformal high-uncertainty width threshold (%) |
| `POST` | `/api/tariff` | Update and validate 24-hour Time-of-Day tariff tiers (INR) |
| `POST` | `/api/data/upload` | Validate, preprocess, and train XGBoost on uploaded CSV (`{filename, csv_text}`) |
| `GET` | `/api/data/sample-csv` | Download a valid 600-hour sample CSV for upload testing |
| `GET` | `/api/data/datasets` | Inspect active dataset and scan `data/kaggle_india/` |
| `POST` | `/api/data/load-kaggle` | Load a validated Indian CSV from `data/kaggle_india/` |
| `POST` | `/api/reset` | Reset scenario, tariff, appliances, SCADA, grid & budget (and optionally restore synthetic data) |
| `POST` | `/api/copilot/ask` | Query the deterministic rule-based XAI Copilot |
| `GET` | `/api/scheduler` | Get Baseline, Benchmark, MO-DQN, Pareto, Puma tuning & Decision History |
| `POST` | `/api/scheduler/run` | Re-run scheduler for a preset (`Save money`, `Balanced`, `Comfort first`) & seed |
| `POST` | `/api/scheduler/puma-tune` | Run Puma Optimizer (Abdollahzadeh et al., 2024) to tune MO-DQN reward weights |
| `POST` | `/api/scheduler/appliances` | Update appliance power, duration, usual starts & safety locks |
| `POST` | `/api/scheduler/decision` | Submit `Accept`, `Reject`, or `Edit` (`dqn`, `benchmark`, or `puma`) to Decision History |
| `GET` | `/api/history` | Retrieve persisted Trust Gate Decision History |
| `GET` / `POST` | `/api/rebound`, `/api/rebound/run` | Run 50-home Community Rebound Guard simulation |
| `GET` / `POST` | `/api/scada`, `/api/scada/relay`, `/api/scada/speedup` | SCADA 2×2 ANOVA and PLC relay actuation with dwell/wear interlocks |
| `GET` / `POST` | `/api/grid`, `/api/grid/config` | 10–100 EV fleet & PV-BESS simulation (40% SoC floor) |
| `GET` / `POST` | `/api/budget-health`, `/api/budget-health/config` | Budget Sentinel, Isolation Forest & 0–100 Energy Health Score |
| `GET` | `/api/results` | Unified measured metrics, dynamic observations & synopsis reference values |
| `GET` | `/api/results/export?fmt=pdf\|csv\|json\|md` | Download live validation report as PDF, CSV, JSON, or Markdown |

---

## Automated Tests

Run all automated test suites (Stages 1–6):
```powershell
python -m unittest tests/test_stage1.py tests/test_stage2.py tests/test_stage3.py tests/test_stage4.py tests/test_stage5_puma.py tests/test_stage6_integration.py -v
```

---

## Simplifications, Limitations & Notes
- **No frontend bundler**: Uses React 18 UMD, ReactDOM 18 UMD, Recharts 2.12.7 UMD, `htm` 3.1.1, and Tailwind CDN in plain JS to comply with Windows Application Control policies.
- **No `scikit-learn` / `PyTorch` / `python-multipart` runtime dependency**: `scikit-learn` DLLs are blocked by Application Control on this machine, so Layer 1 uses `xgboost.train` + NumPy, Layer 3 uses a pure-NumPy MLP (`_NumpyMLP`) for MO-DQN, Layer 5 uses a pure-NumPy Isolation Forest, PDF exports use a pure-Python PDF 1.4 writer, and CSV uploads post JSON `{filename, csv_text}`.
- **`data/kaggle_india/`**: Ships empty (no fabricated "real-world" data is bundled). Drop any real Indian load CSV into `data/kaggle_india/` or upload it on the **Load Forecast** page to evaluate on real telemetry.
- **Copilot**: Deterministic local rule/template engine reading live backend state (not a generative LLM).
- **Literature values**: Synopsis numbers (`R² 0.9702`, `MAPE 3.42%`, `PAR reduction 69.8%`, `F = 372.24`, `ΔV ≤ 2.8%`) are displayed strictly under **Synopsis reference values** and never mixed with measured results.
