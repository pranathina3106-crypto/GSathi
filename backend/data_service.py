"""Data generation, CSV ingestion, validation, and Time-of-Day tariff utilities for GridSathi."""

from __future__ import annotations

import io
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

FIXED_SEED = 42
HOURS_IN_YEAR = 8760
BASE_START_TIMESTAMP = pd.Timestamp("2025-01-01 00:00:00")

DEFAULT_TARIFF_TIERS: list[dict[str, Any]] = [
    {"id": "off_peak", "label": "Off-Peak", "start_hour": 22, "end_hour": 6, "rate_inr": 5.0},
    {"id": "standard", "label": "Standard", "start_hour": 6, "end_hour": 18, "rate_inr": 7.0},
    {"id": "peak", "label": "Peak", "start_hour": 18, "end_hour": 22, "rate_inr": 9.0},
]


@dataclass
class DatasetBundle:
    df: pd.DataFrame
    source_type: str  # "synthetic", "uploaded", or "kaggle_india"
    source_label: str
    injected_anomalies: list[dict[str, Any]]
    preprocessing_report: dict[str, Any] = field(default_factory=dict)


def get_tariff_rate_for_hour(hour: int, tiers: list[dict[str, Any]]) -> tuple[float, str]:
    """Return (rate_inr, tier_label) for a given hour of day (0-23)."""
    h = int(hour) % 24
    for tier in tiers:
        start = int(tier["start_hour"]) % 24
        end = int(tier["end_hour"]) % 24
        rate = float(tier["rate_inr"])
        label = str(tier["label"])
        if start < end:
            if start <= h < end:
                return rate, label
        elif start > end:
            # Wraps midnight (e.g., 22 -> 6)
            if h >= start or h < end:
                return rate, label
        else:
            return rate, label
    return 7.0, "Standard"


