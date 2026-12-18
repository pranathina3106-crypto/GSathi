"""Layer 1: XGBoost STLF with zero-leakage lags and per-hour 95% split conformal intervals."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
import xgboost as xgb

from backend.data_service import DatasetBundle, get_tariff_rate_for_hour

FEATURE_COLS = [
    "hour",
    "weekday",
    "month",
    "temperature_c",
    "cooling_degree_hours",
    "lag_24h",
    "lag_168h",
    "rolling_mean_24h",
    "rolling_mean_7d",
]

FEATURE_LABELS = {
    "hour": "Hour of Day",
    "weekday": "Day of Week",
    "month": "Month",
    "temperature_c": "Temperature (°C)",
    "cooling_degree_hours": "Cooling Degree Hours (>24°C)",
    "lag_24h": "Load Lag 24h",
    "lag_168h": "Load Lag 168h (7d)",
    "rolling_mean_24h": "24h Rolling Mean (>=24h lag)",
    "rolling_mean_7d": "7d Rolling Mean (>=24h lag)",
}

SCENARIO_DEFS: dict[str, dict[str, Any]] = {
    "Normal Day": {
        "name": "Normal Day",
        "description": "Baseline Bengaluru seasonal temperature and typical residential feeder demand.",
        "temp_offset_c": 0.0,
        "ev_cluster_peak_kw": 0.0,
        "tariff_multiplier": 1.0,
        "simulated_hour": 14,
    },
    "Heatwave": {
        "name": "Heatwave",
        "description": "Severe afternoon heat (+8.5°C peak) pushing temperatures above training range and triggering cooling demand + uncertainty warnings.",
        "temp_offset_c": 8.5,
        "ev_cluster_peak_kw": 0.0,
        "tariff_multiplier": 1.0,
        "simulated_hour": 15,
    },
    "EV Charging Rush": {
        "name": "EV Charging Rush",
        "description": "High concurrent evening EV plug-in surge (18:00–23:00) stressing community transformer capacity.",
        "temp_offset_c": 1.0,
        "ev_cluster_peak_kw": 9.5,
        "tariff_multiplier": 1.0,
        "simulated_hour": 18,
    },
    "Budget Overrun": {
        "name": "Budget Overrun",
        "description": "Warm weather (+3.5°C) with elevated mid-month electricity spend pressure.",
        "temp_offset_c": 3.5,
        "ev_cluster_peak_kw": 2.5,
        "tariff_multiplier": 1.0,
        "simulated_hour": 19,
    },
}


@dataclass
class TrainedForecastModel:
    booster: xgb.Booster
    hourly_quantiles: dict[int, float]
    train_temp_min: float
    train_temp_max: float
    split_counts: dict[str, int]
    test_frame: pd.DataFrame
    metrics: dict[str, float]
    feature_importance: list[dict[str, Any]]
    hourly_conformal_table: list[dict[str, Any]]


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Create strictly non-leaking features (all load features are >= 24h old)."""
    out = df.copy()
    ts = pd.to_datetime(out["timestamp"])
    out["hour"] = ts.dt.hour.astype(float)
    out["weekday"] = ts.dt.day_of_week.astype(float)
    out["month"] = ts.dt.month.astype(float)
    out["cooling_degree_hours"] = np.maximum(0.0, out["temperature_c"] - 24.0)

    # All lag and rolling features use shift(24) or shift(168), never anything < 24h old.
    shifted_24 = out["load_kw"].shift(24)
    out["lag_24h"] = shifted_24
    out["lag_168h"] = out["load_kw"].shift(168)
    out["rolling_mean_24h"] = shifted_24.rolling(window=24, min_periods=24).mean()
    out["rolling_mean_7d"] = shifted_24.rolling(window=168, min_periods=168).mean()

    return out.dropna(subset=FEATURE_COLS + ["load_kw"]).reset_index(drop=True)


