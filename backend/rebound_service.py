"""Stage 3: 50-Household Community Rebound Guard Simulation.

Demonstrates how uncoordinated bill-only optimization causes a secondary rebound peak
when all households shift flexible appliances into the cheapest ToD hours, and prevents
it via sequential aggregate-only coordination with a peak-addition penalty while
respecting every household's locks and allowed windows/deadlines.
"""

from __future__ import annotations

import copy
from typing import Any

import numpy as np

from backend.scheduler_service import (
    DEFAULT_APPLIANCES,
    build_hourly_tariff_array,
    compute_shift_hours,
    get_active_hours,
    get_feasible_starts,
)

NUM_HOUSEHOLDS = 50


def _generate_50_households(
    scenario_name: str,
    seed: int = 42,
) -> list[dict[str, Any]]:
    """Deterministically generate 50 diverse households with locks, deadlines, and scenario stress."""
    rng = np.random.default_rng(seed)
    households: list[dict[str, Any]] = []

    ev_prob = 0.80 if scenario_name == "EV Charging Rush" else 0.56
    ac_scale = 1.35 if scenario_name == "Heatwave" else 1.0
    base_adder = 0.12 if scenario_name == "Budget Overrun" else 0.0

    for idx in range(NUM_HOUSEHOLDS):
        base_kw = round(float(rng.uniform(0.35, 0.55)) + base_adder, 3)
        apps: list[dict[str, Any]] = []

        for template in DEFAULT_APPLIANCES:
            aid = template["id"]

            # Heterogeneous EV ownership across the 50 homes
            if aid == "ev_charger" and rng.random() > ev_prob:
                continue
            # Medical device present in ~30% of households
            if aid == "medical_device" and rng.random() > 0.30:
                continue

            app = copy.deepcopy(template)

            if app["type"] == "Critical":
                app["power_kw"] = round(float(app["power_kw"]) * float(rng.uniform(0.90, 1.15)), 3)
                app["locked"] = True
                apps.append(app)
                continue

            # Slight diversity in power rating, usual start time, and allowed deadlines
            pwr_jitter = float(rng.uniform(0.88, 1.14))
            if aid == "ac":
                pwr_jitter *= ac_scale
            app["power_kw"] = round(float(app["power_kw"]) * pwr_jitter, 2)

            if aid == "ev_charger" and scenario_name == "EV Charging Rush":
                app["duration_h"] = min(5, int(app["duration_h"]) + int(rng.choice([1, 2])))

            # Slightly vary usual_start and allowed windows within realistic bounds
            if aid == "washing_machine":
                app["window_start"] = int(rng.choice([7, 8, 9]))
                app["window_end"] = int(rng.choice([22, 23, 24]))
                app["usual_start"] = int(rng.choice([18, 19, 20]))
            elif aid == "dishwasher":
                app["window_start"] = int(rng.choice([12, 13, 14]))
                app["window_end"] = 24
                app["usual_start"] = int(rng.choice([19, 20, 21]))
            elif aid == "water_heater":
                app["window_start"] = int(rng.choice([5, 6]))
                app["window_end"] = int(rng.choice([20, 21, 22]))
                app["usual_start"] = int(rng.choice([18, 19, 20]))
            elif aid == "ac":
                app["window_start"] = int(rng.choice([17, 18]))
                app["window_end"] = int(rng.choice([21, 22]))
                app["usual_start"] = int(rng.choice([18, 19]))
            elif aid == "ev_charger":
                app["window_start"] = int(rng.choice([18, 19]))
                app["window_end"] = int(rng.choice([6, 7, 8]))
                app["usual_start"] = int(rng.choice([18, 19, 20]))

            # Lock ~20% of flexible appliances to verify per-home lock respect
            if rng.random() < 0.18:
                app["locked"] = True

            # Ensure usual_start is feasible inside the household's window
            feasible = get_feasible_starts(app)
            if app["usual_start"] not in feasible:
                app["usual_start"] = feasible[len(feasible) // 2]

            apps.append(app)

        households.append(
            {
                "household_id": f"H{idx + 1:02d}",
                "base_kw": base_kw,
                "appliances": apps,
            }
        )

    return households


def _household_fixed_and_flex(home: dict[str, Any]) -> tuple[np.ndarray, list[dict[str, Any]], list[list[int]], list[np.ndarray]]:
    """Separate fixed/locked load from movable appliances for a single household."""
    fixed = np.full(24, float(home["base_kw"]), dtype=float)
    flex_apps: list[dict[str, Any]] = []
    flex_starts: list[list[int]] = []
    flex_profiles: list[np.ndarray] = []

    for app in home["appliances"]:
        feasible = get_feasible_starts(app)
        if len(feasible) <= 1 or app["type"] == "Critical" or app.get("locked", False):
            s = int(app["usual_start"]) % 24
            for h in get_active_hours(s, int(app["duration_h"])):
                fixed[h] += float(app["power_kw"])
        else:
            profs = np.zeros((len(feasible), 24), dtype=float)
            for k, s in enumerate(feasible):
                for h in get_active_hours(s, int(app["duration_h"])):
                    profs[k, h] += float(app["power_kw"])
            flex_apps.append(app)
            flex_starts.append(feasible)
            flex_profiles.append(profs)

    return fixed, flex_apps, flex_starts, flex_profiles


def _optimize_home_selfish(
    home: dict[str, Any],
    tariff_arr: np.ndarray,
) -> tuple[np.ndarray, dict[str, int]]:
    """Case (b): Each home minimizes ONLY its own electricity bill (with tiny comfort tie-break)."""
    fixed, flex_apps, flex_starts, flex_profiles = _household_fixed_and_flex(home)
    starts = {a["id"]: int(a["usual_start"]) % 24 for a in home["appliances"]}
    load = fixed.copy()

    for app, starts_list, profs in zip(flex_apps, flex_starts, flex_profiles):
        costs = profs @ tariff_arr
        # Tiny comfort tie-break (0.01 INR/hr) among equal-tariff hours so usual start wins ties
        ties = np.array([0.01 * compute_shift_hours(s, app["usual_start"]) for s in starts_list], dtype=float)
        best_idx = int(np.argmin(costs + ties))
        chosen_s = int(starts_list[best_idx])
        starts[app["id"]] = chosen_s
        load += profs[best_idx]

    return load, starts


def _optimize_home_rebound_guard(
    home: dict[str, Any],
    planned_total: np.ndarray,
    tariff_arr: np.ndarray,
    transformer_capacity_kw: float,
    peak_penalty_weight: float,
) -> tuple[np.ndarray, dict[str, int]]:
    """Case (c): Sequential Rebound Guard seeing ONLY aggregate planned_total with peak-addition penalty."""
    fixed, flex_apps, flex_starts, flex_profiles = _household_fixed_and_flex(home)
    starts = {a["id"]: int(a["usual_start"]) % 24 for a in home["appliances"]}

    # Initialize flexible appliances at their usual starts, then run 2 passes of coordinate descent
    chosen_indices = [starts_list.index(int(app["usual_start"]) % 24) if int(app["usual_start"]) % 24 in starts_list else 0
                      for app, starts_list in zip(flex_apps, flex_starts)]
    cur_flex_load = np.zeros(24, dtype=float)
    for k, profs in enumerate(flex_profiles):
        cur_flex_load += profs[chosen_indices[k]]

    cap = max(float(transformer_capacity_kw), 1.0)
    current_agg_peak = float(np.max(planned_total))

    if flex_apps:
        for _ in range(2):
            for k, (app, starts_list, profs) in enumerate(zip(flex_apps, flex_starts, flex_profiles)):
                load_without_k = fixed + cur_flex_load - profs[chosen_indices[k]]
                # Candidate 24h community aggregate profiles for all feasible starts of appliance k
                # shape: (n_starts, 24)
                cand_home = load_without_k[None, :] + profs
                cand_agg = planned_total[None, :] + cand_home

                # Own bill in INR
                home_bills = cand_home @ tariff_arr
                # Peak-addition penalty: penalizes raising community peak + squared load concentration + cap excess
                cand_peaks = np.max(cand_agg, axis=1)
                added_peak = np.maximum(0.0, cand_peaks - current_agg_peak)
                cap_excess = np.sum(np.maximum(0.0, cand_agg - cap) ** 2, axis=1)
                load_sq = np.sum((cand_agg / cap) ** 2, axis=1)
                comfort_pen = np.array([0.05 * compute_shift_hours(s, app["usual_start"]) for s in starts_list], dtype=float)

                scores = (
                    home_bills
                    + peak_penalty_weight * (2.5 * added_peak + 1.2 * load_sq + 0.8 * cap_excess)
                    + comfort_pen
                )
                best_idx = int(np.argmin(scores))
                chosen_indices[k] = best_idx
                cur_flex_load = (cur_flex_load - profs[chosen_indices[k]]) if False else (load_without_k - fixed + profs[best_idx])

    final_home_load = fixed + cur_flex_load
    for k, app in enumerate(flex_apps):
        starts[app["id"]] = int(flex_starts[k][chosen_indices[k]])

    return final_home_load, starts


def _verify_constraints(
    households: list[dict[str, Any]],
    all_starts: list[dict[str, int]],
) -> tuple[int, int, int, int]:
    """Verify locks and allowed deadlines across all 50 households."""
    locks_checked = 0
    locks_violated = 0
    windows_checked = 0
    windows_violated = 0

    for home, starts in zip(households, all_starts):
        for app in home["appliances"]:
            aid = app["id"]
            s = int(starts[aid])
            usual = int(app["usual_start"]) % 24
            feasible = get_feasible_starts(app)
            if app["type"] == "Critical" or app.get("locked", False):
                locks_checked += 1
                if s != usual:
                    locks_violated += 1
            windows_checked += 1
            if s not in feasible:
                windows_violated += 1

    return locks_checked, locks_violated, windows_checked, windows_violated


def _summarize_case(
    name: str,
    hourly_total: np.ndarray,
    home_bills: list[float],
    transformer_capacity_kw: float,
    households: list[dict[str, Any]],
    all_starts: list[dict[str, int]],
) -> dict[str, Any]:
    peak_kw = float(np.max(hourly_total))
    peak_hour = int(np.argmax(hourly_total))
    avg_kw = float(np.mean(hourly_total))
    par = peak_kw / max(avg_kw, 1e-6)
    hours_above = int(np.sum(hourly_total > transformer_capacity_kw))
    avg_bill = float(np.mean(home_bills))
    total_bill = float(np.sum(home_bills))

    locks_checked, locks_violated, windows_checked, windows_violated = _verify_constraints(households, all_starts)

    return {
        "name": name,
        "hourly_kw": [round(float(v), 2) for v in hourly_total],
        "community_peak_kw": round(peak_kw, 2),
        "peak_hour": f"{peak_hour:02d}:00",
        "community_avg_kw": round(avg_kw, 2),
        "community_par": round(par, 3),
        "hours_above_capacity": hours_above,
        "avg_bill_inr": round(avg_bill, 2),
        "total_community_bill_inr": round(total_bill, 2),
        "locks_checked": locks_checked,
        "locks_violated": locks_violated,
        "windows_checked": windows_checked,
        "windows_violated": windows_violated,
    }


def compute_default_transformer_capacity(tariff_tiers: list[dict[str, Any]]) -> float:
    """Derive transformer capacity from Normal Day 50-home unoptimized simulation (85% of baseline peak)."""
    normal_homes = _generate_50_households("Normal Day", seed=42)
    total = np.zeros(24, dtype=float)
    for home in normal_homes:
        load = np.full(24, float(home["base_kw"]), dtype=float)
        for app in home["appliances"]:
            for h in get_active_hours(int(app["usual_start"]), int(app["duration_h"])):
                load[h] += float(app["power_kw"])
        total += load
    normal_peak = float(np.max(total))
    return round(normal_peak * 0.85, 1)


def run_community_rebound_guard(
    scenario_name: str,
    tariff_tiers: list[dict[str, Any]],
    peak_penalty_weight: float = 12.0,
    transformer_capacity_kw: float | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Run 50-household simulation comparing Unoptimized, Selfish Bill-Only, and Rebound Guard."""
    tariff_arr = build_hourly_tariff_array(tariff_tiers)
    households = _generate_50_households(scenario_name, seed=seed)

    derived_cap = compute_default_transformer_capacity(tariff_tiers)
    tx_cap = round(float(transformer_capacity_kw), 1) if transformer_capacity_kw is not None else derived_cap

    # (a) Unoptimized baseline (all homes run at usual_start)
    base_total = np.zeros(24, dtype=float)
    base_bills: list[float] = []
    base_starts: list[dict[str, int]] = []
    for home in households:
        load = np.full(24, float(home["base_kw"]), dtype=float)
        starts = {}
        for app in home["appliances"]:
            s = int(app["usual_start"]) % 24
            starts[app["id"]] = s
            for h in get_active_hours(s, int(app["duration_h"])):
                load[h] += float(app["power_kw"])
        base_total += load
        base_bills.append(float(np.sum(load * tariff_arr)))
        base_starts.append(starts)

    # (b) Uncoordinated selfish bill-only optimization
    selfish_total = np.zeros(24, dtype=float)
    selfish_bills: list[float] = []
    selfish_starts: list[dict[str, int]] = []
    for home in households:
        h_load, h_starts = _optimize_home_selfish(home, tariff_arr)
        selfish_total += h_load
        selfish_bills.append(float(np.sum(h_load * tariff_arr)))
        selfish_starts.append(h_starts)

    # (c) Community Rebound Guard (sequential, aggregate-only visibility)
    guard_total = np.zeros(24, dtype=float)
    guard_bills: list[float] = []
    guard_starts: list[dict[str, int]] = []
    for home in households:
        h_load, h_starts = _optimize_home_rebound_guard(
            home=home,
            planned_total=guard_total,
            tariff_arr=tariff_arr,
            transformer_capacity_kw=tx_cap,
            peak_penalty_weight=float(peak_penalty_weight),
        )
        guard_total += h_load
        guard_bills.append(float(np.sum(h_load * tariff_arr)))
        guard_starts.append(h_starts)

    case_a = _summarize_case("No Optimization", base_total, base_bills, tx_cap, households, base_starts)
    case_b = _summarize_case("Selfish Bill-Only", selfish_total, selfish_bills, tx_cap, households, selfish_starts)
    case_c = _summarize_case("Rebound Guard", guard_total, guard_bills, tx_cap, households, guard_starts)

    chart_24h = [
        {
            "hour_label": f"{h:02d}:00",
            "unoptimized_kw": case_a["hourly_kw"][h],
            "selfish_kw": case_b["hourly_kw"][h],
            "rebound_guard_kw": case_c["hourly_kw"][h],
            "transformer_capacity_kw": tx_cap,
            "tariff_inr": float(tariff_arr[h]),
        }
        for h in range(24)
    ]

    extra_cost_per_home = round(case_c["avg_bill_inr"] - case_b["avg_bill_inr"], 2)
    savings_vs_base_per_home = round(case_a["avg_bill_inr"] - case_c["avg_bill_inr"], 2)
    peak_drop_vs_selfish_pct = round(
        (case_b["community_peak_kw"] - case_c["community_peak_kw"]) / max(case_b["community_peak_kw"], 1e-6) * 100.0,
        1,
    )
    peak_drop_vs_base_pct = round(
        (case_a["community_peak_kw"] - case_c["community_peak_kw"]) / max(case_a["community_peak_kw"], 1e-6) * 100.0,
        1,
    )
    rebound_occurred = case_b["community_peak_kw"] > case_a["community_peak_kw"]

    return {
        "scenario": scenario_name,
        "num_households": NUM_HOUSEHOLDS,
        "transformer_capacity_kw": tx_cap,
        "derived_default_capacity_kw": derived_cap,
        "capacity_assumption_note": (
            f"Assumed community transformer rating: {tx_cap:.1f} kW "
            f"(default {derived_cap:.1f} kW = 85% of Normal Day 50-home unoptimized peak; "
            "represents an undersized secondary distribution transformer)."
        ),
        "peak_penalty_weight": float(peak_penalty_weight),
        "privacy_model": "Sequential scheduling — each home sees ONLY the aggregate 24h total load already planned (never neighbor appliances or schedules).",
        "rebound_occurred_in_selfish": rebound_occurred,
        "cases": {
            "unoptimized": case_a,
            "selfish": case_b,
            "rebound_guard": case_c,
        },
        "comparison": {
            "extra_cost_vs_selfish_inr": extra_cost_per_home,
            "savings_vs_unoptimized_inr": savings_vs_base_per_home,
            "peak_reduction_vs_selfish_pct": peak_drop_vs_selfish_pct,
            "peak_reduction_vs_unoptimized_pct": peak_drop_vs_base_pct,
            "all_locks_and_deadlines_respected": (
                case_c["locks_violated"] == 0 and case_c["windows_violated"] == 0
            ),
        },
        "chart_24h": chart_24h,
    }
