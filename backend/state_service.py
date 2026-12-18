"""Single shared application state for GridSathi (Stages 1–4: Full Platform)."""

from __future__ import annotations

import copy
import json
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from backend.data_service import (
    DEFAULT_TARIFF_TIERS,
    DatasetBundle,
    get_tariff_rate_for_hour,
    inspect_kaggle_india_dir,
    load_local_kaggle_india_csv,
    load_or_create_synthetic,
    parse_uploaded_csv,
    validate_tariff_tiers,
)
from backend.report_service import (
    build_csv_report,
    build_dynamic_observations,
    build_json_report,
    build_markdown_report,
    build_pdf_report,
)
from backend.forecast_service import (
    SCENARIO_DEFS,
    TrainedForecastModel,
    generate_next_24h_forecast,
    train_and_calibrate,
)
from backend.grid_service import simulate_ev_fleet, simulate_pv_battery
from backend.health_service import (
    DEFAULT_MONTHLY_BUDGET_INR,
    compute_energy_health_score,
    run_budget_sentinel,
    run_isolation_forest_audit,
)
from backend.puma_optimizer import run_puma_optimizer_for_dqn
from backend.rebound_service import run_community_rebound_guard
from backend.scada_service import ScadaRelayController, run_2x2_factorial_anova
from backend.scheduler_service import (
    DEFAULT_APPLIANCES,
    WEIGHT_PRESETS,
    apply_trust_gate,
    build_hourly_tariff_array,
    compute_single_objective,
    get_effective_appliances,
    run_stage2_pipeline,
    validate_appliances,
)

SYNOPSIS_REFERENCE_VALUES = {
    "label": "Synopsis reference values (literature benchmarks — not measured on this dataset)",
    "items": [
        {"metric": "Forecast R² (Chen et al., 2024)", "value": "0.9702", "note": "Substation feeder XGBoost + SHAP"},
        {"metric": "Forecast MAPE (Chen et al., 2024)", "value": "3.42%", "note": "RMSE 14.82 kW on feeder"},
        {"metric": "PAR Reduction (Mnassri et al., 2025)", "value": "69.8%", "note": "MO-DQN + Puma Optimizer (3.82 → 1.15)"},
        {"metric": "SCADA Chiller F-stat (Sriamad & Nangtin, 2025)", "value": "F = 372.24", "note": "vs F_crit = 4.41 (p < 0.001)"},
        {"metric": "EV Feeder Voltage Drop (Johnsi Rani et al., 2025)", "value": "≤ 2.8%", "note": "IEEE-519 5% outer limit; ±0.04 Hz"},
    ],
}


