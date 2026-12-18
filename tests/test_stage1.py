"""Automated Stage 1 tests for GridSathi (data, zero-leakage forecast, conformal intervals, shared state)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.data_service import (
    DEFAULT_TARIFF_TIERS,
    generate_bengaluru_synthetic_year,
    parse_uploaded_csv,
    validate_tariff_tiers,
)
from backend.forecast_service import build_features, train_and_calibrate
from backend.state_service import GridSathiState


class Stage1Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp_dir.name)
        cls.state = GridSathiState(cls.root)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp_dir.cleanup()

    def test_synthetic_data_determinism(self) -> None:
        b1 = generate_bengaluru_synthetic_year(seed=42)
        b2 = generate_bengaluru_synthetic_year(seed=42)
        self.assertEqual(len(b1.df), 8760)
        self.assertListEqual(list(b1.df.columns), ["timestamp", "load_kw", "temperature_c"])
        self.assertTrue(np.allclose(b1.df["load_kw"].to_numpy(), b2.df["load_kw"].to_numpy()))
        self.assertGreaterEqual(len(b1.injected_anomalies), 10)

    def test_csv_validation_errors(self) -> None:
        with self.assertRaises(ValueError):
            parse_uploaded_csv("timestamp,load_kw\n2025-01-01 00:00:00,10.0\n", "bad_cols.csv")

        # Too few rows
        rows = ["timestamp,load_kw,temperature_c"]
        ts = pd.date_range("2025-01-01", periods=100, freq="h")
        for t in ts:
            rows.append(f"{t},12.5,24.0")
        with self.assertRaises(ValueError):
            parse_uploaded_csv("\n".join(rows), "short.csv")

        # Negative load
        rows = ["timestamp,load_kw,temperature_c"]
        ts = pd.date_range("2025-01-01", periods=520, freq="h")
        for idx, t in enumerate(ts):
            val = -1.0 if idx == 10 else 12.5
            rows.append(f"{t},{val},24.0")
        with self.assertRaises(ValueError):
            parse_uploaded_csv("\n".join(rows), "neg.csv")

    def test_zero_leakage_and_chronological_split(self) -> None:
        df = self.state.bundle.df.copy()
        feat_df = build_features(df)

        # Verify lag_24h at row i equals load_kw at row i - 24 in original df (aligned by timestamp)
        idx_map = dict(zip(df["timestamp"], df["load_kw"]))
        sample_row = feat_df.iloc[50]
        ts_24h_ago = pd.to_datetime(sample_row["timestamp"]) - pd.Timedelta(hours=24)
        self.assertAlmostEqual(float(sample_row["lag_24h"]), float(idx_map[ts_24h_ago]), places=4)

        # Chronological split check
        n = len(feat_df)
        n_train = int(n * 0.70)
        n_cal = int(n * 0.15)
        train_max = pd.to_datetime(feat_df.iloc[:n_train]["timestamp"]).max()
        cal_min = pd.to_datetime(feat_df.iloc[n_train : n_train + n_cal]["timestamp"]).min()
        cal_max = pd.to_datetime(feat_df.iloc[n_train : n_train + n_cal]["timestamp"]).max()
        test_min = pd.to_datetime(feat_df.iloc[n_train + n_cal :]["timestamp"]).min()
        self.assertLess(train_max, cal_min)
        self.assertLess(cal_max, test_min)

    def test_per_hour_conformal_variation_and_coverage(self) -> None:
        fc = self.state.get_forecast_payload(168)
        widths = [row["half_width_kw"] for row in fc["hourly_conformal_table"]]
        self.assertEqual(len(widths), 24)
        self.assertGreater(max(widths), min(widths))
        self.assertGreaterEqual(fc["metrics"]["coverage_pct"], 90.0)
        self.assertGreater(fc["metrics"]["r2"], 0.85)

    def test_scenario_consistency_and_heatwave_uncertainty(self) -> None:
        self.state.reset(reset_data=False)
        ov_normal = self.state.get_overview_payload()
        fc_normal = self.state.get_forecast_payload(48)
        self.assertEqual(ov_normal["meta"]["scenario"], fc_normal["meta"]["scenario"])
        self.assertEqual(ov_normal["kpis"]["next_24h_peak_kw"], fc_normal["next_24h_forecast"]["peak_kw"])

        self.state.set_scenario("Heatwave")
        ov_hw = self.state.get_overview_payload()
        self.assertTrue(ov_hw["kpis"]["high_uncertainty_any"])
        self.assertGreater(ov_hw["kpis"]["next_24h_peak_kw"], ov_normal["kpis"]["next_24h_peak_kw"])
        self.state.reset(reset_data=False)

    def test_tariff_validation(self) -> None:
        valid = validate_tariff_tiers(DEFAULT_TARIFF_TIERS)
        self.assertEqual(len(valid), 3)
        with self.assertRaises(ValueError):
            validate_tariff_tiers([{"label": "Partial", "start_hour": 0, "end_hour": 12, "rate_inr": 5.0}])

    def test_decision_history_file_initialized(self) -> None:
        hist_path = self.root / "data" / "decision_history.json"
        self.assertTrue(hist_path.exists())
        self.assertEqual(json.loads(hist_path.read_text(encoding="utf-8")), [])

    def test_indian_kaggle_delhi_5min_csv_resampling(self) -> None:
        # 520 hours * 12 (5-min intervals) = 6,240 rows using Kaggle Delhi schema
        ts = pd.date_range("2024-05-01", periods=520 * 12, freq="5min")
        df_5m = pd.DataFrame({
            "datetime": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "Power demand": np.linspace(3500.0, 4800.0, len(ts)),
            "temp": np.full(len(ts), 31.5),
        })
        bundle = parse_uploaded_csv(df_5m.to_csv(index=False), "delhi_5min.csv")
        self.assertEqual(len(bundle.df), 520)
        self.assertListEqual(list(bundle.df.columns), ["timestamp", "load_kw", "temperature_c"])

    def test_all_pricing_in_rupees_no_dollars(self) -> None:
        ov = self.state.get_overview_payload()
        serialized = json.dumps(ov)
        self.assertNotIn("$", serialized)
        self.assertNotIn("USD", serialized)
        self.assertEqual(ov["meta"]["currency"]["code"], "INR")
        self.assertEqual(ov["meta"]["currency"]["symbol"], "₹")


if __name__ == "__main__":
    unittest.main()
