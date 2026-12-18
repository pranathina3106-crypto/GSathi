"""Puma Optimizer (PO) for tuning MO-DQN reward weights.

Implements the published Puma Optimizer metaheuristic (Abdollahzadeh et al., 2024,
Cluster Computing): Inexperienced Phase (dual Exploration + Exploitation evaluation
to initialize F1/F2/F3 phase scores) followed by the Experienced Phase (adaptive
switching between Exploration and Exploitation operators).
"""

from __future__ import annotations

import math
from typing import Any

import numpy as np

from backend.scheduler_service import (
    WEIGHT_PRESETS,
    build_hourly_tariff_array,
    compute_single_objective,
    evaluate_schedule,
    get_effective_appliances,
    train_and_run_mo_dqn,
)


def _normalize_weights(vec: np.ndarray) -> dict[str, float]:
    clipped = np.clip(vec, 0.05, 0.85)
    s = float(np.sum(clipped))
    norm = clipped / max(s, 1e-9)
    return {
        "w_cost": round(float(norm[0]), 4),
        "w_par": round(float(norm[1]), 4),
        "w_disc": round(float(norm[2]), 4),
    }


def _evaluate_candidate_weights(
    vec: np.ndarray,
    eff_appliances: list[dict[str, Any]],
    tariff_arr: np.ndarray,
    comm_forecast: np.ndarray,
    baseline_eval: dict[str, Any],
    base_kw: float,
    target_weights: dict[str, float],
    dqn_episodes: int = 65,
    seed: int = 42,
) -> tuple[float, dict[str, Any]]:
    """Evaluate candidate MO-DQN reward weights against the target balanced objective."""
    cand_w = _normalize_weights(vec)
    run = train_and_run_mo_dqn(
        appliances=eff_appliances,
        tariff_arr=tariff_arr,
        community_forecast_kw=comm_forecast,
        baseline_eval=baseline_eval,
        weights=cand_w,
        base_kw=base_kw,
        episodes=dqn_episodes,
        seed=seed,
        max_disc=20.0,
        eps_decay=0.955,
    )
    ev = run["result"]
    fitness = compute_single_objective(ev, baseline_eval, 20.0, target_weights)
    return float(fitness), {"weights": cand_w, "eval": ev}


def _po_explore(
    pop: np.ndarray,
    fitness: np.ndarray,
    lb: np.ndarray,
    ub: np.ndarray,
    rng: np.random.Generator,
    u_prob: float = 0.2,
) -> np.ndarray:
    """Puma Optimizer Exploration operator (Abdollahzadeh et al., 2024)."""
    n_pop, dim = pop.shape
    order = np.argsort(fitness)
    sorted_pop = pop[order]
    new_pop = pop.copy()

    p_cr = u_prob
    p = (1.0 - u_prob) / max(n_pop, 1)

    for i in range(n_pop):
        cand = sorted_pop[i].copy()
        if rng.random() < 0.5:
            cand = lb + rng.random(dim) * (ub - lb)
        else:
            idxs = rng.choice(n_pop, size=min(6, n_pop), replace=False)
            a, b, c = sorted_pop[idxs[0]], sorted_pop[idxs[1 % len(idxs)]], sorted_pop[idxs[2 % len(idxs)]]
            d, e, f = sorted_pop[idxs[3 % len(idxs)]], sorted_pop[idxs[4 % len(idxs)]], sorted_pop[idxs[5 % len(idxs)]]
            g = 2.0 * rng.random() - 1.0
            y = a + g * (a - b) + g * (((a - b) - (c - d)) + ((c - d) - (e - f)))
            y = np.clip(y, lb, ub)

            j0 = int(rng.integers(0, dim))
            for j in range(dim):
                if j == j0 or rng.random() <= p_cr:
                    cand[j] = y[j]
            p_cr = min(0.95, p_cr + p)
        new_pop[i] = np.clip(cand, lb, ub)
    return new_pop


def _po_exploit(
    pop: np.ndarray,
    best_pos: np.ndarray,
    iter_idx: int,
    max_iter: int,
    lb: np.ndarray,
    ub: np.ndarray,
    rng: np.random.Generator,
) -> np.ndarray:
    """Puma Optimizer Exploitation operator (ambush & sprint strategies)."""
    n_pop, dim = pop.shape
    new_pop = np.zeros_like(pop)
    mean_pos = np.mean(pop, axis=0)
    t_ratio = float(iter_idx) / max(float(max_iter), 1.0)
    l_const = 0.9
    q_const = 0.67

    for i in range(n_pop):
        beta1 = 2.0 * rng.random()
        beta2 = rng.normal(0.0, 1.0, size=dim)
        w = rng.normal(0.0, 1.0, size=dim)
        v = rng.normal(0.0, 1.0, size=dim)
        f1 = rng.normal(0.0, 1.0, size=dim) * math.exp(2.0 - 2.0 * t_ratio)
        f2 = w * (v ** 2) * np.cos(2.0 * rng.random() * w)
        r_1 = 2.0 * rng.random() - 1.0

        s1 = rng.normal(0.0, 1.0, size=dim)
        s2 = rng.normal(0.0, 1.0, size=dim)
        vec_r = 2.0 * rng.random(dim) - 1.0
        rand_other = pop[int(rng.integers(0, n_pop))]

        if rng.random() >= 0.5:
            x_attack = (mean_pos - pop[i]) * s1 - ((-1.0) ** int(rng.integers(0, 2))) * pop[i]
            x_new = (best_pos + (f1 * np.exp(rng.random()) * s2 * x_attack)) / (1.0 + beta1 * 0.25)
            if rng.random() >= l_const:
                x_new = best_pos + beta2 * (rand_other - pop[i])
        else:
            if rng.random() >= q_const:
                x_new = (
                    (f1 * vec_r * (best_pos - pop[i]))
                    + f2 * (1.0 - vec_r) * (rand_other - pop[i])
                )
                x_new = pop[i] + 0.5 * x_new
            else:
                x_new = best_pos * (1.0 + 0.1 * r_1) - pop[i] * 0.1

        new_pop[i] = np.clip(x_new, lb, ub)
    return new_pop