def validate_tariff_tiers(tiers: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Validate that tariff tiers cover all 24 hours with positive rates."""
    if not tiers:
        raise ValueError("At least one tariff tier is required.")
    covered = [0] * 24
    cleaned: list[dict[str, Any]] = []
    for idx, t in enumerate(tiers):
        start = int(t["start_hour"])
        end = int(t["end_hour"])
        rate = float(t["rate_inr"])
        label = str(t.get("label") or f"Tier {idx + 1}").strip()
        if not (0 <= start <= 23 and 0 <= end <= 23):
            raise ValueError(f"Tariff hours must be between 0 and 23 (got {start}-{end}).")
        if rate <= 0 or rate > 100:
            raise ValueError(f"Tariff rate must be between 0 and 100 INR/kWh (got {rate}).")
        if start < end:
            hours = range(start, end)
        elif start > end:
            hours = list(range(start, 24)) + list(range(0, end))
        else:
            hours = range(0, 24)
        for h in hours:
            covered[h] += 1
        cleaned.append(
            {
                "id": str(t.get("id") or f"tier_{idx + 1}"),
                "label": label,
                "start_hour": start,
                "end_hour": end,
                "rate_inr": round(rate, 2),
            }
        )
    missing = [h for h, count in enumerate(covered) if count == 0]
    overlapped = [h for h, count in enumerate(covered) if count > 1]
    if missing:
        raise ValueError(f"Tariff tiers must cover all 24 hours; missing hours: {missing}")
    if overlapped:
        raise ValueError(f"Tariff tiers overlap at hours: {overlapped}")
    return cleaned


def generate_bengaluru_synthetic_year(
    seed: int = FIXED_SEED,
    save_csv_path: Path | None = None,
    anomaly_log_path: Path | None = None,
) -> DatasetBundle:
    """Generate 8,760 hourly rows of synthetic Bengaluru residential feeder demand."""
    rng = np.random.default_rng(seed)
    timestamps = pd.date_range(start=BASE_START_TIMESTAMP, periods=HOURS_IN_YEAR, freq="h")

    hours = timestamps.hour.to_numpy(dtype=float)
    weekdays = timestamps.day_of_week.to_numpy(dtype=float)
    months = timestamps.month.to_numpy(dtype=float)
    day_of_year = timestamps.day_of_year.to_numpy(dtype=float)

    # Bengaluru monthly ambient temperature baseline (C):
    # Cool Dec-Jan (~21C mean), hot Mar-May (~28.5C mean), moderate monsoon Jun-Sep (~23.5C mean)
    monthly_mean_temp = np.array(
        [20.8, 23.0, 26.2, 28.4, 27.6, 24.4, 23.4, 23.3, 23.6, 23.2, 21.8, 20.6]
    )
    monthly_amp_temp = np.array(
        [5.6, 6.2, 6.4, 5.8, 5.2, 3.8, 3.4, 3.5, 4.0, 4.4, 4.8, 5.2]
    )
    m_idx = months.astype(int) - 1
    base_temp = monthly_mean_temp[m_idx]
    diurnal_amp = monthly_amp_temp[m_idx]

    # Diurnal temperature wave peaking around 14:30, minimum around 04:30
    diurnal_temp = diurnal_amp * np.sin(2.0 * np.pi * (hours - 8.5) / 24.0)

    # Multi-day synoptic weather wave + small hourly sensor noise
    synoptic_wave = 1.4 * np.sin(2.0 * np.pi * day_of_year / 19.0 + 0.7) + 0.9 * np.cos(
        2.0 * np.pi * day_of_year / 37.0
    )
    temp_noise = rng.normal(0.0, 0.55, size=HOURS_IN_YEAR)
    temperature_c = np.clip(base_temp + diurnal_temp + synoptic_wave + temp_noise, 13.5, 38.5)

    # Community / residential feeder demand (12-home cluster scale, kW)
    # Daily profile: low overnight (~12 kW), morning bump (~20 kW), daytime (~17 kW), evening peak (~30 kW)
    morning_bump = 6.2 * np.exp(-0.5 * ((hours - 8.0) / 1.6) ** 2)
    afternoon_bump = 3.2 * np.exp(-0.5 * ((hours - 13.5) / 2.2) ** 2)
    evening_peak = 14.5 * np.exp(-0.5 * ((hours - 20.0) / 2.1) ** 2)
    base_load = 12.2 + morning_bump + afternoon_bump + evening_peak

    # Weekly pattern: weekends have higher midday/morning occupancy and slightly softer 7am rush
    is_weekend = (weekdays >= 5).astype(float)
    weekend_shift = is_weekend * (
        2.4 * np.exp(-0.5 * ((hours - 11.5) / 3.0) ** 2)
        - 1.5 * np.exp(-0.5 * ((hours - 7.5) / 1.0) ** 2)
    )

    # Thermodynamic cooling load above 24 C
    cdh = np.maximum(0.0, temperature_c - 24.0)
    evening_occupancy = 0.65 + 0.35 * np.exp(-0.5 * ((hours - 19.0) / 4.5) ** 2)
    cooling_load = (1.25 * cdh + 0.06 * (cdh ** 2)) * evening_occupancy

    # Subtle seasonal & random noise
    seasonal_drift = 0.7 * np.cos(2.0 * np.pi * (day_of_year - 120.0) / 365.0)
    load_noise = rng.normal(0.0, 0.48, size=HOURS_IN_YEAR)

    load_kw = np.maximum(4.0, base_load + weekend_shift + cooling_load + seasonal_drift + load_noise)

    # Inject 14 deterministic anomalies (spread across train + test window for Stage 4 detection)
    anomaly_indices = [
        1120, 2340, 3890, 5120,
        7580, 7725, 7890, 8045, 8190, 8320, 8455, 8590, 8685, 8718,
    ]
    injected_anomalies: list[dict[str, Any]] = []
    for i, idx in enumerate(anomaly_indices):
        spike = float(round(7.5 + (i % 4) * 2.1, 2))
        baseline_val = float(load_kw[idx])
        load_kw[idx] = round(baseline_val + spike, 3)
        injected_anomalies.append(
            {
                "index": int(idx),
                "timestamp": timestamps[idx].isoformat(),
                "excess_kw": spike,
                "baseline_kw": round(baseline_val, 3),
                "anomalous_load_kw": round(float(load_kw[idx]), 3),
            }
        )

    df = pd.DataFrame(
        {
            "timestamp": timestamps.strftime("%Y-%m-%d %H:%M:%S"),
            "load_kw": np.round(load_kw, 3),
            "temperature_c": np.round(temperature_c, 2),
        }
    )

    if save_csv_path is not None:
        save_csv_path.parent.mkdir(parents=True, exist_ok=True)
        df.to_csv(save_csv_path, index=False)

    if anomaly_log_path is not None:
        anomaly_log_path.parent.mkdir(parents=True, exist_ok=True)
        anomaly_log_path.write_text(json.dumps(injected_anomalies, indent=2), encoding="utf-8")

    df["timestamp"] = pd.to_datetime(df["timestamp"])
    return DatasetBundle(
        df=df,
        source_type="synthetic",
        source_label="Synthetic (1-yr Bengaluru, seed=42)",
        injected_anomalies=injected_anomalies,
        preprocessing_report={
            "raw_rows": HOURS_IN_YEAR,
            "final_hourly_rows": HOURS_IN_YEAR,
            "mapped_kaggle_aliases": False,
            "duplicates_removed": 0,
            "missing_load_imputed": 0,
            "missing_temp_imputed": 0,
            "dropped_invalid_timestamps": 0,
            "resampled_from_subhourly": False,
            "raw_interval_minutes": 60.0,
            "hourly_gaps_count": 0,
            "zero_load_hours": 0,
        },
    )


def load_or_create_synthetic(data_dir: Path) -> DatasetBundle:
    """Load existing synthetic CSV + anomaly log or generate fresh ones."""
    csv_path = data_dir / "demand_1yr.csv"
    anomaly_path = data_dir / "injected_anomalies.json"
    if csv_path.exists() and anomaly_path.exists():
        try:
            df = pd.read_csv(csv_path)
            df, report = validate_and_preprocess_demand_dataframe(df)
            anomalies = json.loads(anomaly_path.read_text(encoding="utf-8"))
            if len(df) == HOURS_IN_YEAR:
                return DatasetBundle(
                    df=df,
                    source_type="synthetic",
                    source_label="Synthetic (1-yr Bengaluru, seed=42)",
                    injected_anomalies=anomalies,
                    preprocessing_report=report,
                )
        except Exception:
            pass
    return generate_bengaluru_synthetic_year(
        seed=FIXED_SEED,
        save_csv_path=csv_path,
        anomaly_log_path=anomaly_path,
    )


def normalize_indian_kaggle_columns(df: pd.DataFrame) -> tuple[pd.DataFrame, bool]:
    """Map common Indian Kaggle electricity dataset columns to timestamp, load_kw, temperature_c.

    Supports standard GridSathi CSVs as well as Indian Kaggle schemas such as:
    - Delhi 5-Minute Electricity Demand for Forecasting (datetime, Power demand, temp)
    - Hourly Load India / Grid-India RLDC exports (datetime, Southern Region / National, temp)
    """
    out = df.copy()
    col_map = {str(c).strip().lower(): c for c in out.columns}

    ts_candidates = ["timestamp", "datetime", "date_time", "date", "time"]
    load_candidates = [
        "load_kw",
        "power demand",
        "power_demand",
        "demand_kw",
        "total_load",
        "energy_kwh",
        "load",
        "demand",
        "southern region",
        "northern region",
        "western region",
        "eastern region",
        "north-eastern region",
        "national",
        "delhi",
        "bengaluru",
        "karnataka",
        "maharashtra",
    ]
    temp_candidates = ["temperature_c", "temp", "temperature", "ambient_temp", "t2m", "temp_c"]

    ts_col = next((col_map[k] for k in ts_candidates if k in col_map), None)
    load_col = next((col_map[k] for k in load_candidates if k in col_map), None)
    temp_col = next((col_map[k] for k in temp_candidates if k in col_map), None)

    mapped_kaggle = False
    if ts_col and load_col and temp_col:
        mapped_kaggle = (
            ts_col.strip().lower() != "timestamp"
            or load_col.strip().lower() != "load_kw"
            or temp_col.strip().lower() != "temperature_c"
        )
        out = out[[ts_col, load_col, temp_col]].copy()
        out.columns = ["timestamp", "load_kw", "temperature_c"]
    else:
        out.columns = [str(c).strip().lower() for c in out.columns]

    return out, mapped_kaggle


def validate_and_preprocess_demand_dataframe(df: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Validate and preprocess CSV columns, timestamps, missing values, duplicates, and resampling."""
    raw_rows = int(len(df))
    source_cols = [str(c) for c in df.columns]
    required = {"timestamp", "load_kw", "temperature_c"}
    df, mapped_kaggle = normalize_indian_kaggle_columns(df)
    missing = required - set(df.columns)
    if missing:
        raise ValueError(
            f"Missing required column(s): {', '.join(sorted(missing))}. "
            "Expected columns: timestamp, load_kw, temperature_c "
            "(or Indian Kaggle aliases like datetime, Power demand, temp)."
        )

    df = df[["timestamp", "load_kw", "temperature_c"]].copy()
    parsed_ts = pd.to_datetime(df["timestamp"], errors="coerce")
    bad_ts_count = int(parsed_ts.isna().sum())
    if bad_ts_count > 0:
        if bad_ts_count == raw_rows or (bad_ts_count / max(raw_rows, 1)) > 0.05:
            raise ValueError(
                f"Found {bad_ts_count} invalid timestamp value(s). Use ISO format like '2025-01-01 00:00:00'."
            )
        df = df.loc[~parsed_ts.isna()].copy()
        df["timestamp"] = parsed_ts.loc[~parsed_ts.isna()]
    else:
        df["timestamp"] = parsed_ts

    df = df.sort_values("timestamp")
    before_dedup = len(df)
    df = df.drop_duplicates(subset=["timestamp"]).reset_index(drop=True)
    duplicates_removed = int(before_dedup - len(df))

    missing_counts: dict[str, int] = {}
    for col in ("load_kw", "temperature_c"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
        bad_num = int(df[col].isna().sum())
        if bad_num > 0:
            if (bad_num / max(len(df), 1)) > 0.10 or bad_num == len(df):
                raise ValueError(
                    f"Column '{col}' has {bad_num} missing/non-numeric value(s) (>10% limit); cannot safely impute."
                )
            df[col] = df[col].interpolate(method="linear").bfill().ffill()
        missing_counts[col] = bad_num

    if (df["load_kw"] < 0).any():
        raise ValueError("Column 'load_kw' cannot contain negative values.")
    if ((df["temperature_c"] < -40) | (df["temperature_c"] > 65)).any():
        raise ValueError("Column 'temperature_c' contains out-of-range temperatures (-40°C to 65°C allowed).")

    raw_interval_minutes = 60.0
    resampled_from_subhourly = False
    if len(df) >= 2:
        median_step = df["timestamp"].diff().dropna().median()
        if pd.notna(median_step):
            raw_interval_minutes = round(float(median_step.total_seconds() / 60.0), 2)
            if median_step < pd.Timedelta(minutes=45):
                resampled_from_subhourly = True
                df = (
                    df.set_index("timestamp")
                    .resample("1h")
                    .mean(numeric_only=True)
                    .dropna()
                    .reset_index()
                )
                df["load_kw"] = df["load_kw"].round(3)
                df["temperature_c"] = df["temperature_c"].round(2)

    if len(df) < 500:
        raise ValueError(
            f"Dataset has only {len(df)} hourly rows after processing. At least 500 hourly rows are required "
            "for 168h lag features and the 70/15/15 chronological split."
        )

    diffs = df["timestamp"].diff().dropna()
    hourly_gaps_count = int((diffs > pd.Timedelta(hours=1)).sum())
    zero_load_hours = int((df["load_kw"] <= 1e-3).sum())

    report = {
        "raw_rows": raw_rows,
        "final_hourly_rows": int(len(df)),
        "source_columns": source_cols,
        "mapped_kaggle_aliases": bool(mapped_kaggle),
        "dropped_invalid_timestamps": bad_ts_count,
        "duplicates_removed": duplicates_removed,
        "missing_load_imputed": missing_counts["load_kw"],
        "missing_temp_imputed": missing_counts["temperature_c"],
        "resampled_from_subhourly": resampled_from_subhourly,
        "raw_interval_minutes": raw_interval_minutes,
        "hourly_gaps_count": hourly_gaps_count,
        "zero_load_hours": zero_load_hours,
        "date_start": pd.to_datetime(df["timestamp"].iloc[0]).strftime("%Y-%m-%d %H:%M"),
        "date_end": pd.to_datetime(df["timestamp"].iloc[-1]).strftime("%Y-%m-%d %H:%M"),
    }
    return df, report


def validate_demand_dataframe(df: pd.DataFrame) -> pd.DataFrame:
    """Validate uploaded or loaded CSV columns, types, completeness, and minimum length."""
    validated, _ = validate_and_preprocess_demand_dataframe(df)
    return validated


def inspect_kaggle_india_dir(data_dir: Path) -> dict[str, Any]:
    """Inspect data/kaggle_india/ and report available CSV files and validation status honestly."""
    kaggle_dir = data_dir / "kaggle_india"
    kaggle_dir.mkdir(parents=True, exist_ok=True)
    csv_files = sorted(kaggle_dir.glob("*.csv"))
    entries: list[dict[str, Any]] = []
    for path in csv_files:
        item: dict[str, Any] = {
            "filename": path.name,
            "size_bytes": int(path.stat().st_size),
            "valid": False,
            "rows": None,
            "error": None,
        }
        try:
            raw_df = pd.read_csv(path)
            validated, report = validate_and_preprocess_demand_dataframe(raw_df)
            item["valid"] = True
            item["rows"] = int(len(validated))
            item["preprocessing"] = report
        except Exception as exc:
            item["error"] = str(exc)
        entries.append(item)

    valid_count = sum(1 for e in entries if e["valid"])
    if not entries:
        status = "empty"
        note = (
            "No CSV files found in data/kaggle_india/. GridSathi does not fabricate real-world datasets; "
            "place a downloaded Indian CSV in data/kaggle_india/ or upload one via the Load Forecast page."
        )
    elif valid_count == 0:
        status = "invalid"
        note = f"Found {len(entries)} CSV file(s) in data/kaggle_india/, but none passed time-series validation."
    else:
        status = "available"
        note = f"Found {valid_count} validated Indian CSV dataset(s) ready in data/kaggle_india/."

    return {
        "directory": str(kaggle_dir),
        "status": status,
        "available_files": entries,
        "note": note,
    }


def load_local_kaggle_india_csv(data_dir: Path, filename: str | None = None) -> DatasetBundle | None:
    """If the user placed a downloaded Indian Kaggle CSV in data/kaggle_india/, load it automatically."""
    kaggle_dir = data_dir / "kaggle_india"
    kaggle_dir.mkdir(parents=True, exist_ok=True)
    csv_files = sorted(kaggle_dir.glob("*.csv"))
    if not csv_files:
        return None
    if filename:
        target = next((f for f in csv_files if f.name == filename), None)
        if target is None:
            raise ValueError(f"Dataset '{filename}' not found in data/kaggle_india/.")
    else:
        target = csv_files[0]
    raw_df = pd.read_csv(target)
    validated, report = validate_and_preprocess_demand_dataframe(raw_df)
    return DatasetBundle(
        df=validated,
        source_type="kaggle_india",
        source_label=f"Indian Kaggle Dataset ({target.name})",
        injected_anomalies=[],
        preprocessing_report=report,
    )


def parse_uploaded_csv(csv_text: str, filename: str, save_path: Path | None = None) -> DatasetBundle:
    """Parse and validate CSV text uploaded by the user."""
    if not csv_text or not csv_text.strip():
        raise ValueError("Uploaded CSV file is empty.")
    try:
        raw_df = pd.read_csv(io.StringIO(csv_text))
    except Exception as exc:
        raise ValueError(f"Could not parse CSV: {exc}") from exc

    validated, report = validate_and_preprocess_demand_dataframe(raw_df)
    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        out = validated.copy()
        out["timestamp"] = out["timestamp"].dt.strftime("%Y-%m-%d %H:%M:%S")
        out.to_csv(save_path, index=False)

    clean_name = Path(filename).name if filename else "uploaded.csv"
    return DatasetBundle(
        df=validated,
        source_type="uploaded",
        source_label=f"Uploaded ({clean_name})",
        injected_anomalies=[],
        preprocessing_report=report,
    )
