"""Stage 4 (Layer 4): EV Fleet Grid Governance (10–100 EVs) & PV-Battery Simulation (40% Reserve Guard)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from backend.scheduler_service import build_hourly_tariff_array

# Documented radial distribution feeder constants (415 V 3-phase secondary feeder)
FEEDER_CONSTANTS = {
    "nominal_voltage_v": 415.0,
    "resistance_ohm": 0.048,
    "reactance_ohm": 0.032,
    "power_factor": 0.95,
    "transformer_kva": 150.0,
    "voltage_target_pct": 2.8,
    "voltage_outer_limit_pct": 5.0,
    "freq_target_hz": 0.04,
}

BATTERY_MIN_SOC_PCT = 40.0
BATTERY_MAX_SOC_PCT = 95.0
PV_FEED_IN_CREDIT_INR = 2.50  # Illustrative net-metering export credit (INR/kWh)


def _feeder_metrics(
    hourly_kw: np.ndarray,
    nominal_base_peak_kw: float,
) -> dict[str, Any]:
    """Compute simplified feeder voltage drop ΔV% = (P*R + Q*X)/V^2 * 100, transformer loading, and illustrative Δf."""
    v = FEEDER_CONSTANTS["nominal_voltage_v"]
    r = FEEDER_CONSTANTS["resistance_ohm"]
    x = FEEDER_CONSTANTS["reactance_ohm"]
    pf = FEEDER_CONSTANTS["power_factor"]
    tan_phi = math.tan(math.acos(pf))
    tx_kva = FEEDER_CONSTANTS["transformer_kva"]

    p_watts = hourly_kw * 1000.0
    q_vars = p_watts * tan_phi
    dv_pct_arr = ((p_watts * r + q_vars * x) / (v ** 2)) * 100.0
    s_kva_arr = hourly_kw / pf
    tx_loading_arr = (s_kva_arr / tx_kva) * 100.0

    peak_kw = float(np.max(hourly_kw))
    peak_hour = int(np.argmax(hourly_kw))
    max_dv = float(np.max(dv_pct_arr))
    max_tx_pct = float(np.max(tx_loading_arr))

    # Illustrative local frequency deviation index (scaled around +/-0.04 Hz target; NOT whole-grid inertia)
    overload_ratio = max(0.0, (peak_kw - max(nominal_base_peak_kw * 1.6, 45.0)) / max(tx_kva * 0.95, 1.0))
    freq_dev_hz = round(-min(0.12, 0.02 + 0.055 * overload_ratio), 4)

    return {
        "hourly_dv_pct": [round(float(val), 2) for val in dv_pct_arr],
        "peak_kw": round(peak_kw, 2),
        "peak_hour": f"{peak_hour:02d}:00",
        "max_voltage_drop_pct": round(max_dv, 2),
        "within_target_2_8_pct": max_dv <= FEEDER_CONSTANTS["voltage_target_pct"],
        "within_outer_5_0_pct": max_dv <= FEEDER_CONSTANTS["voltage_outer_limit_pct"],
        "max_transformer_loading_pct": round(max_tx_pct, 1),
        "illustrative_freq_dev_hz": freq_dev_hz,
        "within_freq_target": abs(freq_dev_hz) <= FEEDER_CONSTANTS["freq_target_hz"],
    }


def simulate_ev_fleet(
    num_evs: int,
    scenario_name: str,
    tariff_tiers: list[dict[str, Any]],
    community_forecast_kw: list[float] | np.ndarray,
    seed: int = 42,
) -> dict[str, Any]:
    """Simulate 10–100 EVs under Uncoordinated, Coordinated, and Priority charging modes."""
    n_evs = max(10, min(100, int(num_evs)))
    rng = np.random.default_rng(seed)
    tariff_arr = build_hourly_tariff_array(tariff_tiers)

    base_arr = np.asarray(community_forecast_kw, dtype=float)
    if len(base_arr) != 24:
        base_arr = np.full(24, 18.0, dtype=float)
    base_peak = float(np.max(base_arr))

    charger_kw = 3.3
    charge_hours = 4 if scenario_name == "EV Charging Rush" else 3

    # Generate heterogeneous arrival hours (evening commute 17:00-21:00) & priority flags
    arrivals = rng.choice([17, 18, 19, 20, 21], size=n_evs, p=[0.15, 0.30, 0.30, 0.15, 0.10])
    is_priority = rng.random(n_evs) < 0.25

    uncoord_ev = np.zeros(24, dtype=float)
    coord_ev = np.zeros(24, dtype=float)
    priority_ev = np.zeros(24, dtype=float)

    # 1) Uncoordinated: plug in immediately on arrival
    for arr_h in arrivals:
        for k in range(charge_hours):
            uncoord_ev[(int(arr_h) + k) % 24] += charger_kw

    # 2) Coordinated: valley-filling across low-tariff & low-base hours (respecting 18:00-07:00 overnight window)
    candidate_hours = [18, 19, 20, 21, 22, 23, 0, 1, 2, 3, 4, 5, 6]
    running_total = base_arr.copy()
    for _ in range(n_evs):
        # Pick contiguous `charge_hours` block inside overnight window minimizing tariff + peak stress
        best_score = float("inf")
        best_block: list[int] = [22, 23, 0][:charge_hours]
        for idx in range(len(candidate_hours) - charge_hours + 1):
            block = candidate_hours[idx : idx + charge_hours]
            bill = sum(charger_kw * tariff_arr[h] for h in block)
            peak_after = max(float(running_total[h] + charger_kw) for h in block)
            sum_sq = sum(((running_total[h] + charger_kw) / 50.0) ** 2 for h in block)
            score = bill + 1.8 * peak_after + 0.9 * sum_sq
            if score < best_score:
                best_score = score
                best_block = block
        for h in best_block:
            coord_ev[h] += charger_kw
            running_total[h] += charger_kw

    # 3) Priority: priority EVs charge immediately upon arrival; non-priority fill remaining overnight valleys
    prio_running = base_arr.copy()
    for idx in range(n_evs):
        if is_priority[idx]:
            arr_h = int(arrivals[idx])
            for k in range(charge_hours):
                h = (arr_h + k) % 24
                priority_ev[h] += charger_kw
                prio_running[h] += charger_kw
    for idx in range(n_evs):
        if not is_priority[idx]:
            best_score = float("inf")
            best_block = [22, 23, 0][:charge_hours]
            for j in range(len(candidate_hours) - charge_hours + 1):
                block = candidate_hours[j : j + charge_hours]
                bill = sum(charger_kw * tariff_arr[h] for h in block)
                peak_after = max(float(prio_running[h] + charger_kw) for h in block)
                sum_sq = sum(((prio_running[h] + charger_kw) / 50.0) ** 2 for h in block)
                score = bill + 1.8 * peak_after + 0.9 * sum_sq
                if score < best_score:
                    best_score = score
                    best_block = block
            for h in best_block:
                priority_ev[h] += charger_kw
                prio_running[h] += charger_kw

    tot_uncoord = base_arr + uncoord_ev
    tot_coord = base_arr + coord_ev
    tot_priority = base_arr + priority_ev

    m_uncoord = _feeder_metrics(tot_uncoord, base_peak)
    m_coord = _feeder_metrics(tot_coord, base_peak)
    m_priority = _feeder_metrics(tot_priority, base_peak)

    chart_24h = [
        {
            "hour_label": f"{h:02d}:00",
            "base_kw": round(float(base_arr[h]), 2),
            "uncoordinated_kw": round(float(tot_uncoord[h]), 2),
            "coordinated_kw": round(float(tot_coord[h]), 2),
            "priority_kw": round(float(tot_priority[h]), 2),
            "uncoord_dv_pct": m_uncoord["hourly_dv_pct"][h],
            "coord_dv_pct": m_coord["hourly_dv_pct"][h],
            "priority_dv_pct": m_priority["hourly_dv_pct"][h],
        }
        for h in range(24)
    ]

    return {
        "num_evs": n_evs,
        "priority_ev_count": int(np.sum(is_priority)),
        "charger_kw": charger_kw,
        "charge_hours_per_ev": charge_hours,
        "constants": FEEDER_CONSTANTS,
        "formula_note": "Simplified radial feeder ΔV% = (P·R + Q·X) / V² × 100 with documented feeder constants (V=415V, R=0.048Ω, X=0.032Ω, pf=0.95).",
        "frequency_disclaimer": "Illustrative frequency deviation index only — real system frequency depends on the entire interconnected grid (Synopsis target: ±0.04 Hz).",
        "modes": {
            "uncoordinated": m_uncoord,
            "coordinated": m_coord,
            "priority": m_priority,
        },
        "chart_24h": chart_24h,
    }


def simulate_pv_battery(
    scenario_name: str,
    tariff_tiers: list[dict[str, Any]],
    household_hourly_kw: list[float] | np.ndarray,
    pv_kwp: float = 4.8,
    battery_kwh: float = 10.2,
    round_trip_eff: float = 0.90,
    system_cost_inr: float = 320000.0,
    battery_cost_inr: float = 120000.0,
) -> dict[str, Any]:
    """Hourly PV + BESS simulation enforcing 40% SoC floor and tariff-saving vs degradation check."""
    pv_kwp = max(0.0, min(25.0, float(pv_kwp)))
    battery_kwh = max(1.0, min(50.0, float(battery_kwh)))
    eff = max(0.60, min(0.99, float(round_trip_eff)))
    chg_eff = math.sqrt(eff)
    dis_eff = math.sqrt(eff)
    sys_cost = max(10000.0, float(system_cost_inr))
    bat_cost = max(5000.0, float(battery_cost_inr))

    tariff_arr = build_hourly_tariff_array(tariff_tiers)
    load_arr = np.asarray(household_hourly_kw, dtype=float)
    if len(load_arr) != 24:
        load_arr = np.full(24, 1.5, dtype=float)

    # Bengaluru clear-sky hourly solar irradiance profile (06:00 to 18:00, peaking around 12:30)
    hours = np.arange(24, dtype=float)
    solar_shape = np.maximum(0.0, np.sin(np.pi * (hours - 6.0) / 12.0))
    solar_shape[(hours < 6) | (hours > 18)] = 0.0
    irradiance_factor = 0.86 if scenario_name == "Heatwave" else 0.78
    pv_gen = np.round(pv_kwp * irradiance_factor * (solar_shape ** 1.15), 3)

    # Estimated battery degradation cost per kWh discharged (60% usable DoD due to 40% reserve floor, 3,500 cycles)
    usable_fraction = (BATTERY_MAX_SOC_PCT - BATTERY_MIN_SOC_PCT) / 100.0
    rated_cycles = 3500.0
    degradation_cost_inr = round(bat_cost / max(rated_cycles * battery_kwh * usable_fraction, 1.0), 2)

    min_soc_kwh = (BATTERY_MIN_SOC_PCT / 100.0) * battery_kwh
    max_soc_kwh = (BATTERY_MAX_SOC_PCT / 100.0) * battery_kwh
    soc_kwh = 0.60 * battery_kwh  # Start day at 60% SoC

    hourly_rows: list[dict[str, Any]] = []
    total_pv_kwh = 0.0
    total_pv_used_direct = 0.0
    total_pv_charged = 0.0
    total_export_kwh = 0.0
    total_import_kwh = 0.0
    total_discharge_kwh = 0.0
    baseline_grid_bill = 0.0
    net_grid_bill = 0.0
    min_soc_seen_pct = 100.0

    for h in range(24):
        load_h = float(load_arr[h])
        pv_h = float(pv_gen[h])
        rate = float(tariff_arr[h])
        baseline_grid_bill += load_h * rate
        total_pv_kwh += pv_h

        direct_pv = min(load_h, pv_h)
        total_pv_used_direct += direct_pv
        surplus_pv = max(0.0, pv_h - direct_pv)
        deficit_load = max(0.0, load_h - direct_pv)

        charged_kwh = 0.0
        discharged_kwh = 0.0
        export_kwh = 0.0
        import_kwh = 0.0

        # Charge battery from surplus PV
        if surplus_pv > 0.0:
            room_kwh = max(0.0, max_soc_kwh - soc_kwh)
            max_pv_absorb = room_kwh / chg_eff
            pv_to_bat = min(surplus_pv, max_pv_absorb)
            charged_kwh = pv_to_bat * chg_eff
            soc_kwh += charged_kwh
            total_pv_charged += pv_to_bat
            export_kwh = max(0.0, surplus_pv - pv_to_bat)
            total_export_kwh += export_kwh

        # Arbitrage / degradation check: tariff saving per kWh vs estimated degradation cost
        tariff_saving_per_kwh = round(rate - PV_FEED_IN_CREDIT_INR, 2)
        discharge_economical = tariff_saving_per_kwh > degradation_cost_inr

        if deficit_load > 0.0 and discharge_economical and soc_kwh > min_soc_kwh:
            avail_above_floor = max(0.0, soc_kwh - min_soc_kwh)
            max_deliverable = avail_above_floor * dis_eff
            delivered = min(deficit_load, max_deliverable)
            discharged_kwh = delivered
            soc_kwh -= delivered / dis_eff
            # Numerical safety clamp guaranteeing hard 40% floor
            soc_kwh = max(min_soc_kwh, soc_kwh)
            total_discharge_kwh += delivered
            import_kwh = max(0.0, deficit_load - delivered)
        else:
            import_kwh = deficit_load

        total_import_kwh += import_kwh
        net_grid_bill += import_kwh * rate - export_kwh * PV_FEED_IN_CREDIT_INR

        soc_pct = round((soc_kwh / battery_kwh) * 100.0, 1)
        min_soc_seen_pct = min(min_soc_seen_pct, soc_pct)

        hourly_rows.append(
            {
                "hour_label": f"{h:02d}:00",
                "load_kw": round(load_h, 3),
                "pv_kw": round(pv_h, 3),
                "soc_pct": soc_pct,
                "reserve_floor_pct": BATTERY_MIN_SOC_PCT,
                "charged_kwh": round(charged_kwh, 3),
                "discharged_kwh": round(discharged_kwh, 3),
                "grid_import_kwh": round(import_kwh, 3),
                "grid_export_kwh": round(export_kwh, 3),
                "tariff_inr": rate,
                "tariff_saving_per_kwh": tariff_saving_per_kwh,
                "discharge_allowed": bool(discharge_economical),
            }
        )

    self_consumed_pv = total_pv_used_direct + total_pv_charged
    self_consumption_pct = round((self_consumed_pv / max(total_pv_kwh, 1e-6)) * 100.0, 1) if total_pv_kwh > 0 else 0.0
    daily_saving_inr = round(baseline_grid_bill - net_grid_bill, 2)
    annual_saving_inr = max(1.0, daily_saving_inr * 365.0)
    simple_payback_years = round(sys_cost / annual_saving_inr, 1) if daily_saving_inr > 0 else 99.9

    return {
        "inputs": {
            "pv_kwp": pv_kwp,
            "battery_kwh": battery_kwh,
            "round_trip_eff": eff,
            "system_cost_inr": round(sys_cost, 0),
            "battery_cost_inr": round(bat_cost, 0),
        },
        "reserve_floor_pct": BATTERY_MIN_SOC_PCT,
        "min_soc_seen_pct": round(min_soc_seen_pct, 1),
        "reserve_guard_respected": min_soc_seen_pct >= BATTERY_MIN_SOC_PCT,
        "degradation_estimate": {
            "estimated_cost_inr_per_kwh": degradation_cost_inr,
            "feed_in_credit_inr_per_kwh": PV_FEED_IN_CREDIT_INR,
            "formula": f"₹{bat_cost:,.0f} / ({int(rated_cycles)} cycles × {battery_kwh} kWh × {int(usable_fraction*100)}% DoD) = ₹{degradation_cost_inr:.2f}/kWh (estimate)",
            "rule": "BESS discharges only when (ToD Tariff − Export Credit) > Estimated Degradation Cost AND SoC > 40%.",
            "discharge_allowed_hours": [r["hour_label"] for r in hourly_rows if r["discharge_allowed"]],
        },
        "summary": {
            "total_pv_kwh": round(total_pv_kwh, 2),
            "self_consumption_pct": min(100.0, self_consumption_pct),
            "grid_import_kwh": round(total_import_kwh, 2),
            "grid_export_kwh": round(total_export_kwh, 2),
            "battery_discharged_kwh": round(total_discharge_kwh, 2),
            "baseline_bill_inr": round(baseline_grid_bill, 2),
            "net_bill_inr": round(net_grid_bill, 2),
            "daily_saving_inr": daily_saving_inr,
            "simple_payback_years": simple_payback_years,
        },
        "hourly": hourly_rows,
    }
