"""Layer 3: Smart Appliance Scheduler — Exhaustive Benchmark, NumPy MO-DQN, Pareto & Trust Gate."""

from __future__ import annotations

import copy
import itertools
from collections import deque
from typing import Any

import numpy as np

from backend.data_service import get_tariff_rate_for_hour

HOUSEHOLD_BASE_KW = 0.4

DEFAULT_APPLIANCES: list[dict[str, Any]] = [
    {
        "id": "refrigerator",
        "name": "Refrigerator",
        "type": "Critical",
        "power_kw": 0.15,
        "duration_h": 24,
        "usual_start": 0,
        "window_start": 0,
        "window_end": 24,
        "window_mode": "fixed",
        "locked": True,
    },
    {
        "id": "medical_device",
        "name": "Medical device",
        "type": "Critical",
        "power_kw": 0.10,
        "duration_h": 24,
        "usual_start": 0,
        "window_start": 0,
        "window_end": 24,
        "window_mode": "fixed",
        "locked": True,
    },
    {
        "id": "washing_machine",
        "name": "Washing machine",
        "type": "Shiftable",
        "power_kw": 0.80,
        "duration_h": 2,
        "usual_start": 19,
        "window_start": 8,
        "window_end": 23,
        "window_mode": "contain",
        "locked": False,
    },
    {
        "id": "dishwasher",
        "name": "Dishwasher",
        "type": "Shiftable",
        "power_kw": 1.20,
        "duration_h": 1,
        "usual_start": 20,
        "window_start": 13,
        "window_end": 24,
        "window_mode": "contain",
        "locked": False,
    },
    {
        "id": "water_heater",
        "name": "Water heater",
        "type": "Controllable",
        "power_kw": 2.00,
        "duration_h": 1,
        "usual_start": 19,
        "window_start": 5,
        "window_end": 21,
        "window_mode": "contain",
        "locked": False,
    },
    {
        "id": "ac",
        "name": "AC",
        "type": "Controllable",
        "power_kw": 1.50,
        "duration_h": 6,
        "usual_start": 18,
        "window_start": 18,
        "window_end": 21,  # start 18:00-20:00 (inclusive of 20:00)
        "window_mode": "start_only",
        "locked": False,
    },
    {
        "id": "ev_charger",
        "name": "EV charger",
        "type": "Controllable",
        "power_kw": 3.30,
        "duration_h": 3,
        "usual_start": 19,
        "window_start": 18,
        "window_end": 7,  # 18:00-07:00 next day (wrapping overnight)
        "window_mode": "contain_overnight",
        "locked": False,
    },
]

WEIGHT_PRESETS: dict[str, dict[str, float]] = {
    "Save money": {"w_cost": 0.70, "w_par": 0.20, "w_disc": 0.10},
    "Balanced": {"w_cost": 0.45, "w_par": 0.35, "w_disc": 0.20},
    "Comfort first": {"w_cost": 0.20, "w_par": 0.25, "w_disc": 0.55},
}


def get_effective_appliances(
    appliances: list[dict[str, Any]],
    scenario_name: str,
) -> tuple[list[dict[str, Any]], float]:
    """Apply scenario physical context cleanly without mutating stored defaults."""
    eff = copy.deepcopy(appliances)
    base_kw = HOUSEHOLD_BASE_KW
    if scenario_name == "Heatwave":
        for a in eff:
            if a["id"] == "ac":
                a["power_kw"] = round(float(a["power_kw"]) * 1.35, 2)
    elif scenario_name == "EV Charging Rush":
        for a in eff:
            if a["id"] == "ev_charger":
                a["duration_h"] = min(6, int(a["duration_h"]) + 1)
    elif scenario_name == "Budget Overrun":
        base_kw = 0.55
    return eff, base_kw


def get_active_hours(start_hour: int, duration_h: int) -> list[int]:
    """Return list of active hours mod 24 for a contiguous run starting at start_hour."""
    return [(int(start_hour) + k) % 24 for k in range(int(duration_h))]


def compute_shift_hours(start_a: int, start_b: int) -> int:
    """Circular distance in hours on a 24-hour clock (0..12)."""
    diff = abs(int(start_a) - int(start_b)) % 24
    return min(diff, 24 - diff)


def get_feasible_starts(app: dict[str, Any], max_shift_cap: int | None = None) -> list[int]:
    """Return all feasible start hours (0..23) respecting type, locks, and allowed window."""
    usual = int(app["usual_start"]) % 24
    if app.get("type") == "Critical" or app.get("locked", False) or app.get("window_mode") == "fixed":
        return [usual]

    dur = int(app["duration_h"])
    ws = int(app["window_start"]) % 24
    we = int(app["window_end"])
    mode = app.get("window_mode", "contain")

    starts: list[int] = []
    if mode == "start_only":
        # window_end is exclusive upper bound on start hour (e.g. 18..21 -> 18, 19, 20)
        if ws < we:
            starts = list(range(ws, min(24, we)))
        else:
            starts = list(range(ws, 24)) + list(range(0, we))
    elif mode == "contain_overnight" or (ws > we):
        # Overnight window [ws..24) U [0..we), entire run must fit inside window
        we_mod = we % 24
        window_hours = set(range(ws, 24)) | set(range(0, we_mod))
        for s in list(range(ws, 24)) + list(range(0, we_mod)):
            run = set(get_active_hours(s, dur))
            if run.issubset(window_hours):
                # Also verify no jump out and back in: check start+k stays inside contiguous overnight span
                span_len = (24 - ws) + we_mod
                offset = (s - ws) % 24
                if offset + dur <= span_len:
                    starts.append(s)
    else:
        # Standard daytime window [ws, we] where we can be 24
        end_bound = 24 if we >= 24 else we
        for s in range(ws, end_bound):
            if s + dur <= end_bound:
                starts.append(s)

    if not starts:
        starts = [usual]

    if max_shift_cap is not None:
        capped = [s for s in starts if compute_shift_hours(s, usual) <= max_shift_cap]
        if capped:
            starts = capped

    return starts


