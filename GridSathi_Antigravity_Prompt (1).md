# GridSathi: build prompt

Build **GridSathi: AI-Driven Energy Demand Forecasting and Smart Demand-Side Coordination Platform Using Machine Learning and Multi-Objective Reinforcement Learning**. It is a college mini-project that must be finished and demonstrable **in one day**.

Read the synopsis PDF in this workspace for background. Where it and this prompt differ on scope or method, follow this prompt.

## 0. Working rules
- A small app that works end to end beats a large one that is half done.
- Build in the stages in section 9. After each stage, run it, fix errors, and tell me what to check before going on.
- Never hardcode results. R² 0.97, MAPE 3.42%, PAR reduction 69.8% and F = 372.24 are figures quoted from literature; show them only under a "Synopsis reference values" label, separate from measured values.
- If something is simplified or not implemented, say so on screen and in the README.
- Everything runs locally. No paid APIs, no API keys, no real hardware.

## 1. Stack
- Frontend: React, Vite, Tailwind CSS, Recharts, Lucide React.
- Backend: Python, FastAPI, pandas, NumPy, scikit-learn, XGBoost, SciPy, PyTorch (CPU).
- Storage: CSV for data, one JSON file for decision history. No database, no login.
- One shared state: the selected scenario and all results come from the backend, so every page shows the same numbers.

## 2. Design
Dark navy background, charcoal glass cards, cyan highlights, emerald for good status, amber/red for warnings. Clean, readable, responsive. Left sidebar; top bar with logo, backend status, simulated time and scenario selector.

Pages:
1. Operations Overview
2. Load Forecast
3. Smart Scheduler (includes Trust Gate and Decision History)
4. SCADA Digital Twin
5. EV, Solar & Battery
6. Budget & Energy Health
7. Results & Validation

The Copilot is a slide-out chat panel available on every page.

## 3. Data
- Generate one year of hourly synthetic residential demand with a fixed random seed: daily and weekly patterns, seasonal temperature for Bengaluru, cooling load above 24°C, random noise, a few injected anomalies.
- Allow CSV upload with columns `timestamp, load_kw, temperature_c`. Validate and show clear errors.
- Label the source (synthetic or uploaded) wherever results appear.
- Demo Time-of-Day tariff, editable, labelled as illustrative: 22:00–06:00 ₹5/kWh, 06:00–18:00 ₹7, 18:00–22:00 ₹9.

## 4. Layer 1: Forecasting
- XGBoost regression for the next 24 hours.
- Features: hour, weekday, month, temperature, cooling degree hours, load lag 24h and 168h, rolling mean computed only from data at least 24h old (no leakage).
- Chronological split: 70% train, 15% calibration, 15% test.
- 95% split conformal intervals with the finite-sample quantile, computed **separately for each hour of day** so the width varies.
- Flag **high uncertainty** if interval half-width exceeds 15% of the prediction (configurable), or if temperature is outside the training range.
- Show forecast with bounds, actual vs predicted, and measured R², MAE, RMSE, MAPE and interval coverage.

## 5. Layer 3: Scheduler
Default appliances (editable):

| Appliance | Type | kW | Duration | Usual start | Allowed window |
|---|---|---|---|---|---|
| Refrigerator | Critical | 0.15 | 24h | 00:00 | fixed |
| Medical device | Critical | 0.1 | 24h | 00:00 | fixed |
| Washing machine | Shiftable | 0.8 | 2h | 19:00 | 08:00–23:00 |
| Dishwasher | Shiftable | 1.2 | 1h | 20:00 | 13:00–24:00 |
| Water heater | Controllable | 2.0 | 1h | 19:00 | 05:00–21:00 |
| AC | Controllable | 1.5 | 6h | 18:00 | start 18:00–20:00 |
| EV charger | Controllable | 3.3 | 3h | 19:00 | 18:00–07:00 next day |

- To avoid counting appliances twice, the forecast is the community/base demand signal used to identify stressed hours; household cost and PAR are calculated from a base load of 0.4 kW plus these appliances.
- Objectives: electricity cost, PAR (peak ÷ average load), discomfort (hours moved from the usual start).
- **Benchmark optimizer:** search all feasible start times exhaustively (use pruning or vectorisation). This gives the true best answer for the weighted objective.
- **MO-DQN:** a small DQN that places one flexible appliance at a time; infeasible actions are masked; experience replay and target network; weighted multi-objective reward; three weight presets (Save money, Balanced, Comfort first). Show the training reward curve and compare its result with the benchmark. Report the gap honestly.
- Pareto chart: cost vs peak vs discomfort across many weight combinations.
- Before vs after: schedule timeline, cost, peak, PAR, discomfort.

