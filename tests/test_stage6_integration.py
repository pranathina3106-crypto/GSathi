"""Automated Stage 6 tests for Exportable Reports (PDF/CSV/JSON/MD), Indian CSV Preprocessing & API Routes."""

from __future__ import annotations

import csv
import io
import json
import socket
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd
import uvicorn

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import backend.main as main_mod
from backend.data_service import inspect_kaggle_india_dir, validate_and_preprocess_demand_dataframe
from backend.forecast_service import compute_regression_metrics
from backend.state_service import GridSathiState


class Stage6IntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp_dir = tempfile.TemporaryDirectory()
        cls.root = Path(cls.tmp_dir.name)
        cls.state = GridSathiState(cls.root)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp_dir.cleanup()

    def setUp(self) -> None:
        self.state.reset(reset_data=False)

    def test_export_reports_pdf_csv_json_md_use_actual_results(self) -> None:
        results = self.state.get_results_payload()
        measured_r2 = str(results["measured"]["forecast"]["metrics"]["r2"])
        measured_cost = str(results["measured"]["scheduler"]["mo_dqn"]["cost_inr"])

        # PDF
        pdf_bytes, mime_pdf, fname_pdf = self.state.export_validation_report("pdf")
        self.assertEqual(mime_pdf, "application/pdf")
        self.assertTrue(fname_pdf.endswith(".pdf"))
        self.assertTrue(pdf_bytes.startswith(b"%PDF-1.4"))
        self.assertTrue(pdf_bytes.strip().endswith(b"%%EOF"))
        self.assertIn(b"GridSathi", pdf_bytes)
        self.assertIn(measured_r2.encode("ascii"), pdf_bytes)

        # CSV
        csv_bytes, mime_csv, fname_csv = self.state.export_validation_report("csv")
        self.assertIn("text/csv", mime_csv)
        self.assertTrue(fname_csv.endswith(".csv"))
        rows = list(csv.reader(io.StringIO(csv_bytes.decode("utf-8"))))
        self.assertGreater(len(rows), 40)
        flat_csv = csv_bytes.decode("utf-8")
        self.assertIn(measured_r2, flat_csv)
        self.assertIn(measured_cost, flat_csv)

        # JSON
        json_bytes, mime_json, fname_json = self.state.export_validation_report("json")
        self.assertIn("application/json", mime_json)
        self.assertTrue(fname_json.endswith(".json"))
        parsed = json.loads(json_bytes.decode("utf-8"))
        self.assertEqual(
            parsed["measured_results"]["forecast"]["metrics"]["r2"],
            results["measured"]["forecast"]["metrics"]["r2"],
        )
        self.assertGreater(len(parsed["observations_and_conclusions"]), 3)
        self.assertEqual(len(parsed["next_24h_forecast_points"]), 24)

        # Markdown
        md_bytes, mime_md, fname_md = self.state.export_validation_report("md")
        self.assertIn("text/markdown", mime_md)
        self.assertTrue(fname_md.endswith(".md"))
        md_text = md_bytes.decode("utf-8")
        self.assertIn("# GridSathi", md_text)
        self.assertIn(measured_r2, md_text)
        self.assertIn("Final Observations & Conclusions", md_text)

        # Invalid format
        with self.assertRaises(ValueError):
            self.state.export_validation_report("xlsx")

    def test_kaggle_india_inspection_preprocessing_and_load(self) -> None:
        # Empty folder must report status='empty' without fabricating files
        scan_empty = inspect_kaggle_india_dir(self.root / "data")
        self.assertEqual(scan_empty["status"], "empty")
        self.assertEqual(len(scan_empty["available_files"]), 0)

        # Create a realistic dirty Indian Kaggle 5-min CSV (duplicates + <=10% NaNs) inside isolated temp dir
        ts = pd.date_range("2024-06-01", periods=540 * 12, freq="5min")
        load_vals = 3200.0 + 600.0 * np.sin(np.arange(len(ts)) * 2 * np.pi / (12 * 24))
        temp_vals = 28.0 + 5.0 * np.sin(np.arange(len(ts)) * 2 * np.pi / (12 * 24))
        df_dirty = pd.DataFrame({
            "datetime": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "Power demand": load_vals,
            "temp": temp_vals,
        })
        # Inject small sensor gaps (NaN) and duplicate rows
        df_dirty.loc[15, "Power demand"] = np.nan
        df_dirty.loc[42, "temp"] = np.nan
        df_dirty = pd.concat([df_dirty, df_dirty.iloc[:3]], ignore_index=True)

        kaggle_file = self.root / "data" / "kaggle_india" / "delhi_sample.csv"
        kaggle_file.parent.mkdir(parents=True, exist_ok=True)
        df_dirty.to_csv(kaggle_file, index=False)

        scan_ready = inspect_kaggle_india_dir(self.root / "data")
        self.assertEqual(scan_ready["status"], "available")
        self.assertEqual(len(scan_ready["available_files"]), 1)
        self.assertTrue(scan_ready["available_files"][0]["valid"])

        # Load via GridSathiState and verify forecast + scheduler + preprocessing report
        meta = self.state.load_kaggle_dataset("delhi_sample.csv")
        self.assertEqual(meta["data_source_type"], "kaggle_india")
        prep = meta["preprocessing_report"]
        self.assertTrue(prep["mapped_kaggle_aliases"])
        self.assertTrue(prep["resampled_from_subhourly"])
        self.assertEqual(prep["duplicates_removed"], 3)
        self.assertEqual(prep["missing_load_imputed"], 1)
        self.assertEqual(prep["missing_temp_imputed"], 1)

        fc = self.state.get_forecast_payload(48)
        self.assertGreater(fc["metrics"]["coverage_pct"], 80.0)
        sc = self.state.get_scheduler_payload()
        self.assertIn("trust_gate_dqn", sc["scheduler"])

        # Clean up temp kaggle file so subsequent tests use synthetic baseline
        kaggle_file.unlink()
        self.state.reset(reset_data=True)

    def test_mape_validity_on_zero_load_rows(self) -> None:
        y_true = np.array([0.0, 10.0, 20.0, 0.0, 30.0])
        y_pred = np.array([0.2, 11.0, 18.0, 0.1, 33.0])
        m = compute_regression_metrics(y_true, y_pred, y_pred - 2.0, y_pred + 2.0)
        self.assertTrue(m["mape_valid"])
        self.assertEqual(m["mape_excluded_zero_count"], 2)
        self.assertLess(m["mape"], 20.0)

        m_all_zero = compute_regression_metrics(
            np.zeros(4), np.ones(4), np.zeros(4), np.full(4, 2.0)
        )
        self.assertFalse(m_all_zero["mape_valid"])
        self.assertEqual(m_all_zero["mape_excluded_zero_count"], 4)

    def test_fastapi_endpoints_smoke(self) -> None:
        orig_state = main_mod.state
        server = None
        thread = None
        try:
            main_mod.state = self.state
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
                sock.bind(("127.0.0.1", 0))
                port = sock.getsockname()[1]

            config = uvicorn.Config(main_mod.app, host="127.0.0.1", port=port, log_level="error")
            server = uvicorn.Server(config)
            thread = threading.Thread(target=server.run, daemon=True)
            thread.start()

            base_url = f"http://127.0.0.1:{port}"
            for _ in range(40):
                try:
                    with urllib.request.urlopen(f"{base_url}/api/health", timeout=1) as r:
                        if r.status == 200:
                            break
                except Exception:
                    time.sleep(0.1)

            for path in (
                "/",
                "/static/app.js",
                "/api/health",
                "/api/state",
                "/api/overview",
                "/api/forecast",
                "/api/data/datasets",
                "/api/scheduler",
                "/api/rebound",
                "/api/scada",
                "/api/grid",
                "/api/budget-health",
                "/api/results",
                "/api/results/export?fmt=pdf",
                "/api/results/export?fmt=csv",
                "/api/results/export?fmt=json",
                "/api/results/export?fmt=md",
            ):
                with urllib.request.urlopen(f"{base_url}{path}", timeout=5) as resp:
                    self.assertEqual(resp.status, 200, f"GET {path} returned {resp.status}")
                    body = resp.read()
                    self.assertGreater(len(body), 0)

            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(f"{base_url}/api/results/export?fmt=invalid", timeout=5)
            self.assertEqual(ctx.exception.code, 400)
        finally:
            if server is not None:
                server.should_exit = True
            if thread is not None:
                thread.join(timeout=3)
            main_mod.state = orig_state


if __name__ == "__main__":
    unittest.main()
