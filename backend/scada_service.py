"""Stage 4 (Layer 2): SCADA 2x2 Digital Twin — Commercial Chiller & AC Factorial DoE, SciPy ANOVA & Relay Interlocks."""

from __future__ import annotations

import time
from datetime import datetime
from typing import Any

import numpy as np
from scipy import stats

DEFAULT_MIN_DWELL_SECONDS = 300.0  # 5-minute physical compressor dwell time
DEFAULT_MAX_SWITCHES_PER_HOUR = 6


def run_2x2_factorial_anova(
    scenario_name: str,
    n_replicates: int = 5,
    seed: int = 42,
) -> dict[str, Any]:
    """Simulate a 2x2 commercial building experiment (Chiller ON/OFF x AC ON/OFF) and compute SciPy two-way ANOVA."""
    rng = np.random.default_rng(seed)

    # Scenario thermal stress modifier (ambient cooling load)
    ambient_adder = {
        "Normal Day": 0.0,
        "Heatwave": 14.5,
        "EV Charging Rush": 2.0,
        "Budget Overrun": 5.0,
    }.get(scenario_name, 0.0)

    # Commercial building base + factor effects (kW)
    # Factor A = Chiller (OFF/ON), Factor B = AC (OFF/ON)
    base_kw = 18.0 + 0.25 * ambient_adder
    chiller_effect = 42.0 + 0.55 * ambient_adder
    ac_effect = 16.5 + 0.35 * ambient_adder
    interaction_effect = 6.2 + 0.15 * ambient_adder
    noise_sd = 1.65

    cells: list[dict[str, Any]] = []
    # Matrix Y[a, b, r] where a in {0: OFF, 1: ON}, b in {0: OFF, 1: ON}
    Y = np.zeros((2, 2, n_replicates), dtype=float)

    for a in (0, 1):
        for b in (0, 1):
            mean_val = (
                base_kw
                + (chiller_effect if a == 1 else 0.0)
                + (ac_effect if b == 1 else 0.0)
                + (interaction_effect if (a == 1 and b == 1) else 0.0)
            )
            reps = np.round(rng.normal(mean_val, noise_sd, size=n_replicates), 2)
            Y[a, b, :] = reps
            cells.append(
                {
                    "chiller": "ON" if a == 1 else "OFF",
                    "ac": "ON" if b == 1 else "OFF",
                    "label": f"Chiller {'ON' if a else 'OFF'} / AC {'ON' if b else 'OFF'}",
                    "replicates_kw": [float(v) for v in reps],
                    "mean_kw": round(float(np.mean(reps)), 2),
                    "std_kw": round(float(np.std(reps, ddof=1)), 2),
                }
            )

    # Balanced 2x2xR Two-Way ANOVA from actual observations
    grand_mean = float(np.mean(Y))
    mean_a = np.mean(Y, axis=(1, 2))  # shape (2,)
    mean_b = np.mean(Y, axis=(0, 2))  # shape (2,)
    mean_ab = np.mean(Y, axis=2)      # shape (2, 2)

    ss_a = float(2 * n_replicates * np.sum((mean_a - grand_mean) ** 2))
    ss_b = float(2 * n_replicates * np.sum((mean_b - grand_mean) ** 2))
    ss_ab = float(n_replicates * np.sum((mean_ab - mean_a[:, None] - mean_b[None, :] + grand_mean) ** 2))
    ss_err = float(np.sum((Y - mean_ab[:, :, None]) ** 2))
    ss_total = float(np.sum((Y - grand_mean) ** 2))

    df_a = 1
    df_b = 1
    df_ab = 1
    df_err = int(4 * (n_replicates - 1))
    df_total = int(4 * n_replicates - 1)

    ms_a = ss_a / df_a
    ms_b = ss_b / df_b
    ms_ab = ss_ab / df_ab
    ms_err = max(ss_err / max(df_err, 1), 1e-9)

    f_a = ms_a / ms_err
    f_b = ms_b / ms_err
    f_ab = ms_ab / ms_err

    p_a = float(stats.f.sf(f_a, df_a, df_err))
    p_b = float(stats.f.sf(f_b, df_b, df_err))
    p_ab = float(stats.f.sf(f_ab, df_ab, df_err))

    f_crit_05 = float(stats.f.ppf(0.95, df_a, df_err))

    def _fmt_p(p: float) -> str:
        return "< 0.0001" if p < 1e-4 else f"{p:.4f}"

    anova_rows = [
        {
            "source": "Factor A: Chiller (ON/OFF)",
            "ss": round(ss_a, 2),
            "df": df_a,
            "ms": round(ms_a, 2),
            "f_stat": round(f_a, 2),
            "f_crit": round(f_crit_05, 2),
            "p_value": round(p_a, 6),
            "p_display": _fmt_p(p_a),
            "variance_share_pct": round(ss_a / max(ss_total, 1e-9) * 100.0, 1),
            "significant": bool(f_a > f_crit_05 and p_a < 0.05),
        },
        {
            "source": "Factor B: AC VRF (ON/OFF)",
            "ss": round(ss_b, 2),
            "df": df_b,
            "ms": round(ms_b, 2),
            "f_stat": round(f_b, 2),
            "f_crit": round(f_crit_05, 2),
            "p_value": round(p_b, 6),
            "p_display": _fmt_p(p_b),
            "variance_share_pct": round(ss_b / max(ss_total, 1e-9) * 100.0, 1),
            "significant": bool(f_b > f_crit_05 and p_b < 0.05),
        },
        {
            "source": "Interaction (Chiller × AC)",
            "ss": round(ss_ab, 2),
            "df": df_ab,
            "ms": round(ms_ab, 2),
            "f_stat": round(f_ab, 2),
            "f_crit": round(f_crit_05, 2),
            "p_value": round(p_ab, 6),
            "p_display": _fmt_p(p_ab),
            "variance_share_pct": round(ss_ab / max(ss_total, 1e-9) * 100.0, 1),
            "significant": bool(f_ab > f_crit_05 and p_ab < 0.05),
        },
        {
            "source": "Residual Error",
            "ss": round(ss_err, 2),
            "df": df_err,
            "ms": round(ms_err, 2),
            "f_stat": None,
            "f_crit": None,
            "p_value": None,
            "p_display": "—",
            "variance_share_pct": round(ss_err / max(ss_total, 1e-9) * 100.0, 1),
            "significant": False,
        },
    ]

    main_effect_a = round(float(mean_a[1] - mean_a[0]), 2)
    main_effect_b = round(float(mean_b[1] - mean_b[0]), 2)
    interaction_contrast = round(float((mean_ab[1, 1] - mean_ab[1, 0]) - (mean_ab[0, 1] - mean_ab[0, 0])), 2)

    return {
        "framing": "Commercial Building SCADA Digital Twin Demo (Chiller + AC VRF)",
        "scenario": scenario_name,
        "replicates_per_cell": n_replicates,
        "total_observations": int(4 * n_replicates),
        "df_total": df_total,
        "f_crit_alpha_05": round(f_crit_05, 2),
        "cells": cells,
        "effects": {
            "chiller_main_effect_kw": main_effect_a,
            "ac_main_effect_kw": main_effect_b,
            "interaction_effect_kw": interaction_contrast,
        },
        "anova_table": anova_rows,
        "dominant_factor": "Chiller" if f_a >= f_b else "AC",
        "method_note": "Computed dynamically via scipy.stats.f (F-statistic, p-value, and F_crit from actual 2×2×5 observations).",
    }