### Trust Gate (every recommendation passes through it)
- Critical appliances are never moved or interrupted.
- Locked appliances are never moved without approval.
- Deadlines and minimum on/off times are never violated.
- High forecast uncertainty: show a warning, require approval, and only allow moves of 2 hours or less.
- Each change has a plain-language reason built from the actual numbers.
- User can Accept, Reject or Edit. Save every decision to Decision History with time, scenario, before/after values, uncertainty status, safety checks, user choice and reason.

## 6. Headline innovation: Community Rebound Guard
If every home moves appliances to the same cheap hour, a new peak appears. Demonstrate and prevent this.
- Simulate 50 households with slightly different appliances, usual times and deadlines.
- Compare three cases on one chart, with a transformer capacity line: (a) no optimization, (b) each home optimizes only for its own bill, (c) Rebound Guard, where homes are scheduled one after another and each sees only the **total** load already planned, with a penalty for adding to the peak.
- Respect every home's locks and deadlines.
- Show community peak, PAR, hours above transformer capacity, and average bill per home for all three, including any extra cost the guard causes.
- Capacity should be chosen from the simulated data and displayed as an assumption. Do not force the result; show whatever the simulation produces.

## 7. Other layers
### Layer 2: SCADA 2×2 Digital Twin
- Framed as a commercial building demo (chiller and AC).
- Factors: Chiller ON/OFF, AC ON/OFF; 5 noisy simulated replicates for each of the 4 combinations.
- Table, main effects, interaction, two-way ANOVA with F, p and critical F computed by SciPy from the actual degrees of freedom.
- Virtual relay buttons with a 5-minute minimum dwell time (with a demo speed-up), maximum switches per hour, switch counter, warnings and history. Rejected commands show why.
- Scheduler switching of the AC must pass this same check.

### Layer 4: EV, Solar & Battery
- 10 to 100 EVs: uncoordinated, coordinated and priority charging.
- Simplified feeder voltage drop ΔV% = (P·R + Q·X)/V² × 100 with documented values; transformer loading.
- Frequency: an **illustrative** deviation index only, noting that real frequency depends on the whole grid. Show the synopsis target ±0.04 Hz.
- Voltage target 2.8%, outer limit 5%, both labelled as project limits.
- PV and battery: inputs for PV kWp, battery kWh, efficiency, cost; hourly simulation; self-consumption, import, export, simple payback.
- Battery reserve never below 40%. Discharge (V2H/BESS) only when tariff saving is greater than the estimated degradation cost per kWh; show the calculation. Label degradation as an estimate.

### Layer 5: Budget, Anomalies, Health, Copilot
- Budget: from the first 15 days of spend, project the 30-day total against the user's budget. If over, a greedy fractional-knapsack trimmer suggests minutes to cut from flexible appliances, ranked by saving per unit of comfort lost. Never trim critical or locked ones.
- Anomalies: Isolation Forest on aggregate load. Show time, excess kWh and estimated cost, labelled "possible anomaly". Do not name an appliance. Report how many injected anomalies were found and how many false alarms.
- Health score 0–100, shown with its formula: peak behaviour 25, budget 20, scheduling 20, standby/anomalies 15, renewable use 10, cost efficiency 10. Grades: A+ ≥90, A ≥80, B ≥70, C ≥60, D below 60.
- Copilot: local, template-based, reading live application state. Offer buttons for: Why was my washing machine moved? What is my peak demand? How much can I save? Is my battery reserve enough? Why is there a warning? Say that it is rule-based, not a generative model.

## 8. Scenarios and results page
One-click scenarios that update every page: Normal Day, Heatwave, EV Charging Rush, Budget Overrun, plus Reset.

Results & Validation shows measured forecasting metrics, DQN vs benchmark, before/after scheduling, comfort and deadline violations, rebound comparison, ANOVA, grid and budget results, and separately the synopsis reference values.

## 9. Build order
1. Data, forecasting API, app shell, Overview and Forecast pages.
2. Scheduler (benchmark first, then DQN), Trust Gate, history.
3. Community Rebound Guard and scenarios.
4. SCADA, EV/Solar/Battery, Budget/Health, Copilot, Results.
5. Tests and README (setup commands, architecture, demo script, what is simplified, limitations).

Only if everything above works: add Puma Optimizer to tune the DQN reward weights, following the published algorithm. Otherwise list it as future work. Never label random search as Puma Optimizer.

## 10. Acceptance checks
- The app starts from the README commands and works with no upload.
- Changing scenario changes forecast, schedule and grid results consistently.
- A locked appliance never moves; no deadline is broken; battery never drops below 40%.
- High uncertainty forces approval.
- A rapid relay toggle is rejected.
- Write automated tests for these rules and show they pass.