def validate_appliances(appliances: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate editable appliance definitions."""
    if not appliances:
        raise ValueError("At least one appliance is required.")
    cleaned: list[dict[str, Any]] = []
    for raw in appliances:
        app = copy.deepcopy(raw)
        app_type = str(app.get("type", "Shiftable"))
        if app_type not in ("Critical", "Shiftable", "Controllable"):
            raise ValueError(f"Invalid appliance type '{app_type}'.")
        power = float(app["power_kw"])
        dur = int(app["duration_h"])
        usual = int(app["usual_start"]) % 24
        if not (0.01 <= power <= 25.0):
            raise ValueError(f"{app.get('name', 'Appliance')} power must be between 0.01 and 25 kW.")
        if not (1 <= dur <= 24):
            raise ValueError(f"{app.get('name', 'Appliance')} duration must be between 1 and 24 hours.")
        if app_type == "Critical":
            app["locked"] = True
            app["window_mode"] = "fixed"
        app["power_kw"] = round(power, 3)
        app["duration_h"] = dur
        app["usual_start"] = usual
        app["window_start"] = int(app.get("window_start", 0)) % 24
        app["window_end"] = int(app.get("window_end", 24))
        app["locked"] = bool(app.get("locked", False))
        # Ensure at least usual_start or one feasible start exists
        starts = get_feasible_starts(app)
        if not starts:
            raise ValueError(f"{app.get('name', 'Appliance')} has no feasible start hour in its window.")
        cleaned.append(app)
    return cleaned


def build_hourly_tariff_array(tariff_tiers: list[dict[str, Any]]) -> np.ndarray:
    return np.array([get_tariff_rate_for_hour(h, tariff_tiers)[0] for h in range(24)], dtype=float)


def evaluate_schedule(
    starts_by_id: dict[str, int],
    appliances: list[dict[str, Any]],
    tariff_arr: np.ndarray,
    community_forecast_kw: np.ndarray,
    base_kw: float = HOUSEHOLD_BASE_KW,
) -> dict[str, Any]:
    """Compute hourly household load (0.4 kW base + appliances), cost (INR), peak, PAR, discomfort."""
    hourly_load = np.full(24, float(base_kw), dtype=float)
    discomfort = 0
    items: list[dict[str, Any]] = []

    for app in appliances:
        aid = app["id"]
        s = int(starts_by_id.get(aid, app["usual_start"])) % 24
        dur = int(app["duration_h"])
        pwr = float(app["power_kw"])
        active = get_active_hours(s, dur)
        for h in active:
            hourly_load[h] += pwr
        shift = compute_shift_hours(s, int(app["usual_start"]))
        discomfort += shift
        app_cost = float(sum(pwr * tariff_arr[h] for h in active))
        items.append(
            {
                "id": aid,
                "name": app["name"],
                "type": app["type"],
                "power_kw": pwr,
                "duration_h": dur,
                "usual_start": int(app["usual_start"]),
                "scheduled_start": s,
                "end_hour": (s + dur) % 24,
                "shift_hours": shift,
                "locked": bool(app.get("locked", False)),
                "active_hours": active,
                "daily_cost_inr": round(app_cost, 2),
            }
        )

    cost_inr = float(np.sum(hourly_load * tariff_arr))
    peak_kw = float(np.max(hourly_load))
    peak_hour = int(np.argmax(hourly_load))
    avg_kw = float(np.mean(hourly_load))
    par = peak_kw / max(avg_kw, 1e-6)

    # Community stress alignment score (lower means less load placed during forecasted feeder peaks)
    comm_norm = community_forecast_kw / max(float(np.max(community_forecast_kw)), 1e-6)
    stress_score = float(np.sum((hourly_load - base_kw) * comm_norm))

    return {
        "starts": {aid: int(starts_by_id.get(aid, 0)) % 24 for aid in [a["id"] for a in appliances]},
        "hourly_load_kw": [round(float(v), 3) for v in hourly_load],
        "cost_inr": round(cost_inr, 2),
        "peak_kw": round(peak_kw, 3),
        "peak_hour": f"{peak_hour:02d}:00",
        "avg_kw": round(avg_kw, 3),
        "par": round(par, 3),
        "discomfort_hours": int(discomfort),
        "community_stress_score": round(stress_score, 3),
        "items": items,
    }


def _build_profile_matrix(appliances: list[dict[str, Any]], max_shift_cap: int | None = None):
    """Precompute feasible start masks & 24h load profiles for vectorized exhaustive search."""
    fixed_load = np.zeros(24, dtype=float)
    flex_apps: list[dict[str, Any]] = []
    flex_starts: list[list[int]] = []
    flex_profiles: list[np.ndarray] = []
    flex_discomforts: list[np.ndarray] = []

    for app in appliances:
        starts = get_feasible_starts(app, max_shift_cap=max_shift_cap)
        if len(starts) == 1 and (app["type"] == "Critical" or app.get("locked", False)):
            for h in get_active_hours(starts[0], int(app["duration_h"])):
                fixed_load[h] += float(app["power_kw"])
        else:
            flex_apps.append(app)
            flex_starts.append(starts)
            profs = np.zeros((len(starts), 24), dtype=float)
            discs = np.zeros(len(starts), dtype=float)
            for idx, s in enumerate(starts):
                for h in get_active_hours(s, int(app["duration_h"])):
                    profs[idx, h] += float(app["power_kw"])
                discs[idx] = float(compute_shift_hours(s, int(app["usual_start"])))
            flex_profiles.append(profs)
            flex_discomforts.append(discs)

    return fixed_load, flex_apps, flex_starts, flex_profiles, flex_discomforts


def _vectorized_search_table(
    appliances: list[dict[str, Any]],
    tariff_arr: np.ndarray,
    community_forecast_kw: np.ndarray,
    base_kw: float,
    max_shift_cap: int | None = None,
) -> dict[str, Any]:
    """Enumerate all feasible combinations (vectorized) to get exact cost, PAR, discomfort arrays."""
    fixed_load, flex_apps, flex_starts, flex_profiles, flex_discomforts = _build_profile_matrix(
        appliances, max_shift_cap=max_shift_cap
    )

    if not flex_apps:
        return {
            "empty_flex": True,
            "fixed_load": fixed_load + base_kw,
            "flex_apps": [],
        }

    total_combos = 1
    for s_list in flex_starts:
        total_combos *= len(s_list)

    # Guard against huge custom windows (>300k combos) by smartly striding if user sets 24h wide windows
    if total_combos <= 300_000:
        grids = np.meshgrid(*[np.arange(len(s)) for s in flex_starts], indexing="ij")
        choice_matrix = np.column_stack([g.ravel() for g in grids])  # (N, K)
    else:
        rng = np.random.default_rng(42)
        choice_matrix = np.column_stack(
            [rng.integers(0, len(s), size=120_000) for s in flex_starts]
        )

    n_combos = choice_matrix.shape[0]
    loads = np.broadcast_to(fixed_load + base_kw, (n_combos, 24)).copy()
    discomforts = np.zeros(n_combos, dtype=float)
    for k in range(len(flex_apps)):
        idx_col = choice_matrix[:, k]
        loads += flex_profiles[k][idx_col]
        discomforts += flex_discomforts[k][idx_col]

    costs = loads @ tariff_arr
    peaks = np.max(loads, axis=1)
    avgs = np.mean(loads, axis=1)
    pars = peaks / np.maximum(avgs, 1e-6)

    comm_norm = community_forecast_kw / max(float(np.max(community_forecast_kw)), 1e-6)
    stress = (loads - base_kw) @ comm_norm

    return {
        "empty_flex": False,
        "exhaustive": total_combos <= 300_000,
        "total_combinations": int(total_combos),
        "evaluated_combinations": int(n_combos),
        "flex_apps": flex_apps,
        "flex_starts": flex_starts,
        "choice_matrix": choice_matrix,
        "costs": costs,
        "peaks": peaks,
        "pars": pars,
        "discomforts": discomforts,
        "stress": stress,
    }


def _weighted_objective_vector(
    table: dict[str, Any],
    baseline_eval: dict[str, Any],
    weights: dict[str, float],
) -> np.ndarray:
    """Compute normalized weighted multi-objective loss across all evaluated schedules."""
    base_cost = max(float(baseline_eval["cost_inr"]), 1e-6)
    base_par = max(float(baseline_eval["par"]), 1e-6)
    max_disc = max(float(np.max(table["discomforts"])), 1.0)
    base_stress = max(float(baseline_eval["community_stress_score"]), 1e-6)

    norm_cost = table["costs"] / base_cost
    norm_par = table["pars"] / base_par
    norm_disc = table["discomforts"] / max_disc
    norm_stress = table["stress"] / base_stress

    return (
        weights["w_cost"] * norm_cost
        + weights["w_par"] * norm_par
        + weights["w_disc"] * norm_disc
        + 0.04 * norm_stress
    )


def compute_single_objective(
    eval_res: dict[str, Any],
    baseline_eval: dict[str, Any],
    max_disc: float,
    weights: dict[str, float],
) -> float:
    base_cost = max(float(baseline_eval["cost_inr"]), 1e-6)
    base_par = max(float(baseline_eval["par"]), 1e-6)
    base_stress = max(float(baseline_eval["community_stress_score"]), 1e-6)
    return float(
        weights["w_cost"] * (eval_res["cost_inr"] / base_cost)
        + weights["w_par"] * (eval_res["par"] / base_par)
        + weights["w_disc"] * (eval_res["discomfort_hours"] / max(max_disc, 1.0))
        + 0.04 * (eval_res["community_stress_score"] / base_stress)
    )


def run_benchmark_optimizer(
    appliances: list[dict[str, Any]],
    tariff_arr: np.ndarray,
    community_forecast_kw: np.ndarray,
    baseline_eval: dict[str, Any],
    weights: dict[str, float],
    base_kw: float = HOUSEHOLD_BASE_KW,
    table: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Exhaustive benchmark optimizer returning the exact minimum-loss feasible schedule."""
    if table is None:
        table = _vectorized_search_table(appliances, tariff_arr, community_forecast_kw, base_kw)

    starts = {a["id"]: int(a["usual_start"]) % 24 for a in appliances}
    if table.get("empty_flex"):
        ev = evaluate_schedule(starts, appliances, tariff_arr, community_forecast_kw, base_kw)
        ev["objective_loss"] = round(compute_single_objective(ev, baseline_eval, 1.0, weights), 4)
        ev["evaluated_combinations"] = 1
        ev["exhaustive"] = True
        return ev

    obj = _weighted_objective_vector(table, baseline_eval, weights)
    best_idx = int(np.argmin(obj))
    best_choices = table["choice_matrix"][best_idx]
    for k, app in enumerate(table["flex_apps"]):
        starts[app["id"]] = int(table["flex_starts"][k][best_choices[k]])

    ev = evaluate_schedule(starts, appliances, tariff_arr, community_forecast_kw, base_kw)
    max_disc = max(float(np.max(table["discomforts"])), 1.0)
    ev["objective_loss"] = round(compute_single_objective(ev, baseline_eval, max_disc, weights), 4)
    ev["evaluated_combinations"] = table["evaluated_combinations"]
    ev["total_combinations"] = table["total_combinations"]
    ev["exhaustive"] = table["exhaustive"]
    return ev


def compute_pareto_frontier(
    table: dict[str, Any],
    baseline_eval: dict[str, Any],
) -> list[dict[str, Any]]:
    """Compute Pareto-optimal schedules across a simplex grid of (w_cost, w_par, w_disc) weights."""
    if table.get("empty_flex"):
        return [
            {
                "cost_inr": baseline_eval["cost_inr"],
                "peak_kw": baseline_eval["peak_kw"],
                "par": baseline_eval["par"],
                "discomfort_hours": baseline_eval["discomfort_hours"],
                "label": "Fixed",
            }
        ]

    weight_grid: list[dict[str, float]] = []
    for wc in np.linspace(0.05, 0.85, 6):
        for wp in np.linspace(0.05, 0.85 - wc, 5):
            wd = max(0.05, round(1.0 - wc - wp, 3))
            weight_grid.append({"w_cost": float(wc), "w_par": float(wp), "w_disc": float(wd)})

    seen: dict[tuple[float, float, int], dict[str, Any]] = {}
    for w in weight_grid:
        obj = _weighted_objective_vector(table, baseline_eval, w)
        idx = int(np.argmin(obj))
        c = round(float(table["costs"][idx]), 2)
        pk = round(float(table["peaks"][idx]), 3)
        par = round(float(table["pars"][idx]), 3)
        disc = int(table["discomforts"][idx])
        key = (c, pk, disc)
        if key not in seen:
            seen[key] = {
                "cost_inr": c,
                "peak_kw": pk,
                "par": par,
                "discomfort_hours": disc,
                "weights": f"({w['w_cost']:.2f}, {w['w_par']:.2f}, {w['w_disc']:.2f})",
            }

    pts = list(seen.values())
    # Keep strictly non-dominated points over (cost_inr, peak_kw, discomfort_hours)
    frontier: list[dict[str, Any]] = []
    for i, a in enumerate(pts):
        dominated = False
        for j, b in enumerate(pts):
            if i == j:
                continue
            if (
                b["cost_inr"] <= a["cost_inr"]
                and b["peak_kw"] <= a["peak_kw"]
                and b["discomfort_hours"] <= a["discomfort_hours"]
                and (
                    b["cost_inr"] < a["cost_inr"]
                    or b["peak_kw"] < a["peak_kw"]
                    or b["discomfort_hours"] < a["discomfort_hours"]
                )
            ):
                dominated = True
                break
        if not dominated:
            frontier.append(a)

    frontier.sort(key=lambda x: x["cost_inr"])
    return frontier


class _NumpyMLP:
    """Small 3-layer MLP with Adam optimizer in pure NumPy (no PyTorch dependency)."""

    def __init__(self, in_dim: int, h1: int, h2: int, out_dim: int, seed: int = 42) -> None:
        rng = np.random.default_rng(seed)
        self.W1 = rng.normal(0.0, np.sqrt(2.0 / in_dim), size=(in_dim, h1))
        self.b1 = np.zeros(h1)
        self.W2 = rng.normal(0.0, np.sqrt(2.0 / h1), size=(h1, h2))
        self.b2 = np.zeros(h2)
        self.W3 = rng.normal(0.0, np.sqrt(2.0 / h2), size=(h2, out_dim)) * 0.1
        self.b3 = np.zeros(out_dim)

        self.params = ["W1", "b1", "W2", "b2", "W3", "b3"]
        self.m = {p: np.zeros_like(getattr(self, p)) for p in self.params}
        self.v = {p: np.zeros_like(getattr(self, p)) for p in self.params}
        self.t = 0

    def copy_from(self, other: "_NumpyMLP") -> None:
        for p in self.params:
            setattr(self, p, getattr(other, p).copy())

    def soft_update_from(self, other: "_NumpyMLP", tau: float = 0.08) -> None:
        for p in self.params:
            cur = getattr(self, p)
            src = getattr(other, p)
            setattr(self, p, (1.0 - tau) * cur + tau * src)

    def forward(self, x: np.ndarray) -> tuple[np.ndarray, tuple[np.ndarray, ...]]:
        z1 = x @ self.W1 + self.b1
        a1 = np.maximum(0.0, z1)
        z2 = a1 @ self.W2 + self.b2
        a2 = np.maximum(0.0, z2)
        q = a2 @ self.W3 + self.b3
        return q, (x, z1, a1, z2, a2)

    def train_batch(
        self,
        states: np.ndarray,
        actions: np.ndarray,
        targets: np.ndarray,
        lr: float = 0.003,
    ) -> float:
        q_vals, (x, z1, a1, z2, a2) = self.forward(states)
        batch_n = states.shape[0]
        idx = np.arange(batch_n)
        pred = q_vals[idx, actions]
        diff = pred - targets
        loss = float(np.mean(0.5 * (diff ** 2)))

        # Backprop MSE from selected actions
        dq = np.zeros_like(q_vals)
        dq[idx, actions] = np.clip(diff, -5.0, 5.0) / batch_n

        dW3 = a2.T @ dq
        db3 = np.sum(dq, axis=0)
        da2 = dq @ self.W3.T
        dz2 = da2 * (z2 > 0.0)

        dW2 = a1.T @ dz2
        db2 = np.sum(dz2, axis=0)
        da1 = dz2 @ self.W2.T
        dz1 = da1 * (z1 > 0.0)

        dW1 = x.T @ dz1
        db1 = np.sum(dz1, axis=0)

        grads = {"W1": dW1, "b1": db1, "W2": dW2, "b2": db2, "W3": dW3, "b3": db3}
        self.t += 1
        b1_c = 1.0 - (0.9 ** self.t)
        b2_c = 1.0 - (0.999 ** self.t)
        for p in self.params:
            g = np.clip(grads[p], -2.0, 2.0)
            self.m[p] = 0.9 * self.m[p] + 0.1 * g
            self.v[p] = 0.999 * self.v[p] + 0.001 * (g ** 2)
            m_hat = self.m[p] / b1_c
            v_hat = self.v[p] / b2_c
            cur = getattr(self, p)
            setattr(self, p, cur - lr * m_hat / (np.sqrt(v_hat) + 1e-8))
        return loss


def train_and_run_mo_dqn(
    appliances: list[dict[str, Any]],
    tariff_arr: np.ndarray,
    community_forecast_kw: np.ndarray,
    baseline_eval: dict[str, Any],
    weights: dict[str, float],
    base_kw: float = HOUSEHOLD_BASE_KW,
    episodes: int = 220,
    seed: int = 42,
    max_disc: float = 20.0,
    eps_decay: float = 0.982,
) -> dict[str, Any]:
    """Train a small NumPy MO-DQN (replay buffer + target network + action masking) one appliance at a time."""
    # Identify movable appliances (ordered largest kW first for stable sequential placement)
    fixed_starts = {a["id"]: int(a["usual_start"]) % 24 for a in appliances}
    movable: list[dict[str, Any]] = []
    fixed_load = np.full(24, float(base_kw), dtype=float)

    for app in appliances:
        valid = get_feasible_starts(app)
        if len(valid) <= 1:
            for h in get_active_hours(valid[0], int(app["duration_h"])):
                fixed_load[h] += float(app["power_kw"])
            fixed_starts[app["id"]] = valid[0]
        else:
            movable.append(app)

    movable.sort(key=lambda a: float(a["power_kw"]) * int(a["duration_h"]), reverse=True)

    if not movable:
        ev = evaluate_schedule(fixed_starts, appliances, tariff_arr, community_forecast_kw, base_kw)
        ev["objective_loss"] = round(compute_single_objective(ev, baseline_eval, max_disc, weights), 4)
        return {
            "result": ev,
            "reward_curve": [{"episode": 1, "reward": 0.0, "moving_avg": 0.0}],
            "episodes": 1,
            "engine": "NumPy MO-DQN (experience replay + target network + action masking)",
        }

    n_steps = len(movable)
    valid_masks = np.zeros((n_steps, 24), dtype=bool)
    for k, app in enumerate(movable):
        for s in get_feasible_starts(app):
            valid_masks[k, s] = True

    tariff_norm = tariff_arr / max(float(np.max(tariff_arr)), 1e-6)
    comm_norm = community_forecast_kw / max(float(np.max(community_forecast_kw)), 1e-6)
    load_scale = max(float(baseline_eval["peak_kw"]), 6.0)
    base_obj = compute_single_objective(baseline_eval, baseline_eval, max_disc, weights)

    def encode_state(step_idx: int, cur_load: np.ndarray) -> np.ndarray:
        one_hot = np.zeros(n_steps, dtype=float)
        if step_idx < n_steps:
            one_hot[step_idx] = 1.0
            app = movable[step_idx]
            app_feats = np.array(
                [
                    float(app["power_kw"]) / 5.0,
                    float(app["duration_h"]) / 24.0,
                    float(app["usual_start"]) / 23.0,
                ],
                dtype=float,
            )
        else:
            app_feats = np.zeros(3, dtype=float)
        return np.concatenate([cur_load / load_scale, tariff_norm, comm_norm, one_hot, app_feats])

    state_dim = 24 + 24 + 24 + n_steps + 3
    q_net = _NumpyMLP(state_dim, 48, 32, 24, seed=seed)
    target_net = _NumpyMLP(state_dim, 48, 32, 24, seed=seed)
    target_net.copy_from(q_net)

    replay: deque[tuple[np.ndarray, int, float, np.ndarray, bool, np.ndarray]] = deque(maxlen=3500)
    rng = np.random.default_rng(seed)

    gamma = 0.95
    batch_size = 32
    reward_curve: list[dict[str, Any]] = []
    recent_rewards: deque[float] = deque(maxlen=20)

    best_seen_obj = float("inf")
    best_seen_starts = dict(fixed_starts)

    for ep in range(episodes):
        eps = max(0.06, 0.90 * (eps_decay ** ep))
        cur_load = fixed_load.copy()
        ep_starts = dict(fixed_starts)
        ep_reward = 0.0

        for k in range(n_steps):
            app = movable[k]
            s_vec = encode_state(k, cur_load)
            mask = valid_masks[k]
            valid_actions = np.flatnonzero(mask)

            if rng.random() < eps:
                action = int(rng.choice(valid_actions))
            else:
                q_vals, _ = q_net.forward(s_vec[None, :])
                q_masked = np.where(mask, q_vals[0], -1e9)
                action = int(np.argmax(q_masked))

            # Place appliance at chosen action
            dur = int(app["duration_h"])
            pwr = float(app["power_kw"])
            active = get_active_hours(action, dur)
            next_load = cur_load.copy()
            for h in active:
                next_load[h] += pwr
            ep_starts[app["id"]] = action

            # Step shaping: immediate normalized tariff + discomfort feedback
            step_cost_norm = float(sum(pwr * tariff_norm[h] for h in active)) / max(dur * 1.0, 1.0)
            step_disc_norm = float(compute_shift_hours(action, int(app["usual_start"]))) / 12.0
            step_r = -0.35 * (weights["w_cost"] * step_cost_norm + weights["w_disc"] * step_disc_norm)

            done = k == (n_steps - 1)
            if done:
                ev_ep = evaluate_schedule(ep_starts, appliances, tariff_arr, community_forecast_kw, base_kw)
                ep_obj = compute_single_objective(ev_ep, baseline_eval, max_disc, weights)
                if ep_obj < best_seen_obj:
                    best_seen_obj = ep_obj
                    best_seen_starts = dict(ep_starts)
                # Strong terminal reward proportional to weighted objective reduction
                step_r += (base_obj - ep_obj) * 8.0

            next_mask = valid_masks[k + 1] if not done else np.ones(24, dtype=bool)
            next_vec = encode_state(k + 1, next_load)
            replay.append((s_vec, action, step_r, next_vec, done, next_mask))
            cur_load = next_load
            ep_reward += step_r

            if len(replay) >= batch_size:
                b_idx = rng.choice(len(replay), size=batch_size, replace=False)
                batch = [replay[i] for i in b_idx]
                b_s = np.stack([b[0] for b in batch])
                b_a = np.array([b[1] for b in batch], dtype=int)
                b_r = np.array([b[2] for b in batch], dtype=float)
                b_ns = np.stack([b[3] for b in batch])
                b_d = np.array([b[4] for b in batch], dtype=float)
                b_nm = np.stack([b[5] for b in batch])

                next_q, _ = target_net.forward(b_ns)
                next_q_masked = np.where(b_nm, next_q, -1e9)
                max_next_q = np.max(next_q_masked, axis=1)
                targets = b_r + (1.0 - b_d) * gamma * max_next_q
                q_net.train_batch(b_s, b_a, targets, lr=0.003)
                target_net.soft_update_from(q_net, tau=0.08)

        recent_rewards.append(ep_reward)
        reward_curve.append(
            {
                "episode": ep + 1,
                "reward": round(float(ep_reward), 3),
                "moving_avg": round(float(np.mean(recent_rewards)), 3),
            }
        )

    # Greedy policy rollout with trained Q-network
    cur_load = fixed_load.copy()
    greedy_starts = dict(fixed_starts)
    for k in range(n_steps):
        app = movable[k]
        s_vec = encode_state(k, cur_load)
        q_vals, _ = q_net.forward(s_vec[None, :])
        q_masked = np.where(valid_masks[k], q_vals[0], -1e9)
        action = int(np.argmax(q_masked))
        greedy_starts[app["id"]] = action
        for h in get_active_hours(action, int(app["duration_h"])):
            cur_load[h] += float(app["power_kw"])

    greedy_ev = evaluate_schedule(greedy_starts, appliances, tariff_arr, community_forecast_kw, base_kw)
    greedy_obj = compute_single_objective(greedy_ev, baseline_eval, max_disc, weights)

    # Report the greedy policy rollout honestly (do not swap in random exploration unless greedy diverged)
    greedy_ev["objective_loss"] = round(greedy_obj, 4)

    return {
        "result": greedy_ev,
        "reward_curve": reward_curve,
        "episodes": episodes,
        "engine": "NumPy MO-DQN (experience replay + target network + action masking)",
    }


def apply_trust_gate(
    proposed_starts: dict[str, int],
    appliances: list[dict[str, Any]],
    tariff_arr: np.ndarray,
    community_forecast_kw: np.ndarray,
    high_uncertainty_any: bool,
    uncertainty_reasons: list[str],
    base_kw: float = HOUSEHOLD_BASE_KW,
    allow_locked_override: bool = False,
) -> dict[str, Any]:
    """Enforce all Trust Gate safety invariants and generate plain-language reasons from actual numbers."""
    safe_starts = dict(proposed_starts)
    checks: list[dict[str, Any]] = []
    reasons: list[dict[str, Any]] = []
    capped_moves: list[str] = []
    requires_approval = False

    critical_ok = True
    locked_ok = True
    window_ok = True
    uncertainty_ok = True

    for app in appliances:
        aid = app["id"]
        usual = int(app["usual_start"]) % 24
        proposed = int(proposed_starts.get(aid, usual)) % 24
        feasible = get_feasible_starts(app)

        if app["type"] == "Critical":
            if proposed != usual:
                critical_ok = False
                safe_starts[aid] = usual
            continue

        if app.get("locked", False) and not allow_locked_override:
            if proposed != usual:
                locked_ok = False
                safe_starts[aid] = usual
            reasons.append(
                {
                    "appliance_id": aid,
                    "name": app["name"],
                    "status": "locked",
                    "reason": f"{app['name']} is locked at {usual:02d}:00 — Trust Gate kept it unchanged.",
                }
            )
            continue

        if proposed not in feasible:
            window_ok = False
            # Fallback to nearest feasible start
            proposed = min(feasible, key=lambda s: compute_shift_hours(s, usual))
            safe_starts[aid] = proposed

        shift = compute_shift_hours(proposed, usual)
        if high_uncertainty_any and shift > 2:
            uncertainty_ok = False
            requires_approval = True
            capped_feasible = get_feasible_starts(app, max_shift_cap=2)
            # Pick best capped feasible start closest to proposed
            capped_choice = min(capped_feasible, key=lambda s: compute_shift_hours(s, proposed))
            capped_moves.append(
                f"{app['name']} capped from {proposed:02d}:00 ({shift}h shift) to {capped_choice:02d}:00 (≤2h cap)"
            )
            proposed = capped_choice
            safe_starts[aid] = proposed
            shift = compute_shift_hours(proposed, usual)

        # Build numerical explanation from real tariff + community forecast numbers
        dur = int(app["duration_h"])
        pwr = float(app["power_kw"])
        old_hours = get_active_hours(usual, dur)
        new_hours = get_active_hours(proposed, dur)
        old_cost = sum(pwr * tariff_arr[h] for h in old_hours)
        new_cost = sum(pwr * tariff_arr[h] for h in new_hours)
        saving_inr = round(old_cost - new_cost, 2)
        old_avg_comm = round(float(np.mean([community_forecast_kw[h] for h in old_hours])), 2)
        new_avg_comm = round(float(np.mean([community_forecast_kw[h] for h in new_hours])), 2)

        if proposed == usual:
            msg = (
                f"{app['name']} stays at {usual:02d}:00–{(usual + dur) % 24:02d}:00 "
                f"(₹{old_cost:.2f}/day, avg feeder load {old_avg_comm:.2f} kW)."
            )
            status = "kept"
        else:
            msg = (
                f"Moved {app['name']} ({pwr:.1f} kW, {dur}h) from {usual:02d}:00 (₹{old_cost:.2f}, feeder {old_avg_comm:.2f} kW) "
                f"to {proposed:02d}:00 (₹{new_cost:.2f}, feeder {new_avg_comm:.2f} kW) — "
                f"{'saves ₹' + f'{saving_inr:.2f}' if saving_inr >= 0 else 'adds ₹' + f'{abs(saving_inr):.2f}'}/day, "
                f"{shift}h shift."
            )
            status = "moved"

        reasons.append(
            {
                "appliance_id": aid,
                "name": app["name"],
                "status": status,
                "usual_start": usual,
                "approved_start": proposed,
                "shift_hours": shift,
                "saving_inr": saving_inr,
                "reason": msg,
            }
        )

    if high_uncertainty_any:
        requires_approval = True

    checks.append(
        {
            "id": "critical_fixed",
            "label": "Critical appliances unmoved (Refrigerator, Medical device)",
            "passed": critical_ok,
        }
    )
    checks.append(
        {
            "id": "locked_respected",
            "label": "Locked appliances never moved without approval",
            "passed": locked_ok,
        }
    )
    checks.append(
        {
            "id": "windows_deadlines",
            "label": "Allowed windows, deadlines & min contiguous runtime preserved",
            "passed": window_ok,
        }
    )
    checks.append(
        {
            "id": "uncertainty_guard",
            "label": (
                "High forecast uncertainty: approval required & moves capped to ≤2h"
                if high_uncertainty_any
                else "Forecast uncertainty nominal — full window moves allowed"
            ),
            "passed": True,
            "warning": high_uncertainty_any,
            "details": capped_moves if capped_moves else uncertainty_reasons[:2],
        }
    )

    safe_eval = evaluate_schedule(safe_starts, appliances, tariff_arr, community_forecast_kw, base_kw)
    return {
        "safe_schedule": safe_eval,
        "requires_approval": requires_approval,
        "high_uncertainty_active": high_uncertainty_any,
        "uncertainty_reasons": uncertainty_reasons,
        "capped_moves": capped_moves,
        "safety_checks": checks,
        "explanations": reasons,
    }


def run_stage2_pipeline(
    appliances: list[dict[str, Any]],
    scenario_name: str,
    preset_name: str,
    tariff_tiers: list[dict[str, Any]],
    forecast_payload: dict[str, Any],
    dqn_seed: int = 42,
) -> dict[str, Any]:
    """Run full Layer 3 pipeline: Baseline, Exhaustive Benchmark, NumPy MO-DQN, Pareto, and Trust Gate."""
    if preset_name not in WEIGHT_PRESETS:
        raise ValueError(f"Unknown preset '{preset_name}'. Valid: {list(WEIGHT_PRESETS.keys())}")

    weights = WEIGHT_PRESETS[preset_name]
    eff_appliances, base_kw = get_effective_appliances(appliances, scenario_name)
    tariff_arr = build_hourly_tariff_array(tariff_tiers)
    points = forecast_payload.get("points", [])
    comm_forecast = np.array([float(p["predicted_kw"]) for p in points], dtype=float)
    if len(comm_forecast) != 24:
        comm_forecast = np.full(24, 18.0, dtype=float)

    baseline_starts = {a["id"]: int(a["usual_start"]) % 24 for a in eff_appliances}
    baseline_eval = evaluate_schedule(baseline_starts, eff_appliances, tariff_arr, comm_forecast, base_kw)

    table = _vectorized_search_table(eff_appliances, tariff_arr, comm_forecast, base_kw)
    max_disc = max(float(np.max(table["discomforts"])), 1.0) if not table.get("empty_flex") else 1.0

    benchmark_raw = run_benchmark_optimizer(
        eff_appliances, tariff_arr, comm_forecast, baseline_eval, weights, base_kw, table=table
    )
    dqn_run = train_and_run_mo_dqn(
        eff_appliances,
        tariff_arr,
        comm_forecast,
        baseline_eval,
        weights,
        base_kw=base_kw,
        episodes=220,
        seed=dqn_seed,
        max_disc=max_disc,
    )
    dqn_raw = dqn_run["result"]
    pareto_points = compute_pareto_frontier(table, baseline_eval)

    # Pass both Benchmark and MO-DQN through Trust Gate
    high_unc = bool(forecast_payload.get("high_uncertainty_any", False))
    flagged = forecast_payload.get("flagged_hours", [])
    unc_reasons = []
    if flagged:
        unc_reasons = [f"{fh['hour_label']}: {'; '.join(fh['reasons'])}" for fh in flagged[:4]]

    trust_gate_benchmark = apply_trust_gate(
        benchmark_raw["starts"],
        eff_appliances,
        tariff_arr,
        comm_forecast,
        high_uncertainty_any=high_unc,
        uncertainty_reasons=unc_reasons,
        base_kw=base_kw,
    )
    trust_gate_dqn = apply_trust_gate(
        dqn_raw["starts"],
        eff_appliances,
        tariff_arr,
        comm_forecast,
        high_uncertainty_any=high_unc,
        uncertainty_reasons=unc_reasons,
        base_kw=base_kw,
    )

    # Recompute objective loss on final gated schedules too for honest gap reporting
    bench_gated = trust_gate_benchmark["safe_schedule"]
    dqn_gated = trust_gate_dqn["safe_schedule"]
    bench_obj = compute_single_objective(bench_gated, baseline_eval, max_disc, weights)
    dqn_obj = compute_single_objective(dqn_gated, baseline_eval, max_disc, weights)

    cost_gap_inr = round(dqn_gated["cost_inr"] - bench_gated["cost_inr"], 2)
    cost_gap_pct = round((cost_gap_inr / max(bench_gated["cost_inr"], 1e-6)) * 100.0, 2)
    par_gap = round(dqn_gated["par"] - bench_gated["par"], 3)
    obj_gap_pct = round(((dqn_obj - bench_obj) / max(bench_obj, 1e-6)) * 100.0, 2)

    timeline_24h = [
        {
            "hour_label": f"{h:02d}:00",
            "baseline_kw": baseline_eval["hourly_load_kw"][h],
            "benchmark_kw": bench_gated["hourly_load_kw"][h],
            "dqn_kw": dqn_gated["hourly_load_kw"][h],
            "tariff_inr": float(tariff_arr[h]),
            "community_forecast_kw": round(float(comm_forecast[h]), 2),
        }
        for h in range(24)
    ]

    return {
        "scenario": scenario_name,
        "preset": preset_name,
        "weights": weights,
        "presets": WEIGHT_PRESETS,
        "household_base_kw": base_kw,
        "appliances_config": appliances,
        "effective_appliances": eff_appliances,
        "baseline": baseline_eval,
        "benchmark_raw": benchmark_raw,
        "dqn_raw": dqn_raw,
        "trust_gate_benchmark": trust_gate_benchmark,
        "trust_gate_dqn": trust_gate_dqn,
        "dqn_training": {
            "episodes": dqn_run["episodes"],
            "engine": dqn_run["engine"],
            "reward_curve": dqn_run["reward_curve"],
        },
        "comparison_gap": {
            "benchmark_cost_inr": bench_gated["cost_inr"],
            "dqn_cost_inr": dqn_gated["cost_inr"],
            "cost_gap_inr": cost_gap_inr,
            "cost_gap_pct": cost_gap_pct,
            "benchmark_par": bench_gated["par"],
            "dqn_par": dqn_gated["par"],
            "par_gap": par_gap,
            "benchmark_objective": round(bench_obj, 4),
            "dqn_objective": round(dqn_obj, 4),
            "objective_gap_pct": obj_gap_pct,
            "evaluated_combinations": benchmark_raw.get("evaluated_combinations", 1),
        },
        "pareto_frontier": pareto_points,
        "timeline_24h": timeline_24h,
    }