class GridSathiState:
    """Holds single shared backend state so all pages see identical scenario & model outputs."""

    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self.data_dir = project_root / "data"
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.history_path = self.data_dir / "decision_history.json"
        if not self.history_path.exists():
            self.history_path.write_text("[]", encoding="utf-8")

        self.scenario: str = "Normal Day"
        self.uncertainty_pct_threshold: float = 15.0
        self.tariff_tiers: list[dict[str, Any]] = copy.deepcopy(DEFAULT_TARIFF_TIERS)
        self.appliances: list[dict[str, Any]] = copy.deepcopy(DEFAULT_APPLIANCES)
        self.scheduler_preset: str = "Balanced"
        self.dqn_seed: int = 42
        self.rebound_penalty_weight: float = 12.0
        self.rebound_capacity_kw: float | None = None
        self.scada_controller = ScadaRelayController()
        self.ev_count_override: int | None = None
        self.pv_config: dict[str, float] = {
            "pv_kwp": 4.8,
            "battery_kwh": 10.2,
            "round_trip_eff": 0.90,
            "system_cost_inr": 320000.0,
            "battery_cost_inr": 120000.0,
        }
        self.monthly_budget_inr: float = DEFAULT_MONTHLY_BUDGET_INR

        kaggle_bundle = None
        try:
            kaggle_bundle = load_local_kaggle_india_csv(self.data_dir)
        except Exception:
            kaggle_bundle = None

        self.bundle: DatasetBundle = kaggle_bundle or load_or_create_synthetic(self.data_dir)
        self.model: TrainedForecastModel = train_and_calibrate(self.bundle)
        self.cached_forecast: dict[str, Any] = self._compute_forecast()
        self.decision_history: list[dict[str, Any]] = self._load_decision_history()
        self.cached_scheduler: dict[str, Any] = self._compute_scheduler()
        self.cached_rebound: dict[str, Any] = self._compute_rebound()
        self.cached_scada_anova: dict[str, Any] = self._compute_scada_anova()
        self.cached_grid: dict[str, Any] = self._compute_grid()
        self.cached_anomalies: dict[str, Any] = self._compute_anomalies()
        self.cached_health: dict[str, Any] = self._compute_health()
        self.cached_puma: dict[str, Any] | None = None
        self.active_decision: dict[str, Any] | None = None

    def _load_decision_history(self) -> list[dict[str, Any]]:
        try:
            raw = json.loads(self.history_path.read_text(encoding="utf-8"))
            return raw if isinstance(raw, list) else []
        except Exception:
            return []

    def _save_decision_history(self) -> None:
        self.history_path.write_text(json.dumps(self.decision_history, indent=2), encoding="utf-8")

    def _compute_forecast(self) -> dict[str, Any]:
        return generate_next_24h_forecast(
            bundle=self.bundle,
            model=self.model,
            scenario_name=self.scenario,
            tariff_tiers=self.tariff_tiers,
            uncertainty_pct_threshold=self.uncertainty_pct_threshold,
        )

    def _compute_scheduler(self) -> dict[str, Any]:
        return run_stage2_pipeline(
            appliances=self.appliances,
            scenario_name=self.scenario,
            preset_name=self.scheduler_preset,
            tariff_tiers=self.tariff_tiers,
            forecast_payload=self.cached_forecast,
            dqn_seed=self.dqn_seed,
        )

    def _compute_rebound(self) -> dict[str, Any]:
        return run_community_rebound_guard(
            scenario_name=self.scenario,
            tariff_tiers=self.tariff_tiers,
            peak_penalty_weight=self.rebound_penalty_weight,
            transformer_capacity_kw=self.rebound_capacity_kw,
        )

    def _compute_scada_anova(self) -> dict[str, Any]:
        return run_2x2_factorial_anova(scenario_name=self.scenario)

    def _effective_ev_count(self) -> int:
        if self.ev_count_override is not None:
            return int(self.ev_count_override)
        return 65 if self.scenario == "EV Charging Rush" else 35

    def _compute_grid(self) -> dict[str, Any]:
        comm_forecast = [float(p["predicted_kw"]) for p in self.cached_forecast.get("points", [])]
        household_load = self.cached_scheduler["trust_gate_dqn"]["safe_schedule"]["hourly_load_kw"]
        ev_fleet = simulate_ev_fleet(
            num_evs=self._effective_ev_count(),
            scenario_name=self.scenario,
            tariff_tiers=self.tariff_tiers,
            community_forecast_kw=comm_forecast,
        )
        pv_battery = simulate_pv_battery(
            scenario_name=self.scenario,
            tariff_tiers=self.tariff_tiers,
            household_hourly_kw=household_load,
            pv_kwp=self.pv_config["pv_kwp"],
            battery_kwh=self.pv_config["battery_kwh"],
            round_trip_eff=self.pv_config["round_trip_eff"],
            system_cost_inr=self.pv_config["system_cost_inr"],
            battery_cost_inr=self.pv_config["battery_cost_inr"],
        )
        return {"ev_fleet": ev_fleet, "pv_battery": pv_battery}

    def _compute_anomalies(self) -> dict[str, Any]:
        return run_isolation_forest_audit(bundle=self.bundle, tariff_tiers=self.tariff_tiers)

    def _compute_health(self) -> dict[str, Any]:
        budget = run_budget_sentinel(
            scenario_name=self.scenario,
            monthly_budget_inr=self.monthly_budget_inr,
            tariff_tiers=self.tariff_tiers,
            scheduler_payload=self.cached_scheduler,
            effective_appliances=self.cached_scheduler["effective_appliances"],
        )
        health_score = compute_energy_health_score(
            scheduler_payload=self.cached_scheduler,
            rebound_payload=self.cached_rebound,
            grid_pv_payload=self.cached_grid["pv_battery"],
            budget_payload=budget,
            anomaly_payload=self.cached_anomalies,
            tariff_tiers=self.tariff_tiers,
        )
        return {
            "budget": budget,
            "anomalies": self.cached_anomalies,
            "health_score": health_score,
        }

    def get_simulated_time_str(self) -> str:
        last_ts = pd.to_datetime(self.bundle.df["timestamp"].iloc[-1])
        sim_hour = int(SCENARIO_DEFS[self.scenario]["simulated_hour"])
        sim_ts = (last_ts + pd.Timedelta(days=1)).replace(hour=sim_hour, minute=0, second=0)
        return sim_ts.strftime("%Y-%m-%d %H:%M IST")

    def get_shared_meta(self) -> dict[str, Any]:
        sim_hour = int(SCENARIO_DEFS[self.scenario]["simulated_hour"])
        active_rate, active_tier = get_tariff_rate_for_hour(sim_hour, self.tariff_tiers)
        return {
            "stage": 6,
            "stage_label": "Stage 6: All Layers Live — Forecast, Scheduler/Trust Gate, Puma Optimizer, Rebound Guard, SCADA, EV/PV/BESS, Budget, Health & Validation Exports",
            "scenario": self.scenario,
            "scenarios": list(SCENARIO_DEFS.keys()),
            "scenario_details": SCENARIO_DEFS[self.scenario],
            "scheduler_preset": self.scheduler_preset,
            "scheduler_presets": list(WEIGHT_PRESETS.keys()),
            "simulated_time": self.get_simulated_time_str(),
            "simulated_hour": sim_hour,
            "active_tariff_inr": active_rate,
            "active_tariff_tier": active_tier,
            "tariff_tiers": self.tariff_tiers,
            "tariff_note": "Illustrative demo Time-of-Day tariff (editable)",
            "data_source_type": self.bundle.source_type,
            "data_source_label": self.bundle.source_label,
            "row_count": int(len(self.bundle.df)),
            "preprocessing_report": self.bundle.preprocessing_report,
            "date_range": {
                "start": pd.to_datetime(self.bundle.df["timestamp"].iloc[0]).strftime("%Y-%m-%d %H:%M"),
                "end": pd.to_datetime(self.bundle.df["timestamp"].iloc[-1]).strftime("%Y-%m-%d %H:%M"),
            },
            "uncertainty_pct_threshold": self.uncertainty_pct_threshold,
            "train_temp_range_c": [self.model.train_temp_min, self.model.train_temp_max],
            "currency": {"code": "INR", "symbol": "₹"},
            "kaggle_india": {
                "local_drop_folder": str(self.data_dir / "kaggle_india"),
                "scan": inspect_kaggle_india_dir(self.data_dir),
                "recommended_datasets": [
                    {
                        "name": "Delhi 5-Minute Electricity Demand for Forecasting",
                        "url": "https://www.kaggle.com/datasets/116-6069",
                        "columns": "datetime, Power demand, temp (auto-resampled to hourly)",
                    },
                    {
                        "name": "Hourly Load India - Electrical Load Forecasting (Grid-India)",
                        "url": "https://www.kaggle.com/datasets/7643005",
                        "columns": "timestamp/datetime, regional/national load, temp",
                    },
                ],
            },
            "ml_runtime": {
                "forecaster": "xgboost.train (native Booster + DMatrix)",
                "note": "scikit-learn blocked by Windows Application Control (murmurhash.pyd); metrics & conformal quantiles computed in pure NumPy.",
            },
        }

    def get_overview_payload(self) -> dict[str, Any]:
        f = self.cached_forecast
        m = self.model.metrics
        meta = self.get_shared_meta()

        # Recent 24h observed vs next 24h forecast summary
        recent_24 = self.bundle.df.iloc[-24:].copy()
        recent_avg_kw = round(float(recent_24["load_kw"].mean()), 3)
        recent_peak_kw = round(float(recent_24["load_kw"].max()), 3)
        temps = [p["temperature_c"] for p in f["points"]]

        # Illustrative feeder estimated daily energy & cost (for community demand signal visibility)
        next_24h_kwh = round(sum(p["predicted_kw"] for p in f["points"]), 2)
        next_24h_tariff_cost_inr = round(
            sum(p["predicted_kw"] * p["tariff_inr"] for p in f["points"]), 2
        )

        return {
            "meta": meta,
            "kpis": {
                "next_24h_peak_kw": f["peak_kw"],
                "next_24h_peak_hour": f["peak_hour"],
                "next_24h_avg_kw": f["avg_kw"],
                "next_24h_feeder_par": f["feeder_par"],
                "next_24h_energy_kwh": next_24h_kwh,
                "next_24h_feeder_cost_inr": next_24h_tariff_cost_inr,
                "recent_24h_avg_kw": recent_avg_kw,
                "recent_24h_peak_kw": recent_peak_kw,
                "temp_min_c": round(min(temps), 1),
                "temp_max_c": round(max(temps), 1),
                "measured_r2": m["r2"],
                "measured_mape": m["mape"],
                "measured_mape_valid": m.get("mape_valid", True),
                "measured_coverage_pct": m["coverage_pct"],
                "high_uncertainty_any": f["high_uncertainty_any"],
                "high_uncertainty_count": f["high_uncertainty_count"],
                "injected_anomalies_count": len(self.bundle.injected_anomalies),
            },
            "next_24h_forecast": f,
            "synopsis_reference": SYNOPSIS_REFERENCE_VALUES,
        }

    def get_forecast_payload(self, test_window_hours: int = 168) -> dict[str, Any]:
        window = max(24, min(int(test_window_hours), len(self.model.test_frame)))
        tail_df = self.model.test_frame.iloc[-window:].copy()
        test_series = [
            {
                "timestamp": pd.to_datetime(row["timestamp"]).strftime("%m-%d %H:%M"),
                "actual_kw": round(float(row["load_kw"]), 3),
                "predicted_kw": float(row["predicted_kw"]),
                "lower_kw": float(row["lower_kw"]),
                "upper_kw": float(row["upper_kw"]),
                "temperature_c": float(row["temperature_c"]),
            }
            for _, row in tail_df.iterrows()
        ]
        return {
            "meta": self.get_shared_meta(),
            "metrics": self.model.metrics,
            "split_counts": self.model.split_counts,
            "train_temp_range_c": [self.model.train_temp_min, self.model.train_temp_max],
            "next_24h_forecast": self.cached_forecast,
            "test_actual_vs_predicted": test_series,
            "test_window_hours": window,
            "hourly_conformal_table": self.model.hourly_conformal_table,
            "feature_importance": self.model.feature_importance,
            "synopsis_reference": SYNOPSIS_REFERENCE_VALUES,
        }

    def _refresh_stage4_derived(self) -> None:
        self.cached_scada_anova = self._compute_scada_anova()
        self.cached_grid = self._compute_grid()
        self.cached_health = self._compute_health()

    def set_scenario(self, scenario_name: str) -> dict[str, Any]:
        if scenario_name not in SCENARIO_DEFS:
            raise ValueError(f"Unknown scenario '{scenario_name}'. Valid: {list(SCENARIO_DEFS.keys())}")
        self.scenario = scenario_name
        self.cached_forecast = self._compute_forecast()
        self.cached_scheduler = self._compute_scheduler()
        self.cached_rebound = self._compute_rebound()
        self._refresh_stage4_derived()
        self.cached_puma = None
        self.active_decision = None
        return self.get_shared_meta()

    def set_uncertainty_threshold(self, pct: float) -> dict[str, Any]:
        val = float(pct)
        if not (1.0 <= val <= 100.0):
            raise ValueError("Uncertainty threshold must be between 1% and 100%.")
        self.uncertainty_pct_threshold = round(val, 1)
        self.cached_forecast = self._compute_forecast()
        self.cached_scheduler = self._compute_scheduler()
        self._refresh_stage4_derived()
        self.cached_puma = None
        self.active_decision = None
        return self.get_shared_meta()

    def update_tariff(self, tiers: list[dict[str, Any]]) -> dict[str, Any]:
        self.tariff_tiers = validate_tariff_tiers(tiers)
        self.cached_forecast = self._compute_forecast()
        self.cached_scheduler = self._compute_scheduler()
        self.cached_rebound = self._compute_rebound()
        self.cached_anomalies = self._compute_anomalies()
        self._refresh_stage4_derived()
        self.cached_puma = None
        self.active_decision = None
        return self.get_shared_meta()

    def upload_csv(self, csv_text: str, filename: str) -> dict[str, Any]:
        new_bundle = parse_uploaded_csv(
            csv_text=csv_text,
            filename=filename,
            save_path=self.data_dir / "uploaded_demand.csv",
        )
        new_model = train_and_calibrate(new_bundle)
        self.bundle = new_bundle
        self.model = new_model
        self.cached_forecast = self._compute_forecast()
        self.cached_scheduler = self._compute_scheduler()
        self.cached_anomalies = self._compute_anomalies()
        self._refresh_stage4_derived()
        self.cached_puma = None
        self.active_decision = None
        return self.get_shared_meta()

    def get_datasets_info(self) -> dict[str, Any]:
        return {
            "active": {
                "source_type": self.bundle.source_type,
                "source_label": self.bundle.source_label,
                "row_count": int(len(self.bundle.df)),
                "preprocessing_report": self.bundle.preprocessing_report,
            },
            "kaggle_india": inspect_kaggle_india_dir(self.data_dir),
        }

    def load_kaggle_dataset(self, filename: str | None = None) -> dict[str, Any]:
        loaded = load_local_kaggle_india_csv(self.data_dir, filename=filename)
        if loaded is None:
            raise ValueError(
                "No CSV datasets found in data/kaggle_india/. Place an Indian electricity CSV file there or upload via CSV Upload."
            )
        new_model = train_and_calibrate(loaded)
        self.bundle = loaded
        self.model = new_model
        self.cached_forecast = self._compute_forecast()
        self.cached_scheduler = self._compute_scheduler()
        self.cached_anomalies = self._compute_anomalies()
        self._refresh_stage4_derived()
        self.cached_puma = None
        self.active_decision = None
        return self.get_shared_meta()

    def reset(self, reset_data: bool = False) -> dict[str, Any]:
        self.scenario = "Normal Day"
        self.uncertainty_pct_threshold = 15.0
        self.tariff_tiers = copy.deepcopy(DEFAULT_TARIFF_TIERS)
        self.appliances = copy.deepcopy(DEFAULT_APPLIANCES)
        self.scheduler_preset = "Balanced"
        self.dqn_seed = 42
        self.rebound_penalty_weight = 12.0
        self.rebound_capacity_kw = None
        self.ev_count_override = None
        self.pv_config = {
            "pv_kwp": 4.8,
            "battery_kwh": 10.2,
            "round_trip_eff": 0.90,
            "system_cost_inr": 320000.0,
            "battery_cost_inr": 120000.0,
        }
        self.monthly_budget_inr = DEFAULT_MONTHLY_BUDGET_INR
        self.scada_controller.reset()
        if reset_data and self.bundle.source_type != "synthetic":
            self.bundle = load_or_create_synthetic(self.data_dir)
            self.model = train_and_calibrate(self.bundle)
        self.cached_forecast = self._compute_forecast()
        self.cached_scheduler = self._compute_scheduler()
        self.cached_rebound = self._compute_rebound()
        self.cached_anomalies = self._compute_anomalies()
        self._refresh_stage4_derived()
        self.cached_puma = None
        self.active_decision = None
        return self.get_shared_meta()

    def get_rebound_payload(self) -> dict[str, Any]:
        return {
            "meta": self.get_shared_meta(),
            "rebound": self.cached_rebound,
        }

    def run_rebound(
        self,
        peak_penalty_weight: float | None = None,
        transformer_capacity_kw: float | None = None,
        reset_capacity_default: bool = False,
    ) -> dict[str, Any]:
        if peak_penalty_weight is not None:
            w = float(peak_penalty_weight)
            if not (0.0 <= w <= 100.0):
                raise ValueError("Peak penalty weight must be between 0 and 100.")
            self.rebound_penalty_weight = round(w, 2)
        if reset_capacity_default:
            self.rebound_capacity_kw = None
        elif transformer_capacity_kw is not None:
            c = float(transformer_capacity_kw)
            if not (50.0 <= c <= 600.0):
                raise ValueError("Transformer capacity must be between 50 and 600 kW.")
            self.rebound_capacity_kw = round(c, 1)
        self.cached_rebound = self._compute_rebound()
        return self.get_rebound_payload()

    def get_scheduler_payload(self) -> dict[str, Any]:
        return {
            "meta": self.get_shared_meta(),
            "scheduler": self.cached_scheduler,
            "puma_tuning": self.cached_puma,
            "active_decision": self.active_decision,
            "decision_history": list(reversed(self.decision_history))[:50],
        }

    def run_scheduler(
        self,
        preset: str | None = None,
        dqn_seed: int | None = None,
    ) -> dict[str, Any]:
        if preset is not None:
            if preset not in WEIGHT_PRESETS:
                raise ValueError(f"Unknown preset '{preset}'. Valid: {list(WEIGHT_PRESETS.keys())}")
            self.scheduler_preset = preset
        if dqn_seed is not None:
            self.dqn_seed = int(dqn_seed)
        self.cached_scheduler = self._compute_scheduler()
        self._refresh_stage4_derived()
        self.cached_puma = None
        self.active_decision = None
        return self.get_scheduler_payload()

    def update_appliances(self, appliances: list[dict[str, Any]]) -> dict[str, Any]:
        self.appliances = validate_appliances(appliances)
        self.cached_scheduler = self._compute_scheduler()
        self._refresh_stage4_derived()
        self.cached_puma = None
        self.active_decision = None
        return self.get_scheduler_payload()

    def run_puma_tuning(
        self,
        target_preset: str | None = None,
        pop_size: int = 5,
        max_iter: int = 7,
        seed: int | None = None,
    ) -> dict[str, Any]:
        preset = target_preset or self.scheduler_preset
        if preset not in WEIGHT_PRESETS:
            raise ValueError(f"Unknown preset '{preset}'. Valid: {list(WEIGHT_PRESETS.keys())}")
        if preset != self.scheduler_preset:
            self.scheduler_preset = preset
            self.cached_scheduler = self._compute_scheduler()
            self._refresh_stage4_derived()
            self.active_decision = None

        n_pop = int(pop_size)
        n_iter = int(max_iter)
        if not (3 <= n_pop <= 12):
            raise ValueError("Puma population size must be between 3 and 12.")
        if not (4 <= n_iter <= 15):
            raise ValueError("Puma max iterations must be between 4 and 15.")
        use_seed = self.dqn_seed if seed is None else int(seed)

        po_res = run_puma_optimizer_for_dqn(
            appliances=self.appliances,
            scenario_name=self.scenario,
            target_preset_name=preset,
            tariff_tiers=self.tariff_tiers,
            forecast_payload=self.cached_forecast,
            pop_size=n_pop,
            max_iter=n_iter,
            seed=use_seed,
        )

        eff_apps, base_kw = get_effective_appliances(self.appliances, self.scenario)
        tariff_arr = build_hourly_tariff_array(self.tariff_tiers)
        points = self.cached_forecast.get("points", [])
        comm_forecast = np.array([float(p["predicted_kw"]) for p in points], dtype=float)
        if len(comm_forecast) != 24:
            comm_forecast = np.full(24, 18.0, dtype=float)

        high_unc = bool(self.cached_forecast.get("high_uncertainty_any", False))
        flagged = self.cached_forecast.get("flagged_hours", [])
        unc_reasons = [f"{fh['hour_label']}: {'; '.join(fh['reasons'])}" for fh in flagged[:4]] if flagged else []

        trust_gate_puma = apply_trust_gate(
            po_res["tuned_dqn_result"]["starts"],
            eff_apps,
            tariff_arr,
            comm_forecast,
            high_uncertainty_any=high_unc,
            uncertainty_reasons=unc_reasons,
            base_kw=base_kw,
        )

        baseline_eval = self.cached_scheduler["baseline"]
        dqn_gated = self.cached_scheduler["trust_gate_dqn"]["safe_schedule"]
        bench_gated = self.cached_scheduler["trust_gate_benchmark"]["safe_schedule"]
        puma_gated = trust_gate_puma["safe_schedule"]
        target_weights = WEIGHT_PRESETS[preset]

        puma_obj = compute_single_objective(puma_gated, baseline_eval, 20.0, target_weights)
        dqn_obj = compute_single_objective(dqn_gated, baseline_eval, 20.0, target_weights)
        bench_obj = compute_single_objective(bench_gated, baseline_eval, 20.0, target_weights)

        po_res["scenario"] = self.scenario
        po_res["seed"] = use_seed
        po_res["trust_gate_puma"] = trust_gate_puma
        po_res["comparison"] = {
            "puma_cost_inr": puma_gated["cost_inr"],
            "puma_peak_kw": puma_gated["peak_kw"],
            "puma_par": puma_gated["par"],
            "puma_discomfort_hours": puma_gated["discomfort_hours"],
            "cost_diff_vs_dqn_inr": round(puma_gated["cost_inr"] - dqn_gated["cost_inr"], 2),
            "par_diff_vs_dqn": round(puma_gated["par"] - dqn_gated["par"], 3),
            "objective_diff_vs_dqn_pct": round(((puma_obj - dqn_obj) / max(dqn_obj, 1e-6)) * 100.0, 2),
            "objective_gap_vs_benchmark_pct": round(((puma_obj - bench_obj) / max(bench_obj, 1e-6)) * 100.0, 2),
            "cost_gap_vs_benchmark_inr": round(puma_gated["cost_inr"] - bench_gated["cost_inr"], 2),
        }
        self.cached_puma = po_res
        return self.get_scheduler_payload()

    def submit_scheduler_decision(
        self,
        choice: str,
        source: str = "dqn",
        edited_starts: dict[str, int] | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        norm_choice = (choice or "").strip().lower()
        choice_map = {"accept": "Accepted", "accepted": "Accepted", "reject": "Rejected", "rejected": "Rejected", "edit": "Edited", "edited": "Edited"}
        if norm_choice not in choice_map:
            raise ValueError("Choice must be 'Accept', 'Reject', or 'Edit'.")
        final_choice = choice_map[norm_choice]

        src = (source or "dqn").strip().lower()
        if src not in ("dqn", "benchmark", "puma"):
            raise ValueError("Source must be 'dqn', 'benchmark', or 'puma'.")

        sched = self.cached_scheduler
        baseline = sched["baseline"]
        eff_apps, base_kw = get_effective_appliances(self.appliances, self.scenario)
        tariff_arr = build_hourly_tariff_array(self.tariff_tiers)
        points = self.cached_forecast.get("points", [])
        comm_forecast = np.array([float(p["predicted_kw"]) for p in points], dtype=float)
        if len(comm_forecast) != 24:
            comm_forecast = np.full(24, 18.0, dtype=float)

        high_unc = bool(self.cached_forecast.get("high_uncertainty_any", False))
        flagged = self.cached_forecast.get("flagged_hours", [])
        unc_reasons = [f"{fh['hour_label']}: {'; '.join(fh['reasons'])}" for fh in flagged[:4]] if flagged else []

        if final_choice == "Accepted":
            if src == "puma":
                if not self.cached_puma or "trust_gate_puma" not in self.cached_puma:
                    raise ValueError("Run Puma Optimizer tuning first before accepting a Puma-tuned schedule.")
                gated = self.cached_puma["trust_gate_puma"]
                source_label = "MO-DQN + Puma"
            elif src == "dqn":
                gated = sched["trust_gate_dqn"]
                source_label = "MO-DQN"
            else:
                gated = sched["trust_gate_benchmark"]
                source_label = "Benchmark"
        elif final_choice == "Rejected":
            baseline_starts = {a["id"]: int(a["usual_start"]) % 24 for a in eff_apps}
            gated = apply_trust_gate(
                baseline_starts,
                eff_apps,
                tariff_arr,
                comm_forecast,
                high_uncertainty_any=high_unc,
                uncertainty_reasons=unc_reasons,
                base_kw=base_kw,
            )
            source_label = "Baseline"
        else:
            if not edited_starts:
                raise ValueError("edited_starts is required when choice is 'Edit'.")
            gated = apply_trust_gate(
                {str(k): int(v) % 24 for k, v in edited_starts.items()},
                eff_apps,
                tariff_arr,
                comm_forecast,
                high_uncertainty_any=high_unc,
                uncertainty_reasons=unc_reasons,
                base_kw=base_kw,
            )
            source_label = "User Edit"

        after = gated["safe_schedule"]

        # Couple Scheduler AC switching with SCADA relay dwell & wear interlock
        ac_app = next((a for a in eff_apps if a["id"] == "ac"), None)
        scada_ac_check = {"passed": True, "switched": False, "reason": "No AC appliance in configuration."}
        if ac_app and final_choice in ("Accepted", "Edited"):
            usual_ac = int(ac_app["usual_start"]) % 24
            target_ac = int(after["starts"].get("ac", usual_ac)) % 24
            scada_ac_check = self.scada_controller.check_scheduler_ac_dispatch(usual_ac, target_ac)
            if not scada_ac_check["passed"]:
                reverted_starts = dict(after["starts"])
                reverted_starts["ac"] = usual_ac
                gated = apply_trust_gate(
                    reverted_starts,
                    eff_apps,
                    tariff_arr,
                    comm_forecast,
                    high_uncertainty_any=high_unc,
                    uncertainty_reasons=unc_reasons,
                    base_kw=base_kw,
                )
                after = gated["safe_schedule"]
        gated["safety_checks"].append(
            {
                "id": "scada_ac_interlock",
                "label": f"SCADA AC Relay Interlock: {scada_ac_check['reason']}",
                "passed": scada_ac_check["passed"],
                "warning": not scada_ac_check["passed"],
            }
        )

        savings_inr = round(baseline["cost_inr"] - after["cost_inr"], 2)
        par_red_pct = round((baseline["par"] - after["par"]) / max(baseline["par"], 1e-6) * 100.0, 1)
        clean_note = (note or "").strip()

        if final_choice == "Accepted":
            reason_summary = (
                f"Accepted {source_label} ({self.scheduler_preset}) schedule"
                + (" with high-uncertainty approval" if high_unc else "")
                + f": ₹{after['cost_inr']:.2f}/day vs ₹{baseline['cost_inr']:.2f} baseline "
                + f"(saves ₹{savings_inr:.2f}/day), PAR {after['par']:.2f} vs {baseline['par']:.2f}."
            )
        elif final_choice == "Rejected":
            reason_summary = (
                f"Rejected {src.upper()} recommendation; kept usual baseline schedule "
                f"(₹{after['cost_inr']:.2f}/day, PAR {after['par']:.2f})."
            )
        else:
            reason_summary = (
                f"Applied user-edited schedule through Trust Gate: "
                f"₹{after['cost_inr']:.2f}/day (saves ₹{savings_inr:.2f}/day), "
                f"PAR {after['par']:.2f}, discomfort {after['discomfort_hours']}h."
            )
        if clean_note:
            reason_summary += f" Note: {clean_note}"

        meta = self.get_shared_meta()
        entry = {
            "id": f"dec_{len(self.decision_history) + 1:04d}",
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "simulated_time": meta["simulated_time"],
            "scenario": self.scenario,
            "preset": self.scheduler_preset,
            "source_model": source_label,
            "choice": final_choice,
            "before": {
                "cost_inr": baseline["cost_inr"],
                "peak_kw": baseline["peak_kw"],
                "par": baseline["par"],
                "discomfort_hours": baseline["discomfort_hours"],
                "starts": baseline["starts"],
            },
            "after": {
                "cost_inr": after["cost_inr"],
                "peak_kw": after["peak_kw"],
                "par": after["par"],
                "discomfort_hours": after["discomfort_hours"],
                "starts": after["starts"],
            },
            "savings_inr": savings_inr,
            "par_reduction_pct": par_red_pct,
            "high_uncertainty_active": gated["high_uncertainty_active"],
            "uncertainty_reasons": gated["uncertainty_reasons"],
            "capped_moves": gated["capped_moves"],
            "requires_approval": gated["requires_approval"],
            "safety_checks": gated["safety_checks"],
            "scada_ac_interlock": scada_ac_check,
            "reason": reason_summary,
            "appliance_reasons": gated["explanations"],
            "note": clean_note,
        }
        self.decision_history.append(entry)
        self._save_decision_history()
        self.active_decision = entry
        return self.get_scheduler_payload()

    def get_decision_history(self) -> list[dict[str, Any]]:
        return list(reversed(self.decision_history))

    def get_scada_payload(self) -> dict[str, Any]:
        return {
            "meta": self.get_shared_meta(),
            "anova": self.cached_scada_anova,
            "relay_status": self.scada_controller.get_status(),
        }

    def command_scada_relay(self, relay_id: str, target_state: str) -> dict[str, Any]:
        res = self.scada_controller.command_relay(relay_id, target_state, source="Manual SCADA")
        payload = self.get_scada_payload()
        payload["last_command"] = res["event"]
        return payload

    def set_scada_speedup(self, speedup: float) -> dict[str, Any]:
        self.scada_controller.set_speedup(speedup)
        return self.get_scada_payload()

    def get_grid_payload(self) -> dict[str, Any]:
        return {
            "meta": self.get_shared_meta(),
            "grid": self.cached_grid,
        }

    def update_grid_config(
        self,
        num_evs: int | None = None,
        pv_kwp: float | None = None,
        battery_kwh: float | None = None,
        round_trip_eff: float | None = None,
        system_cost_inr: float | None = None,
        battery_cost_inr: float | None = None,
    ) -> dict[str, Any]:
        if num_evs is not None:
            n = int(num_evs)
            if not (10 <= n <= 100):
                raise ValueError("Number of EVs must be between 10 and 100.")
            self.ev_count_override = n
        if pv_kwp is not None:
            v = float(pv_kwp)
            if not (0.0 <= v <= 25.0):
                raise ValueError("PV size must be between 0 and 25 kWp.")
            self.pv_config["pv_kwp"] = round(v, 2)
        if battery_kwh is not None:
            b = float(battery_kwh)
            if not (1.0 <= b <= 50.0):
                raise ValueError("Battery capacity must be between 1 and 50 kWh.")
            self.pv_config["battery_kwh"] = round(b, 2)
        if round_trip_eff is not None:
            e = float(round_trip_eff)
            if not (0.60 <= e <= 0.99):
                raise ValueError("Round-trip efficiency must be between 0.60 and 0.99.")
            self.pv_config["round_trip_eff"] = round(e, 2)
        if system_cost_inr is not None:
            sc = float(system_cost_inr)
            if sc < 10000.0:
                raise ValueError("PV+Battery system cost must be at least ₹10,000.")
            self.pv_config["system_cost_inr"] = round(sc, 0)
        if battery_cost_inr is not None:
            bc = float(battery_cost_inr)
            if bc < 5000.0:
                raise ValueError("Battery cost must be at least ₹5,000.")
            self.pv_config["battery_cost_inr"] = round(bc, 0)

        self.cached_grid = self._compute_grid()
        self.cached_health = self._compute_health()
        return self.get_grid_payload()

    def get_health_payload(self) -> dict[str, Any]:
        return {
            "meta": self.get_shared_meta(),
            "health": self.cached_health,
        }

    def update_budget_config(self, monthly_budget_inr: float) -> dict[str, Any]:
        b = float(monthly_budget_inr)
        if not (500.0 <= b <= 200000.0):
            raise ValueError("Monthly budget must be between ₹500 and ₹200,000.")
        self.monthly_budget_inr = round(b, 2)
        self.cached_health = self._compute_health()
        return self.get_health_payload()

    def get_results_payload(self) -> dict[str, Any]:
        sched = self.cached_scheduler
        baseline = sched["baseline"]
        dqn_safe = sched["trust_gate_dqn"]["safe_schedule"]
        bench_safe = sched["trust_gate_benchmark"]["safe_schedule"]
        rb = self.cached_rebound
        anova = self.cached_scada_anova
        ev = self.cached_grid["ev_fleet"]
        pv = self.cached_grid["pv_battery"]
        hl = self.cached_health

        par_reduction_dqn_pct = round((baseline["par"] - dqn_safe["par"]) / max(baseline["par"], 1e-6) * 100.0, 1)
        bill_reduction_dqn_pct = round((baseline["cost_inr"] - dqn_safe["cost_inr"]) / max(baseline["cost_inr"], 1e-6) * 100.0, 1)

        payload_out = {
            "meta": self.get_shared_meta(),
            "measured": {
                "forecast": {
                    "metrics": self.model.metrics,
                    "split_counts": self.model.split_counts,
                    "high_uncertainty_count": self.cached_forecast["high_uncertainty_count"],
                },
                "scheduler": {
                    "preset": sched["preset"],
                    "baseline": {
                        "cost_inr": baseline["cost_inr"],
                        "peak_kw": baseline["peak_kw"],
                        "par": baseline["par"],
                    },
                    "benchmark": {
                        "cost_inr": bench_safe["cost_inr"],
                        "peak_kw": bench_safe["peak_kw"],
                        "par": bench_safe["par"],
                        "discomfort_hours": bench_safe["discomfort_hours"],
                    },
                    "mo_dqn": {
                        "cost_inr": dqn_safe["cost_inr"],
                        "peak_kw": dqn_safe["peak_kw"],
                        "par": dqn_safe["par"],
                        "discomfort_hours": dqn_safe["discomfort_hours"],
                        "par_reduction_pct": par_reduction_dqn_pct,
                        "bill_reduction_pct": bill_reduction_dqn_pct,
                    },
                    "comparison_gap": sched["comparison_gap"],
                    "safety_checks": sched["trust_gate_dqn"]["safety_checks"],
                    "decisions_logged": len(self.decision_history),
                    "puma_tuning": (
                        {
                            "tuned": True,
                            "algorithm": self.cached_puma["algorithm"],
                            "target_preset": self.cached_puma["target_preset"],
                            "tuned_weights": self.cached_puma["tuned_weights"],
                            "cost_inr": self.cached_puma["comparison"]["puma_cost_inr"],
                            "par": self.cached_puma["comparison"]["puma_par"],
                            "objective_gap_vs_benchmark_pct": self.cached_puma["comparison"]["objective_gap_vs_benchmark_pct"],
                        }
                        if self.cached_puma
                        else {"tuned": False}
                    ),
                },
                "rebound_guard": {
                    "transformer_capacity_kw": rb["transformer_capacity_kw"],
                    "unoptimized": rb["cases"]["unoptimized"],
                    "selfish": rb["cases"]["selfish"],
                    "rebound_guard": rb["cases"]["rebound_guard"],
                    "comparison": rb["comparison"],
                },
                "scada": {
                    "chiller_f_stat": anova["anova_table"][0]["f_stat"],
                    "chiller_p_display": anova["anova_table"][0]["p_display"],
                    "ac_f_stat": anova["anova_table"][1]["f_stat"],
                    "interaction_f_stat": anova["anova_table"][2]["f_stat"],
                    "f_crit": anova["f_crit_alpha_05"],
                    "dominant_factor": anova["dominant_factor"],
                    "relay_status": self.scada_controller.get_status(),
                },
                "grid": {
                    "num_evs": ev["num_evs"],
                    "uncoordinated": ev["modes"]["uncoordinated"],
                    "coordinated": ev["modes"]["coordinated"],
                    "priority": ev["modes"]["priority"],
                    "pv_summary": pv["summary"],
                    "min_soc_seen_pct": pv["min_soc_seen_pct"],
                    "reserve_floor_pct": pv["reserve_floor_pct"],
                    "degradation_cost_inr_per_kwh": pv["degradation_estimate"]["estimated_cost_inr_per_kwh"],
                },
                "budget_health": {
                    "monthly_budget_inr": hl["budget"]["monthly_budget_inr"],
                    "projected_30_day_spend_inr": hl["budget"]["projected_30_day_spend_inr"],
                    "over_budget": hl["budget"]["over_budget"],
                    "post_trim_projected_30_day_inr": hl["budget"]["post_trim_projected_30_day_inr"],
                    "possible_anomalies_count": hl["anomalies"]["possible_anomalies_count"],
                    "injected_found": hl["anomalies"]["injected_found"],
                    "injected_total": hl["anomalies"]["injected_total"],
                    "false_alarms": hl["anomalies"]["false_alarms"],
                    "health_score": hl["health_score"]["total_score"],
                    "health_grade": hl["health_score"]["grade"],
                },
            },
            "synopsis_reference": SYNOPSIS_REFERENCE_VALUES,
        }
        payload_out["observations"] = build_dynamic_observations({"results": payload_out})
        return payload_out

    def export_validation_report(self, fmt: str) -> tuple[bytes, str, str]:
        norm = (fmt or "").strip().lower()
        snapshot = {
            "results": self.get_results_payload(),
            "forecast": self.get_forecast_payload(test_window_hours=168),
            "scheduler": self.cached_scheduler,
            "puma_tuning": self.cached_puma,
            "rebound": self.cached_rebound,
            "scada": self.get_scada_payload(),
            "grid": self.cached_grid,
            "health": self.cached_health,
        }
        slug = self.scenario.lower().replace(" ", "_")
        if norm == "pdf":
            return build_pdf_report(snapshot), "application/pdf", f"gridsathi_validation_{slug}.pdf"
        if norm == "csv":
            return build_csv_report(snapshot).encode("utf-8"), "text/csv; charset=utf-8", f"gridsathi_validation_{slug}.csv"
        if norm == "json":
            return build_json_report(snapshot).encode("utf-8"), "application/json; charset=utf-8", f"gridsathi_validation_{slug}.json"
        if norm in ("md", "markdown"):
            return build_markdown_report(snapshot).encode("utf-8"), "text/markdown; charset=utf-8", f"gridsathi_validation_{slug}.md"
        raise ValueError("Unsupported export format. Use one of: pdf, csv, json, md.")

    def answer_copilot(self, question: str) -> dict[str, Any]:
        """Local, deterministic template-based Copilot reading live Stage 1 & Stage 2 state."""
        q = (question or "").strip().lower()
        f = self.cached_forecast
        m = self.model.metrics
        meta = self.get_shared_meta()
        sched = self.cached_scheduler
        baseline = sched["baseline"]
        dqn_gate = sched["trust_gate_dqn"]
        dqn_safe = dqn_gate["safe_schedule"]
        gap = sched["comparison_gap"]

        explanations = (
            self.active_decision["appliance_reasons"]
            if self.active_decision and self.active_decision.get("appliance_reasons")
            else dqn_gate["explanations"]
        )

        disclaimer = "Rule-based local copilot (template engine reading live backend state — not a generative AI model)."

        appliance_keywords = {
            "washing": "washing_machine",
            "dishwasher": "dishwasher",
            "water heater": "water_heater",
            "heater": "water_heater",
            "ac": "ac",
            "air condition": "ac",
            "ev charger": "ev_charger",
            "charger": "ev_charger",
            "refrigerator": "refrigerator",
            "medical": "medical_device",
        }
        matched_app_id = next((aid for kw, aid in appliance_keywords.items() if kw in q), None)

        if "rebound" in q or "community" in q or "50" in q or "neighbor" in q or "transformer" in q or "capacity" in q:
            rb = self.cached_rebound
            ca = rb["cases"]["unoptimized"]
            cb = rb["cases"]["selfish"]
            cc = rb["cases"]["rebound_guard"]
            comp = rb["comparison"]
            reply = (
                f"50-Home Community Rebound Guard under '{self.scenario}' (assumed transformer capacity {rb['transformer_capacity_kw']:.1f} kW): "
                f"No Optimization peaks at {ca['community_peak_kw']} kW (PAR {ca['community_par']}, {ca['hours_above_capacity']}h over cap, avg ₹{ca['avg_bill_inr']}/home); "
                f"Selfish Bill-Only peaks at {cb['community_peak_kw']} kW at {cb['peak_hour']} (PAR {cb['community_par']}, {cb['hours_above_capacity']}h over cap, avg ₹{cb['avg_bill_inr']}); "
                f"Rebound Guard flattens peak to {cc['community_peak_kw']} kW (PAR {cc['community_par']}, {cc['hours_above_capacity']}h over cap, avg ₹{cc['avg_bill_inr']}, "
                f"extra cost ₹{comp['extra_cost_vs_selfish_inr']:+.2f}/home vs selfish) with 0 lock/deadline violations."
            )
        elif matched_app_id or "moved" in q or "schedul" in q:
            if matched_app_id:
                match = next((e for e in explanations if e.get("appliance_id") == matched_app_id), None)
                if match:
                    reply = match["reason"]
                else:
                    reply = f"{matched_app_id.replace('_', ' ').title()} is a fixed Critical appliance running 24h and never moved by the Trust Gate."
            else:
                moved = [e["reason"] for e in explanations if e.get("status") == "moved"]
                if moved:
                    reply = (
                        f"Under '{self.scenario}' ({self.scheduler_preset} preset), MO-DQN + Trust Gate moved {len(moved)} appliance(s): "
                        + " ".join(moved[:3])
                    )
                else:
                    reply = (
                        f"Under '{self.scenario}' ({self.scheduler_preset} preset), no flexible appliances were moved from their usual starts. "
                        f"Baseline and gated cost remain ₹{dqn_safe['cost_inr']:.2f}/day (PAR {dqn_safe['par']:.2f})."
                    )
            if dqn_gate["high_uncertainty_active"]:
                reply += " Note: High forecast uncertainty is active, so moves are capped to ≤2h and require user approval."
        elif "save" in q or "saving" in q or "cost" in q or "bill" in q:
            daily_save = round(baseline["cost_inr"] - dqn_safe["cost_inr"], 2)
            pct_save = round((daily_save / max(baseline["cost_inr"], 1e-6)) * 100.0, 1)
            bench_save = round(baseline["cost_inr"] - gap["benchmark_cost_inr"], 2)
            reply = (
                f"Household baseline cost under '{self.scenario}' is ₹{baseline['cost_inr']:.2f}/day (0.4 kW base + 7 appliances). "
                f"With MO-DQN ({self.scheduler_preset}) through the Trust Gate, daily cost drops to ₹{dqn_safe['cost_inr']:.2f}/day "
                f"(saving ₹{daily_save:.2f}/day or {pct_save:.1f}%, ~₹{daily_save * 30:.0f}/month). "
                f"Exhaustive Benchmark achieves ₹{gap['benchmark_cost_inr']:.2f}/day (saving ₹{bench_save:.2f}/day)."
            )
        elif "puma" in q or "hyperparameter" in q or "weight" in q:
            if self.cached_puma:
                po = self.cached_puma
                tw = po["tuned_weights"]
                cmp = po["comparison"]
                reply = (
                    f"Puma Optimizer ({po['algorithm']}) tuned MO-DQN reward weights for '{po['target_preset']}' under '{self.scenario}' "
                    f"to (cost={tw['w_cost']}, par={tw['w_par']}, comfort={tw['w_disc']}). "
                    f"Through the Trust Gate, Puma-tuned MO-DQN achieves ₹{cmp['puma_cost_inr']:.2f}/day "
                    f"(PAR {cmp['puma_par']:.3f}, {cmp['objective_gap_vs_benchmark_pct']:.2f}% gap vs Exhaustive Benchmark)."
                )
            else:
                reply = (
                    f"Puma Optimizer (Abdollahzadeh et al., 2024) is available on the Smart Scheduler page to tune "
                    f"MO-DQN reward weights (w_cost, w_par, w_disc) for '{self.scheduler_preset}' under '{self.scenario}'. "
                    f"Click 'Run Puma Optimizer' to execute its Inexperienced + Experienced phases."
                )
        elif "dqn" in q or "benchmark" in q or "gap" in q or "pareto" in q:
            reply = (
                f"Under '{self.scenario}' ({self.scheduler_preset}), Exhaustive Benchmark evaluated {gap['evaluated_combinations']:,} "
                f"feasible schedules for ₹{gap['benchmark_cost_inr']:.2f}/day (PAR {gap['benchmark_par']:.3f}). "
                f"NumPy MO-DQN achieved ₹{gap['dqn_cost_inr']:.2f}/day (PAR {gap['dqn_par']:.3f}), an objective gap of {gap['objective_gap_pct']:.2f}%."
            )
        elif "warning" in q or "uncertain" in q or "flag" in q or "trust" in q or "approval" in q:
            if f["high_uncertainty_any"]:
                sample = f["flagged_hours"][0]
                reply = (
                    f"High forecast uncertainty is active on {f['high_uncertainty_count']} of 24 hours "
                    f"(threshold {self.uncertainty_pct_threshold:.1f}%, training temp range "
                    f"[{self.model.train_temp_min:.1f}°C, {self.model.train_temp_max:.1f}°C]). "
                    f"Example at {sample['hour_label']}: {'; '.join(sample['reasons'])}. "
                    f"Trust Gate requires explicit approval and caps all appliance shifts to ≤2 hours."
                )
            else:
                reply = (
                    f"No high-uncertainty warning is currently triggered under '{self.scenario}'. "
                    f"All 24 forecast hours are within {self.uncertainty_pct_threshold:.1f}% half-width and "
                    f"[{self.model.train_temp_min:.1f}°C, {self.model.train_temp_max:.1f}°C]; Trust Gate safety checks pass."
                )
        elif "peak" in q or "demand" in q:
            reply = (
                f"Under '{self.scenario}' ({meta['data_source_label']}), community feeder peak forecast is {f['peak_kw']:.2f} kW at {f['peak_hour']} "
                f"(feeder PAR {f['feeder_par']:.2f}). Household appliance peak drops from {baseline['peak_kw']:.2f} kW (PAR {baseline['par']:.2f}) "
                f"to {dqn_safe['peak_kw']:.2f} kW (PAR {dqn_safe['par']:.2f}) after MO-DQN scheduling."
            )
        elif "battery" in q or "reserve" in q or "solar" in q or "pv" in q or "bess" in q or "voltage" in q or "ev" in q:
            pv = self.cached_grid["pv_battery"]
            ev = self.cached_grid["ev_fleet"]
            deg = pv["degradation_estimate"]
            pv_sum = pv["summary"]
            coord_ev = ev["modes"]["coordinated"]
            uncoord_ev = ev["modes"]["uncoordinated"]
            reply = (
                f"Battery Reserve & Grid Status ({self.scenario}): PV {pv['inputs']['pv_kwp']} kWp + {pv['inputs']['battery_kwh']} kWh BESS "
                f"maintained minimum SoC at {pv['min_soc_seen_pct']}% (hard 40% reserve floor enforced), achieving {pv_sum['self_consumption_pct']}% PV self-consumption "
                f"and saving ₹{pv_sum['daily_saving_inr']}/day (~{pv_sum['simple_payback_years']} yr simple payback). "
                f"Discharge is permitted only when tariff saving exceeds estimated degradation (₹{deg['estimated_cost_inr_per_kwh']}/kWh). "
                f"For {ev['num_evs']} EVs, Coordinated charging keeps feeder ΔV% at {coord_ev['max_voltage_drop_pct']}% vs {uncoord_ev['max_voltage_drop_pct']}% uncoordinated (target ≤2.8%, outer limit 5%)."
            )
        elif "scada" in q or "chiller" in q or "anova" in q or "relay" in q or "dwell" in q:
            anova = self.cached_scada_anova
            rows = anova["anova_table"]
            rel_st = self.scada_controller.get_status()
            relays_str = ", ".join(f"{r['name']}: {r['state']} (dwell rem {r['dwell_remaining_sim_s']}s)" for r in rel_st["relays"])
            reply = (
                f"SCADA 2×2 Commercial Building Twin ({self.scenario}): SciPy ANOVA gives Chiller F = {rows[0]['f_stat']} ({rows[0]['variance_share_pct']}% variance), "
                f"AC F = {rows[1]['f_stat']}, Interaction F = {rows[2]['f_stat']} vs F_crit = {anova['f_crit_alpha_05']} (p {rows[0]['p_display']}). "
                f"PLC Relays (300s min dwell, max {rel_st['max_switches_per_hour']}/hr): {relays_str}."
            )
        elif "budget" in q or "trim" in q or "overrun" in q:
            bud = self.cached_health["budget"]
            if bud["over_budget"]:
                top = bud["trim_plan"][0] if bud["trim_plan"] else None
                top_msg = (
                    f"Top knapsack cut: {top['name']} by {top['cut_minutes_per_day']} min/day (saves ₹{top['fifteen_day_saving_inr']} over 15d). "
                    if top else ""
                )
                reply = (
                    f"Budget Sentinel ({self.scenario}): First 15-day spend ₹{bud['first_15_days_spend_inr']:,.2f} projects to "
                    f"₹{bud['projected_30_day_spend_inr']:,.2f} vs ₹{bud['monthly_budget_inr']:,.2f} budget (overrun ₹{bud['overrun_inr']:,.2f}). "
                    f"{top_msg}Critical & locked appliances are never trimmed; post-trim projection is ₹{bud['post_trim_projected_30_day_inr']:,.2f}."
                )
            else:
                reply = (
                    f"Budget Sentinel ({self.scenario}): 15-day spend ₹{bud['first_15_days_spend_inr']:,.2f} projects to "
                    f"₹{bud['projected_30_day_spend_inr']:,.2f}, which is within your ₹{bud['monthly_budget_inr']:,.2f} monthly budget."
                )
        elif "anomal" in q or "vampire" in q or "standby" in q or "health" in q or "score" in q or "grade" in q:
            an = self.cached_health["anomalies"]
            hs = self.cached_health["health_score"]
            reply = (
                f"Energy Health Score: {hs['total_score']}/100 (Grade {hs['grade']}) under '{self.scenario}'. "
                f"Pure-NumPy Isolation Forest scanned {an['total_hours_scanned']} hours of aggregate load and flagged {an['possible_anomalies_count']} possible anomalies "
                f"({an['total_excess_kwh']} kWh excess, est. ₹{an['total_estimated_cost_inr']}; injected recall {an['injected_found']}/{an['injected_total']}, {an['false_alarms']} false alarms)."
            )
        elif "accuracy" in q or "r2" in q or "mape" in q or "model" in q:
            mape_str = "N/A (all-zero load)" if m.get("mape_valid") is False else f"{m['mape']:.2f}%"
            reply = (
                f"Measured test-split XGBoost accuracy on {meta['data_source_label']}: "
                f"R² = {m['r2']:.4f}, MAE = {m['mae']:.3f} kW, RMSE = {m['rmse']:.3f} kW, "
                f"MAPE = {mape_str}, and 95% per-hour conformal empirical coverage = {m['coverage_pct']:.2f}%."
            )
        else:
            hs = self.cached_health["health_score"]
            reply = (
                f"Live GridSathi status — Scenario: {self.scenario} | Health: {hs['total_score']}/100 ({hs['grade']}) | "
                f"Feeder Peak: {f['peak_kw']:.2f} kW @ {f['peak_hour']} | Household Cost: ₹{baseline['cost_inr']:.2f} → ₹{dqn_safe['cost_inr']:.2f}/day "
                f"| High-uncertainty hours: {f['high_uncertainty_count']}/24. "
                f"Ask about why an appliance moved, Rebound Guard, battery reserve, SCADA ANOVA, budget, anomalies, or warnings."
            )

        return {
            "answer": reply,
            "mode": "rule-based",
            "disclaimer": disclaimer,
            "scenario": self.scenario,
            "simulated_time": meta["simulated_time"],
        }