class ScadaRelayController:
    """Virtual PLC relay controller enforcing 5-minute dwell time (with demo speed-up) and max switches/hour."""

    def __init__(self) -> None:
        # Pretend relays have been stable for 10 minutes on boot so first toggle is allowed immediately
        boot_ready = time.monotonic() - 600.0
        self.demo_speedup: float = 1.0  # 1.0 = real-time 300s dwell; e.g. 60.0 = 5s real wall-clock demo dwell
        self.min_dwell_s: float = DEFAULT_MIN_DWELL_SECONDS
        self.max_switches_per_hour: int = DEFAULT_MAX_SWITCHES_PER_HOUR

        self.relays: dict[str, dict[str, Any]] = {
            "chiller": {
                "id": "chiller",
                "name": "Commercial Chiller",
                "state": "ON",
                "last_switch_mono": boot_ready,
                "switch_timestamps": [],
                "total_switches": 0,
            },
            "ac": {
                "id": "ac",
                "name": "HVAC / AC Unit",
                "state": "ON",
                "last_switch_mono": boot_ready,
                "switch_timestamps": [],
                "total_switches": 0,
            },
        }
        self.history: list[dict[str, Any]] = []

    def set_speedup(self, speedup: float) -> dict[str, Any]:
        val = float(speedup)
        if val not in (1.0, 10.0, 60.0) and not (1.0 <= val <= 120.0):
            raise ValueError("Demo speed-up must be between 1x and 120x.")
        self.demo_speedup = val
        return self.get_status()

    def reset(self) -> None:
        boot_ready = time.monotonic() - 600.0
        self.demo_speedup = 1.0
        for r in self.relays.values():
            r["state"] = "ON"
            r["last_switch_mono"] = boot_ready
            r["switch_timestamps"] = []
            r["total_switches"] = 0
        self.history = []

    def command_relay(
        self,
        relay_id: str,
        target_state: str,
        source: str = "Manual SCADA",
        now_mono: float | None = None,
    ) -> dict[str, Any]:
        if relay_id not in self.relays:
            raise ValueError(f"Unknown relay '{relay_id}'. Valid: {list(self.relays.keys())}")
        target = target_state.strip().upper()
        if target not in ("ON", "OFF"):
            raise ValueError("Target relay state must be 'ON' or 'OFF'.")

        now = time.monotonic() if now_mono is None else float(now_mono)
        relay = self.relays[relay_id]
        prev_state = relay["state"]

        # Prune switches older than 1 simulated hour (3600s / speedup in wall-clock)
        hour_window_wall = 3600.0 / max(self.demo_speedup, 1.0)
        relay["switch_timestamps"] = [t for t in relay["switch_timestamps"] if (now - t) <= hour_window_wall]

        if target == prev_state:
            event = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "relay_id": relay_id,
                "relay_name": relay["name"],
                "from_state": prev_state,
                "to_state": target,
                "source": source,
                "accepted": True,
                "reason": f"{relay['name']} is already {target}; no contactor actuation required.",
            }
            self.history.insert(0, event)
            self.history = self.history[:40]
            return {"accepted": True, "event": event, "status": self.get_status()}

        elapsed_sim_s = (now - relay["last_switch_mono"]) * self.demo_speedup
        if elapsed_sim_s < self.min_dwell_s:
            rem_sim = round(self.min_dwell_s - elapsed_sim_s, 1)
            rem_wall = round(rem_sim / max(self.demo_speedup, 1.0), 1)
            reason = (
                f"REJECTED: {relay['name']} minimum 5-min (300s) dwell time active — "
                f"{rem_sim:.1f}s simulated ({rem_wall:.1f}s wall-clock at {self.demo_speedup:.0f}x) remaining."
            )
            event = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "relay_id": relay_id,
                "relay_name": relay["name"],
                "from_state": prev_state,
                "to_state": target,
                "source": source,
                "accepted": False,
                "reason": reason,
            }
            self.history.insert(0, event)
            self.history = self.history[:40]
            return {"accepted": False, "event": event, "status": self.get_status()}

        if len(relay["switch_timestamps"]) >= self.max_switches_per_hour:
            reason = (
                f"REJECTED: {relay['name']} reached maximum {self.max_switches_per_hour} switches/hour "
                "contactor wear limit."
            )
            event = {
                "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "relay_id": relay_id,
                "relay_name": relay["name"],
                "from_state": prev_state,
                "to_state": target,
                "source": source,
                "accepted": False,
                "reason": reason,
            }
            self.history.insert(0, event)
            self.history = self.history[:40]
            return {"accepted": False, "event": event, "status": self.get_status()}

        relay["state"] = target
        relay["last_switch_mono"] = now
        relay["switch_timestamps"].append(now)
        relay["total_switches"] += 1

        event = {
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "relay_id": relay_id,
            "relay_name": relay["name"],
            "from_state": prev_state,
            "to_state": target,
            "source": source,
            "accepted": True,
            "reason": f"ACCEPTED: {relay['name']} switched {prev_state} → {target} ({source}). Dwell timer reset (300s sim).",
        }
        self.history.insert(0, event)
        self.history = self.history[:40]
        return {"accepted": True, "event": event, "status": self.get_status()}

    def check_scheduler_ac_dispatch(
        self,
        usual_ac_start: int,
        target_ac_start: int,
        now_mono: float | None = None,
    ) -> dict[str, Any]:
        """Validate Scheduler AC start-time change against the same SCADA relay dwell & wear interlock."""
        if int(usual_ac_start) == int(target_ac_start):
            return {
                "passed": True,
                "switched": False,
                "reason": f"AC kept at {int(usual_ac_start):02d}:00 — no SCADA relay actuation needed.",
            }
        # Shifting AC schedule actuates the AC relay transition check
        res = self.command_relay(
            relay_id="ac",
            target_state="OFF" if self.relays["ac"]["state"] == "ON" else "ON",
            source=f"Scheduler AC shift ({int(usual_ac_start):02d}:00→{int(target_ac_start):02d}:00)",
            now_mono=now_mono,
        )
        return {
            "passed": res["accepted"],
            "switched": True,
            "reason": res["event"]["reason"],
        }

    def get_status(self, now_mono: float | None = None) -> dict[str, Any]:
        now = time.monotonic() if now_mono is None else float(now_mono)
        hour_window_wall = 3600.0 / max(self.demo_speedup, 1.0)
        relay_list = []
        for rid, r in self.relays.items():
            elapsed_sim = (now - r["last_switch_mono"]) * self.demo_speedup
            dwell_rem_sim = max(0.0, round(self.min_dwell_s - elapsed_sim, 1))
            recent_switches = [t for t in r["switch_timestamps"] if (now - t) <= hour_window_wall]
            relay_list.append(
                {
                    "id": rid,
                    "name": r["name"],
                    "state": r["state"],
                    "dwell_remaining_sim_s": dwell_rem_sim,
                    "dwell_remaining_wall_s": round(dwell_rem_sim / max(self.demo_speedup, 1.0), 1),
                    "switches_last_hour": len(recent_switches),
                    "max_switches_per_hour": self.max_switches_per_hour,
                    "total_switches": r["total_switches"],
                    "ready_to_switch": dwell_rem_sim <= 0.0 and len(recent_switches) < self.max_switches_per_hour,
                }
            )
        return {
            "demo_speedup": self.demo_speedup,
            "min_dwell_sim_s": self.min_dwell_s,
            "max_switches_per_hour": self.max_switches_per_hour,
            "relays": relay_list,
            "history": self.history,
        }
