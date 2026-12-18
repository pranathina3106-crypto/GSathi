"""Stage 4 (Layer 5): Mid-Month Budget Sentinel, Pure-NumPy Isolation Forest Anomaly Audit & Energy Health Score."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from backend.data_service import DatasetBundle, get_tariff_rate_for_hour
from backend.scheduler_service import build_hourly_tariff_array, get_active_hours

DEFAULT_MONTHLY_BUDGET_INR = 7200.0

COMFORT_LOSS_PER_MIN = {
    "Shiftable": 0.30,
    "Controllable": 0.50,
}


def run_budget_sentinel(
    scenario_name: str,
    monthly_budget_inr: float,
    tariff_tiers: list[dict[str, Any]],
    scheduler_payload: dict[str, Any],
    effective_appliances: list[dict[str, Any]],
) -> dict[str, Any]:
    """Project 30-day bill from first 15 days and run greedy fractional-knapsack trimmer if over budget."""
    budget = max(500.0, float(monthly_budget_inr))
    tariff_arr = build_hourly_tariff_array(tariff_tiers)

    dqn_sched = scheduler_payload["trust_gate_dqn"]["safe_schedule"]
    daily_cost = float(dqn_sched["cost_inr"])

    # Scenario mid-month drift factor (Budget Overrun reflects elevated cumulative spend in days 1..15)
    drift_mult = {
        "Normal Day": 0.98,
        "Heatwave": 1.12,
        "EV Charging Rush": 1.10,
        "Budget Overrun": 1.18,
    }.get(scenario_name, 1.0)

    first_15_days_spend = round(daily_cost * 15.0 * drift_mult, 2)
    projected_30_day_spend = round(first_15_days_spend * 2.0, 2)
    overrun_inr = round(max(0.0, projected_30_day_spend - budget), 2)
    over_budget = overrun_inr > 0.0

    candidates: list[dict[str, Any]] = []
    starts = dqn_sched["starts"]
    for app in effective_appliances:
        # Critical and locked appliances are NEVER trimmed
        if app.get("type") == "Critical" or app.get("locked", False):
            continue
        aid = app["id"]
        s = int(starts.get(aid, app["usual_start"])) % 24
        dur_h = int(app["duration_h"])
        pwr = float(app["power_kw"])
        active_hrs = get_active_hours(s, dur_h)
        avg_rate = float(np.mean([tariff_arr[h] for h in active_hrs]))
        saving_per_min = (pwr * avg_rate) / 60.0
        comfort_loss = 0.65 if aid == "ev_charger" else COMFORT_LOSS_PER_MIN.get(app["type"], 0.45)
        ratio = saving_per_min / max(comfort_loss, 1e-6)
        max_cut_min = int(round(dur_h * 60 * 0.50))  # Cap cut at 50% of daily runtime
        candidates.append(
            {
                "appliance_id": aid,
                "name": app["name"],
                "type": app["type"],
                "power_kw": pwr,
                "duration_min": dur_h * 60,
                "avg_rate_inr": round(avg_rate, 2),
                "saving_per_min_inr": round(saving_per_min, 4),
                "comfort_loss_per_min": comfort_loss,
                "saving_per_comfort_ratio": round(ratio, 4),
                "max_cut_min": max_cut_min,
            }
        )

    candidates.sort(key=lambda c: c["saving_per_comfort_ratio"], reverse=True)

    trim_plan: list[dict[str, Any]] = []
    target_15day_cut = overrun_inr
    remaining_cut_needed = target_15day_cut

    if over_budget:
        for cand in candidates:
            if remaining_cut_needed <= 0.01:
                break
            max_15day_saving = cand["saving_per_min_inr"] * cand["max_cut_min"] * 15.0
            if max_15day_saving <= 0:
                continue
            if max_15day_saving <= remaining_cut_needed:
                cut_min = cand["max_cut_min"]
            else:
                cut_min = int(math.ceil(remaining_cut_needed / (cand["saving_per_min_inr"] * 15.0)))
                cut_min = min(cut_min, cand["max_cut_min"])
            achieved_15d = round(cut_min * cand["saving_per_min_inr"] * 15.0, 2)
            remaining_cut_needed = max(0.0, remaining_cut_needed - achieved_15d)
            trim_plan.append(
                {
                    "appliance_id": cand["appliance_id"],
                    "name": cand["name"],
                    "type": cand["type"],
                    "cut_minutes_per_day": int(cut_min),
                    "original_duration_min": cand["duration_min"],
                    "saving_per_min_inr": cand["saving_per_min_inr"],
                    "saving_per_comfort_ratio": cand["saving_per_comfort_ratio"],
                    "fifteen_day_saving_inr": achieved_15d,
                }
            )

    total_15d_saved = round(sum(t["fifteen_day_saving_inr"] for t in trim_plan), 2)
    post_trim_30d = round(max(0.0, projected_30_day_spend - total_15d_saved), 2)

    return {
        "scenario": scenario_name,
        "monthly_budget_inr": round(budget, 2),
        "first_15_days_spend_inr": first_15_days_spend,
        "projected_30_day_spend_inr": projected_30_day_spend,
        "overrun_inr": overrun_inr,
        "over_budget": over_budget,
        "post_trim_projected_30_day_inr": post_trim_30d,
        "total_15day_trim_saving_inr": total_15d_saved,
        "unmet_overrun_inr": round(max(0.0, overrun_inr - total_15d_saved), 2),
        "critical_or_locked_untouched": True,
        "trim_plan": trim_plan,
        "ranked_candidates": candidates,
    }


def _c_factor(n: int) -> float:
    """Average path length of unsuccessful BST search in Isolation Forest (Liu et al., 2008)."""
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * (math.log(n - 1) + 0.5772156649) - (2.0 * (n - 1) / n)


def _build_iso_tree(
    X: np.ndarray,
    rng: np.random.Generator,
    depth: int,
    max_depth: int,
) -> dict[str, Any]:
    n, d = X.shape
    if depth >= max_depth or n <= 1:
        return {"leaf": True, "size": n}
    # Check if all rows are identical
    col_mins = np.min(X, axis=0)
    col_maxs = np.max(X, axis=0)
    valid_dims = np.flatnonzero(col_maxs > col_mins + 1e-12)
    if len(valid_dims) == 0:
        return {"leaf": True, "size": n}

    feat = int(rng.choice(valid_dims))
    split = float(rng.uniform(col_mins[feat], col_maxs[feat]))
    left_mask = X[:, feat] < split
    if not np.any(left_mask) or np.all(left_mask):
        return {"leaf": True, "size": n}

    return {
        "leaf": False,
        "feat": feat,
        "split": split,
        "left": _build_iso_tree(X[left_mask], rng, depth + 1, max_depth),
        "right": _build_iso_tree(X[~left_mask], rng, depth + 1, max_depth),
    }


def _tree_path_lengths(tree: dict[str, Any], X: np.ndarray, depth: int = 0) -> np.ndarray:
    if tree["leaf"]:
        return np.full(X.shape[0], float(depth) + _c_factor(tree["size"]), dtype=float)
    left_mask = X[:, tree["feat"]] < tree["split"]
    out = np.empty(X.shape[0], dtype=float)
    if np.any(left_mask):
        out[left_mask] = _tree_path_lengths(tree["left"], X[left_mask], depth + 1)
    if np.any(~left_mask):
        out[~left_mask] = _tree_path_lengths(tree["right"], X[~left_mask], depth + 1)
    return out


def run_isolation_forest_audit(
    bundle: DatasetBundle,
    tariff_tiers: list[dict[str, Any]],
    contamination: float = 0.0022,
    n_trees: int = 100,
    seed: int = 42,
) -> dict[str, Any]:
    """Pure-NumPy Isolation Forest on aggregate load & temperature (Windows App Control compatible)."""
    df = bundle.df.copy().sort_values("timestamp").reset_index(drop=True)
    ts = pd.to_datetime(df["timestamp"])
    load = df["load_kw"].to_numpy(dtype=float)
    temp = df["temperature_c"].to_numpy(dtype=float)
    hours = ts.dt.hour.to_numpy(dtype=int)

    # Expected baseline per hour of day (robust median) + local surrounding difference
    hourly_medians = np.array([float(np.median(load[hours == h])) for h in range(24)], dtype=float)
    expected_hourly = hourly_medians[hours]
    prev_1h = np.roll(load, 1)
    next_1h = np.roll(load, -1)
    prev_1h[0] = load[0]
    next_1h[-1] = load[-1]
    neighbor_avg = 0.5 * (prev_1h + next_1h)
    local_spike = load - neighbor_avg
    resid_hourly = load - expected_hourly

    # Temperature-adjusted residual using cooling degree hours (>24C)
    cdh = np.maximum(0.0, temp - 24.0)
    slope = float(np.polyfit(cdh, resid_hourly, 1)[0]) if np.std(cdh) > 1e-6 else 0.0
    temp_adj_resid = resid_hourly - slope * cdh

    # 24h prior/next symmetric difference (isolates single-hour excursions from multi-day weather)
    lag_24 = np.roll(load, 24)
    lead_24 = np.roll(load, -24)
    lag_24[:24] = load[:24]
    lead_24[-24:] = load[-24:]
    diff_24h = load - 0.5 * (lag_24 + lead_24)

    X = np.column_stack([local_spike, temp_adj_resid, diff_24h])
    # Standardize columns
    means = np.mean(X, axis=0)
    stds = np.maximum(np.std(X, axis=0), 1e-6)
    X_std = (X - means) / stds

    n_samples = len(X_std)
    psi = min(256, n_samples)
    max_depth = int(math.ceil(math.log2(max(psi, 2))))
    rng = np.random.default_rng(seed)

    path_sum = np.zeros(n_samples, dtype=float)
    for _ in range(n_trees):
        sub_idx = rng.choice(n_samples, size=psi, replace=False)
        tree = _build_iso_tree(X_std[sub_idx], rng, 0, max_depth)
        path_sum += _tree_path_lengths(tree, X_std)

    avg_path = path_sum / float(n_trees)
    c_psi = max(_c_factor(psi), 1e-6)
    scores = np.power(2.0, -avg_path / c_psi)

    # Flag top contamination fraction with positive excess above expected baseline
    threshold = float(np.quantile(scores, 1.0 - contamination))
    flagged_indices = np.flatnonzero((scores >= threshold) & (local_spike > 2.5))

    detected: list[dict[str, Any]] = []
    for idx in flagged_indices:
        h = int(hours[idx])
        rate, tier = get_tariff_rate_for_hour(h, tariff_tiers)
        expected_kw = round(float(neighbor_avg[idx]), 2)
        excess_kwh = round(max(0.0, float(load[idx] - expected_kw)), 2)
        est_cost = round(excess_kwh * rate, 2)
        detected.append(
            {
                "index": int(idx),
                "timestamp": ts.iloc[idx].strftime("%Y-%m-%d %H:%M"),
                "label": "Possible anomaly",
                "observed_kw": round(float(load[idx]), 2),
                "expected_kw": expected_kw,
                "excess_kwh": excess_kwh,
                "tariff_inr": rate,
                "tariff_tier": tier,
                "estimated_cost_inr": est_cost,
                "anomaly_score": round(float(scores[idx]), 3),
            }
        )

    detected.sort(key=lambda r: r["anomaly_score"], reverse=True)

    # Compare against injected anomalies when present (synthetic dataset has 14)
    injected_indices = {int(a["index"]) for a in bundle.injected_anomalies}
    detected_set = {d["index"] for d in detected}
    if injected_indices:
        found_count = len(injected_indices & detected_set)
        false_alarms = len(detected_set - injected_indices)
        recall_pct = round(found_count / len(injected_indices) * 100.0, 1)
    else:
        found_count = 0
        false_alarms = 0
        recall_pct = 0.0

    total_excess_kwh = round(sum(d["excess_kwh"] for d in detected), 2)
    total_excess_cost_inr = round(sum(d["estimated_cost_inr"] for d in detected), 2)

    return {
        "engine": "Pure-NumPy Isolation Forest (100 trees, ψ=256; aggregate load only, no appliance attribution)",
        "total_hours_scanned": int(n_samples),
        "possible_anomalies_count": len(detected),
        "total_excess_kwh": total_excess_kwh,
        "total_estimated_cost_inr": total_excess_cost_inr,
        "injected_total": len(injected_indices),
        "injected_found": found_count,
        "false_alarms": false_alarms,
        "recall_pct": recall_pct,
        "anomalies": detected[:25],
    }


def compute_energy_health_score(
    scheduler_payload: dict[str, Any],
    rebound_payload: dict[str, Any],
    grid_pv_payload: dict[str, Any],
    budget_payload: dict[str, Any],
    anomaly_payload: dict[str, Any],
    tariff_tiers: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute weighted 0–100 Energy Health Score with exact formula breakdown (Grades A+ through D)."""
    dqn_safe = scheduler_payload["trust_gate_dqn"]["safe_schedule"]
    baseline = scheduler_payload["baseline"]
    guard_case = rebound_payload["cases"]["rebound_guard"]
    pv_sum = grid_pv_payload["summary"]

    # 1. Peak behaviour (25 pts): rewards low community PAR & low household PAR
    comm_par = float(guard_case["community_par"])
    par_score = max(0.0, min(25.0, 25.0 * (1.0 - max(0.0, comm_par - 1.35) / 2.2)))

    # 2. Budget (20 pts): full 20 if under budget, penalized smoothly by overrun %
    budget = max(1.0, float(budget_payload["monthly_budget_inr"]))
    proj = float(budget_payload["projected_30_day_spend_inr"])
    over_ratio = max(0.0, (proj - budget) / budget)
    budget_score = max(0.0, min(20.0, 20.0 * (1.0 - over_ratio * 2.5)))

    # 3. Scheduling (20 pts): bill saving % + PAR improvement vs baseline
    bill_save_pct = max(0.0, (baseline["cost_inr"] - dqn_safe["cost_inr"]) / max(baseline["cost_inr"], 1e-6))
    par_imp_pct = max(0.0, (baseline["par"] - dqn_safe["par"]) / max(baseline["par"], 1e-6))
    sched_score = max(0.0, min(20.0, 10.0 + 35.0 * bill_save_pct + 18.0 * par_imp_pct))

    # 4. Standby / anomalies (15 pts): penalizes excess kWh from possible anomalies
    excess_kwh = float(anomaly_payload["total_excess_kwh"])
    anomaly_score = max(0.0, min(15.0, 15.0 * (1.0 - min(1.0, excess_kwh / 350.0))))

    # 5. Renewable use (10 pts): PV self-consumption %
    self_cons = float(pv_sum["self_consumption_pct"])
    renewable_score = max(0.0, min(10.0, (self_cons / 100.0) * 10.0))

    # 6. Cost efficiency (10 pts): effective weighted ₹/kWh vs max tariff tier
    total_kwh = max(1.0, sum(dqn_safe["hourly_load_kw"]))
    eff_rate = dqn_safe["cost_inr"] / total_kwh
    rates = [float(t["rate_inr"]) for t in tariff_tiers]
    min_rate, max_rate = min(rates), max(rates)
    rate_span = max(0.5, max_rate - min_rate)
    cost_eff_score = max(0.0, min(10.0, 10.0 * (1.0 - (eff_rate - min_rate) / rate_span)))

    total_score = round(
        par_score + budget_score + sched_score + anomaly_score + renewable_score + cost_eff_score,
        1,
    )
    total_score = max(0.0, min(100.0, total_score))

    if total_score >= 90.0:
        grade = "A+"
    elif total_score >= 80.0:
        grade = "A"
    elif total_score >= 70.0:
        grade = "B"
    elif total_score >= 60.0:
        grade = "C"
    else:
        grade = "D"

    components = [
        {
            "id": "peak",
            "label": "Peak Behaviour",
            "weight": 25,
            "score": round(par_score, 1),
            "metric": f"Community PAR {comm_par:.2f} (Rebound Guard)",
        },
        {
            "id": "budget",
            "label": "Budget Adherence",
            "weight": 20,
            "score": round(budget_score, 1),
            "metric": f"Projected ₹{proj:,.0f} vs ₹{budget:,.0f} budget",
        },
        {
            "id": "scheduling",
            "label": "Smart Scheduling",
            "weight": 20,
            "score": round(sched_score, 1),
            "metric": f"Bill -{bill_save_pct * 100:.1f}% · PAR -{par_imp_pct * 100:.1f}%",
        },
        {
            "id": "anomalies",
            "label": "Standby & Anomalies",
            "weight": 15,
            "score": round(anomaly_score, 1),
            "metric": f"{anomaly_payload['possible_anomalies_count']} possible anomalies ({excess_kwh:.1f} kWh)",
        },
        {
            "id": "renewable",
            "label": "Renewable Use",
            "weight": 10,
            "score": round(renewable_score, 1),
            "metric": f"PV self-consumption {self_cons:.1f}%",
        },
        {
            "id": "cost_eff",
            "label": "Cost Efficiency",
            "weight": 10,
            "score": round(cost_eff_score, 1),
            "metric": f"Effective rate ₹{eff_rate:.2f}/kWh",
        },
    ]

    return {
        "total_score": total_score,
        "grade": grade,
        "formula": "Health (0–100) = Peak Behaviour (25) + Budget (20) + Scheduling (20) + Standby/Anomalies (15) + Renewable Use (10) + Cost Efficiency (10)",
        "grade_scale": "A+ ≥ 90 · A ≥ 80 · B ≥ 70 · C ≥ 60 · D < 60",
        "components": components,
    }