def run_puma_optimizer_for_dqn(
    appliances: list[dict[str, Any]],
    scenario_name: str,
    target_preset_name: str,
    tariff_tiers: list[dict[str, Any]],
    forecast_payload: dict[str, Any],
    pop_size: int = 5,
    max_iter: int = 7,
    seed: int = 42,
) -> dict[str, Any]:
    """Run published Puma Optimizer to tune MO-DQN reward weights (w_cost, w_par, w_disc)."""
    if target_preset_name not in WEIGHT_PRESETS:
        raise ValueError(f"Unknown preset '{target_preset_name}'.")

    target_weights = WEIGHT_PRESETS[target_preset_name]
    eff_appliances, base_kw = get_effective_appliances(appliances, scenario_name)
    tariff_arr = build_hourly_tariff_array(tariff_tiers)
    points = forecast_payload.get("points", [])
    comm_forecast = np.array([float(p["predicted_kw"]) for p in points], dtype=float)
    if len(comm_forecast) != 24:
        comm_forecast = np.full(24, 18.0, dtype=float)

    baseline_starts = {a["id"]: int(a["usual_start"]) % 24 for a in eff_appliances}
    baseline_eval = evaluate_schedule(baseline_starts, eff_appliances, tariff_arr, comm_forecast, base_kw)

    rng = np.random.default_rng(seed)
    dim = 3
    lb = np.full(dim, 0.05, dtype=float)
    ub = np.full(dim, 0.85, dtype=float)

    # Initialize population including the target preset as one anchor puma
    pop = lb + rng.random((pop_size, dim)) * (ub - lb)
    pop[0] = np.array([target_weights["w_cost"], target_weights["w_par"], target_weights["w_disc"]], dtype=float)

    fitness = np.zeros(pop_size, dtype=float)
    for i in range(pop_size):
        fitness[i], _ = _evaluate_candidate_weights(
            pop[i], eff_appliances, tariff_arr, comm_forecast, baseline_eval, base_kw, target_weights, seed=seed
        )

    best_idx = int(np.argmin(fitness))
    best_pos = pop[best_idx].copy()
    best_fit = float(fitness[best_idx])

    # PO phase scoring hyperparameters (PF1, PF2, PF3)
    pf1, pf2, pf3 = 0.5, 0.5, 0.3
    mega_explore = 0.99
    mega_exploit = 0.99
    unselected = [1, 1]  # [explore_unselected, exploit_unselected]
    seq_cost_explore: list[float] = []
    seq_cost_exploit: list[float] = []
    seq_time_explore: list[float] = []
    seq_time_exploit: list[float] = []

    convergence: list[dict[str, Any]] = []
    inexperienced_iters = min(3, max_iter)

    # Phase 1: Inexperienced Phase (both Explore and Exploit run to calibrate phase scores)
    for it in range(1, inexperienced_iters + 1):
        prev_best_explore = best_fit
        pop_exp = _po_explore(pop, fitness, lb, ub, rng)
        fit_exp = np.array(
            [
                _evaluate_candidate_weights(
                    pop_exp[i], eff_appliances, tariff_arr, comm_forecast, baseline_eval, base_kw, target_weights, seed=seed
                )[0]
                for i in range(pop_size)
            ],
            dtype=float,
        )

        prev_best_exploit = best_fit
        pop_ext = _po_exploit(pop, best_pos, it, max_iter, lb, ub, rng)
        fit_ext = np.array(
            [
                _evaluate_candidate_weights(
                    pop_ext[i], eff_appliances, tariff_arr, comm_forecast, baseline_eval, base_kw, target_weights, seed=seed
                )[0]
                for i in range(pop_size)
            ],
            dtype=float,
        )

        # Merge best individuals across both candidate pools
        comb_pop = np.vstack([pop, pop_exp, pop_ext])
        comb_fit = np.concatenate([fitness, fit_exp, fit_ext])
        top_idx = np.argsort(comb_fit)[:pop_size]
        pop = comb_pop[top_idx]
        fitness = comb_fit[top_idx]

        if float(fitness[0]) < best_fit:
            best_fit = float(fitness[0])
            best_pos = pop[0].copy()

        seq_cost_explore.append(abs(prev_best_explore - float(np.min(fit_exp))))
        seq_cost_exploit.append(abs(prev_best_exploit - float(np.min(fit_ext))))
        seq_time_explore.append(float(it))
        seq_time_exploit.append(float(it))

        convergence.append(
            {
                "iteration": it,
                "phase": "Inexperienced (Explore+Exploit)",
                "best_objective": round(best_fit, 4),
                "tuned_weights": _normalize_weights(best_pos),
            }
        )

    f1_explore = pf1 * (seq_cost_explore[0] / max(seq_time_explore[0], 1.0))
    f1_exploit = pf1 * (seq_cost_exploit[0] / max(seq_time_exploit[0], 1.0))
    f2_explore = pf2 * sum(seq_cost_explore) / max(sum(seq_time_explore), 1.0)
    f2_exploit = pf2 * sum(seq_cost_exploit) / max(sum(seq_time_exploit), 1.0)
    score_explore = (mega_explore * f1_explore) + (mega_explore * f2_explore)
    score_exploit = (mega_exploit * f1_exploit) + (mega_exploit * f2_exploit)

    # Phase 2: Experienced Phase (adaptive phase switching)
    for it in range(inexperienced_iters + 1, max_iter + 1):
        prev_best = best_fit
        if score_explore >= score_exploit:
            phase_name = "Experienced (Exploration)"
            cand_pop = _po_explore(pop, fitness, lb, ub, rng)
            selected_explore = True
            unselected[0] = 1
            unselected[1] += 1
            mega_explore = 0.99
            mega_exploit = max(0.01, mega_exploit - 0.01)
        else:
            phase_name = "Experienced (Exploitation)"
            cand_pop = _po_exploit(pop, best_pos, it, max_iter, lb, ub, rng)
            selected_explore = False
            unselected[1] = 1
            unselected[0] += 1
            mega_exploit = 0.99
            mega_explore = max(0.01, mega_explore - 0.01)

        cand_fit = np.array(
            [
                _evaluate_candidate_weights(
                    cand_pop[i], eff_appliances, tariff_arr, comm_forecast, baseline_eval, base_kw, target_weights, seed=seed
                )[0]
                for i in range(pop_size)
            ],
            dtype=float,
        )

        # Greedy replacement per individual
        improved = cand_fit < fitness
        pop[improved] = cand_pop[improved]
        fitness[improved] = cand_fit[improved]

        cur_min = float(np.min(fitness))
        if cur_min < best_fit:
            best_fit = cur_min
            best_pos = pop[int(np.argmin(fitness))].copy()

        delta = abs(prev_best - float(np.min(cand_fit)))
        if selected_explore:
            f1_explore = pf1 * (delta / max(float(it), 1.0))
            f2_explore = pf2 * ((delta + sum(seq_cost_explore)) / max(float(it), 1.0))
            score_explore = mega_explore * f1_explore + mega_explore * f2_explore
            score_exploit = max(0.0, score_exploit - pf3 * unselected[1])
        else:
            f1_exploit = pf1 * (delta / max(float(it), 1.0))
            f2_exploit = pf2 * ((delta + sum(seq_cost_exploit)) / max(float(it), 1.0))
            score_exploit = mega_exploit * f1_exploit + mega_exploit * f2_exploit
            score_explore = max(0.0, score_explore - pf3 * unselected[0])

        convergence.append(
            {
                "iteration": it,
                "phase": phase_name,
                "best_objective": round(best_fit, 4),
                "tuned_weights": _normalize_weights(best_pos),
            }
        )

    tuned_w = _normalize_weights(best_pos)

    # Run full 220-episode MO-DQN with the PO-tuned reward weights
    final_dqn = train_and_run_mo_dqn(
        appliances=eff_appliances,
        tariff_arr=tariff_arr,
        community_forecast_kw=comm_forecast,
        baseline_eval=baseline_eval,
        weights=tuned_w,
        base_kw=base_kw,
        episodes=220,
        seed=seed,
        max_disc=20.0,
    )
    final_ev = final_dqn["result"]
    final_target_obj = compute_single_objective(final_ev, baseline_eval, 20.0, target_weights)

    return {
        "algorithm": "Puma Optimizer (Abdollahzadeh et al., 2024)",
        "target_preset": target_preset_name,
        "target_weights": target_weights,
        "tuned_weights": tuned_w,
        "pop_size": pop_size,
        "max_iter": max_iter,
        "final_score_explore": round(score_explore, 4),
        "final_score_exploit": round(score_exploit, 4),
        "tuned_dqn_result": {
            "cost_inr": final_ev["cost_inr"],
            "peak_kw": final_ev["peak_kw"],
            "par": final_ev["par"],
            "discomfort_hours": final_ev["discomfort_hours"],
            "target_objective_loss": round(final_target_obj, 4),
            "starts": final_ev["starts"],
        },
        "convergence": convergence,
    }