def compute_regression_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    lower: np.ndarray,
    upper: np.ndarray,
) -> dict[str, float]:
    """Compute R2, MAE, RMSE, MAPE (%), 95% coverage (%), and mean interval width."""
    y_true = np.asarray(y_true, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    lower = np.asarray(lower, dtype=float)
    upper = np.asarray(upper, dtype=float)

    err = y_true - y_pred
    ss_res = float(np.sum(err ** 2))
    ss_tot = float(np.sum((y_true - np.mean(y_true)) ** 2))
    r2 = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-12 else 0.0
    mae = float(np.mean(np.abs(err)))
    rmse = float(np.sqrt(np.mean(err ** 2)))
    valid_mape_mask = np.abs(y_true) > 1e-3
    if np.any(valid_mape_mask):
        mape = float(np.mean(np.abs(err[valid_mape_mask]) / np.abs(y_true[valid_mape_mask])) * 100.0)
        mape_valid = True
    else:
        mape = 0.0
        mape_valid = False
    mape_excluded_zero_count = int(np.sum(~valid_mape_mask))
    coverage = float(np.mean((y_true >= lower) & (y_true <= upper)) * 100.0)
    mean_width = float(np.mean(upper - lower))

    return {
        "r2": round(r2, 4),
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "mape": round(mape, 2),
        "mape_valid": mape_valid,
        "mape_excluded_zero_count": mape_excluded_zero_count,
        "coverage_pct": round(coverage, 2),
        "mean_interval_width_kw": round(mean_width, 3),
    }


def train_and_calibrate(bundle: DatasetBundle) -> TrainedForecastModel:
    """Train XGBoost on 70% split, calibrate 95% per-hour conformal intervals on 15%, evaluate on 15%."""
    feat_df = build_features(bundle.df)
    n = len(feat_df)
    if n < 240:
        raise ValueError(f"Insufficient post-lag rows ({n}) for 70/15/15 split.")

    n_train = int(n * 0.70)
    n_cal = int(n * 0.15)
    train_df = feat_df.iloc[:n_train].copy()
    cal_df = feat_df.iloc[n_train : n_train + n_cal].copy()
    test_df = feat_df.iloc[n_train + n_cal :].copy()

    dtrain = xgb.DMatrix(train_df[FEATURE_COLS].to_numpy(dtype=float), label=train_df["load_kw"].to_numpy(dtype=float), feature_names=FEATURE_COLS)
    dcal = xgb.DMatrix(cal_df[FEATURE_COLS].to_numpy(dtype=float), feature_names=FEATURE_COLS)
    dtest = xgb.DMatrix(test_df[FEATURE_COLS].to_numpy(dtype=float), feature_names=FEATURE_COLS)

    params = {
        "objective": "reg:squarederror",
        "max_depth": 5,
        "eta": 0.06,
        "subsample": 0.85,
        "colsample_bytree": 0.85,
        "min_child_weight": 3,
        "lambda": 2.0,
        "seed": 42,
        "nthread": 4,
    }
    booster = xgb.train(params, dtrain, num_boost_round=220)

    # Calibration residuals -> per-hour finite-sample 95% split conformal quantiles
    cal_pred = np.maximum(0.0, booster.predict(dcal))
    cal_res = np.abs(cal_df["load_kw"].to_numpy(dtype=float) - cal_pred)
    cal_hours = cal_df["hour"].to_numpy(dtype=int)

    global_level = min(1.0, float(np.ceil((len(cal_res) + 1) * 0.95) / max(1, len(cal_res))))
    global_q = float(np.quantile(cal_res, global_level, method="higher"))

    hourly_quantiles: dict[int, float] = {}
    hourly_conformal_table: list[dict[str, Any]] = []
    for h in range(24):
        mask = cal_hours == h
        r_h = cal_res[mask]
        n_h = int(len(r_h))
        if n_h >= 19:
            q_level = min(1.0, float(np.ceil((n_h + 1) * 0.95) / n_h))
            q_h = float(np.quantile(r_h, q_level, method="higher"))
        elif n_h > 0:
            # Too few calibration samples at this hour for an independent 95% finite-sample quantile;
            # floor by global_q so coverage stays well-calibrated on small uploaded/Kaggle datasets.
            q_h = max(float(np.max(r_h)), global_q)
        else:
            q_h = global_q
        hourly_quantiles[h] = round(q_h, 3)
        hourly_conformal_table.append(
            {
                "hour": h,
                "label": f"{h:02d}:00",
                "cal_samples": n_h,
                "half_width_kw": round(q_h, 3),
                "full_width_kw": round(2.0 * q_h, 3),
            }
        )

    # Test evaluation
    test_pred = np.maximum(0.0, booster.predict(dtest))
    test_hours = test_df["hour"].to_numpy(dtype=int)
    test_q = np.array([hourly_quantiles[h] for h in test_hours], dtype=float)
    test_lower = np.maximum(0.0, test_pred - test_q)
    test_upper = test_pred + test_q

    test_df = test_df.copy()
    test_df["predicted_kw"] = np.round(test_pred, 3)
    test_df["lower_kw"] = np.round(test_lower, 3)
    test_df["upper_kw"] = np.round(test_upper, 3)
    test_df["half_width_kw"] = np.round(test_q, 3)

    metrics = compute_regression_metrics(
        test_df["load_kw"].to_numpy(dtype=float),
        test_pred,
        test_lower,
        test_upper,
    )

    # Feature importance from XGBoost gain
    raw_scores = booster.get_score(importance_type="gain")
    total_gain = sum(raw_scores.values()) or 1.0
    feature_importance = sorted(
        [
            {
                "feature": col,
                "label": FEATURE_LABELS.get(col, col),
                "gain": round(float(raw_scores.get(col, 0.0)), 2),
                "importance_pct": round(float(raw_scores.get(col, 0.0)) / total_gain * 100.0, 1),
            }
            for col in FEATURE_COLS
        ],
        key=lambda x: x["importance_pct"],
        reverse=True,
    )

    return TrainedForecastModel(
        booster=booster,
        hourly_quantiles=hourly_quantiles,
        train_temp_min=round(float(train_df["temperature_c"].min()), 2),
        train_temp_max=round(float(train_df["temperature_c"].max()), 2),
        split_counts={"train": len(train_df), "calibration": len(cal_df), "test": len(test_df)},
        test_frame=test_df,
        metrics=metrics,
        feature_importance=feature_importance,
        hourly_conformal_table=hourly_conformal_table,
    )


def generate_next_24h_forecast(
    bundle: DatasetBundle,
    model: TrainedForecastModel,
    scenario_name: str,
    tariff_tiers: list[dict[str, Any]],
    uncertainty_pct_threshold: float = 15.0,
) -> dict[str, Any]:
    """Forecast the next 24 hours after the dataset end using zero-leakage lags and scenario conditions."""
    scenario = SCENARIO_DEFS.get(scenario_name, SCENARIO_DEFS["Normal Day"])
    df = bundle.df.sort_values("timestamp").reset_index(drop=True)
    last_ts = pd.to_datetime(df["timestamp"].iloc[-1])

    # Use last 192 hours of history to compute lag_24h, lag_168h, rolling_mean_24h, rolling_mean_7d
    # for the next 24 hours (t = +1h .. +24h), all of which strictly depend on <= last_ts!
    history_tail = df.iloc[-192:].copy().reset_index(drop=True)
    recent_24_temps = df["temperature_c"].iloc[-24:].to_numpy(dtype=float)

    future_rows: list[dict[str, Any]] = []
    temp_offset = float(scenario["temp_offset_c"])
    ev_peak = float(scenario["ev_cluster_peak_kw"])

    # In Heatwave, ensure afternoon temperatures genuinely exceed training max so
    # cooling demand surges and out-of-range thermal uncertainty is demonstrated.
    effective_peak_boost = temp_offset
    if scenario_name == "Heatwave":
        needed_to_exceed = (model.train_temp_max - float(np.max(recent_24_temps))) + 2.8
        effective_peak_boost = max(temp_offset, needed_to_exceed)

    for step in range(1, 25):
        ts = last_ts + pd.Timedelta(hours=step)
        h = int(ts.hour)
        wd = int(ts.weekday())
        mo = int(ts.month)

        # Match hour-of-day temperature from recent 24h + scenario thermal wave
        base_temp = float(recent_24_temps[(step - 1) % 24])
        # Heatwave peaks stronger in afternoon (11:00-17:00)
        heat_shape = 0.55 + 0.45 * max(0.0, np.sin(2.0 * np.pi * (h - 8.5) / 24.0))
        if scenario_name == "Heatwave":
            temp_c = round(base_temp + effective_peak_boost * heat_shape, 2)
        else:
            temp_c = round(base_temp + temp_offset, 2)
        cdh = max(0.0, temp_c - 24.0)

        # Exact lag lookup from observed history (since step is 1..24, t-24h is inside history_tail)
        # Position in history_tail corresponding to (last_ts + step - 24h)
        idx_24 = len(history_tail) - 24 + (step - 1)
        idx_168 = len(history_tail) - 168 + (step - 1)

        lag_24h = float(history_tail["load_kw"].iloc[idx_24])
        lag_168h = float(history_tail["load_kw"].iloc[idx_168])
        rolling_24h = float(history_tail["load_kw"].iloc[idx_24 - 23 : idx_24 + 1].mean())
        rolling_7d = float(history_tail["load_kw"].iloc[idx_24 - 167 : idx_24 + 1].mean())

        future_rows.append(
            {
                "timestamp": ts,
                "hour": float(h),
                "weekday": float(wd),
                "month": float(mo),
                "temperature_c": temp_c,
                "cooling_degree_hours": cdh,
                "lag_24h": lag_24h,
                "lag_168h": lag_168h,
                "rolling_mean_24h": rolling_24h,
                "rolling_mean_7d": rolling_7d,
            }
        )

    fut_df = pd.DataFrame(future_rows)
    dfut = xgb.DMatrix(fut_df[FEATURE_COLS].to_numpy(dtype=float), feature_names=FEATURE_COLS)
    preds = np.maximum(0.0, model.booster.predict(dfut))

    points: list[dict[str, Any]] = []
    flagged_hours: list[dict[str, Any]] = []

    for i, row in fut_df.iterrows():
        h = int(row["hour"])
        ts = pd.to_datetime(row["timestamp"])
        base_pred = float(preds[i])

        # Scenario EV cluster surge (separate additive stress on community feeder during evening rush)
        ev_adder = 0.0
        if ev_peak > 0.0:
            ev_shape = float(np.exp(-0.5 * ((h - 20.0) / 1.8) ** 2))
            ev_adder = round(ev_peak * ev_shape, 3)

        total_pred = round(base_pred + ev_adder, 3)
        half_w = float(model.hourly_quantiles[h])
        lower = round(max(0.0, total_pred - half_w), 3)
        upper = round(total_pred + half_w, 3)

        half_w_pct = round((half_w / max(total_pred, 1e-6)) * 100.0, 1)
        exceeds_width = half_w_pct > uncertainty_pct_threshold
        temp_c = float(row["temperature_c"])
        temp_out_of_range = temp_c < model.train_temp_min or temp_c > model.train_temp_max

        reasons: list[str] = []
        if exceeds_width:
            reasons.append(f"Conformal half-width ({half_w_pct:.1f}%) exceeds {uncertainty_pct_threshold:.1f}% threshold")
        if temp_out_of_range:
            reasons.append(
                f"Temperature ({temp_c:.1f}°C) outside training range [{model.train_temp_min:.1f}°C, {model.train_temp_max:.1f}°C]"
            )

        high_unc = bool(reasons)
        rate, tier_label = get_tariff_rate_for_hour(h, tariff_tiers)

        pt = {
            "hour": h,
            "hour_label": f"{h:02d}:00",
            "timestamp": ts.strftime("%Y-%m-%d %H:%M"),
            "temperature_c": temp_c,
            "base_predicted_kw": round(base_pred, 3),
            "scenario_ev_adder_kw": ev_adder,
            "predicted_kw": total_pred,
            "lower_kw": lower,
            "upper_kw": upper,
            "half_width_kw": round(half_w, 3),
            "half_width_pct": half_w_pct,
            "high_uncertainty": high_unc,
            "uncertainty_reasons": reasons,
            "tariff_inr": rate,
            "tariff_tier": tier_label,
        }
        points.append(pt)
        if high_unc:
            flagged_hours.append(
                {
                    "hour_label": pt["hour_label"],
                    "reasons": reasons,
                    "half_width_pct": half_w_pct,
                    "temperature_c": temp_c,
                }
            )

    peak_pt = max(points, key=lambda p: p["predicted_kw"])
    avg_load = round(float(np.mean([p["predicted_kw"] for p in points])), 3)
    par = round(peak_pt["predicted_kw"] / max(avg_load, 1e-6), 2)

    return {
        "scenario": scenario["name"],
        "scenario_description": scenario["description"],
        "uncertainty_pct_threshold": uncertainty_pct_threshold,
        "high_uncertainty_any": len(flagged_hours) > 0,
        "high_uncertainty_count": len(flagged_hours),
        "flagged_hours": flagged_hours,
        "peak_kw": peak_pt["predicted_kw"],
        "peak_hour": peak_pt["hour_label"],
        "avg_kw": avg_load,
        "feeder_par": par,
        "points": points,
    }
