"""Automated Stage 3 tests for GridSathi (50-home Community Rebound Guard & Scenario Coupling)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.state_service import GridSathiState


class Stage3Tests(unittest.TestCase):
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

    def test_50_households_and_locks_deadlines_respected(self) -> None:
        rb = self.state.get_rebound_payload()["rebound"]
        self.assertEqual(rb["num_households"], 50)
        self.assertEqual(len(rb["chart_24h"]), 24)
        self.assertGreater(rb["transformer_capacity_kw"], 0.0)

        for case_key in ("unoptimized", "selfish", "rebound_guard"):
            case = rb["cases"][case_key]
            self.assertEqual(case["locks_violated"], 0)
            self.assertEqual(case["windows_violated"], 0)
            self.assertGreater(case["locks_checked"], 50)

        guard = rb["cases"]["rebound_guard"]
        selfish = rb["cases"]["selfish"]
        self.assertLess(guard["community_peak_kw"], selfish["community_peak_kw"])
        self.assertLess(guard["community_par"], selfish["community_par"])
        self.assertLessEqual(guard["hours_above_capacity"], selfish["hours_above_capacity"])

    def test_scenario_coupling_updates_rebound_and_scheduler(self) -> None:
        rb_normal = self.state.get_rebound_payload()["rebound"]

        self.state.set_scenario("EV Charging Rush")
        rb_ev = self.state.get_rebound_payload()["rebound"]
        fc_ev = self.state.get_forecast_payload(48)
        sc_ev = self.state.get_scheduler_payload()["scheduler"]
        self.assertEqual(rb_ev["scenario"], "EV Charging Rush")
        self.assertEqual(fc_ev["meta"]["scenario"], "EV Charging Rush")
        self.assertEqual(sc_ev["scenario"], "EV Charging Rush")
        self.assertGreater(
            rb_ev["cases"]["unoptimized"]["community_peak_kw"],
            rb_normal["cases"]["unoptimized"]["community_peak_kw"],
        )

        self.state.set_scenario("Heatwave")
        rb_hw = self.state.get_rebound_payload()["rebound"]
        self.assertGreater(
            rb_hw["cases"]["unoptimized"]["community_peak_kw"],
            rb_normal["cases"]["unoptimized"]["community_peak_kw"],
        )

    def test_rebound_copilot_and_currency_inr_only(self) -> None:
        ans = self.state.answer_copilot("How does Community Rebound Guard help?")
        self.assertEqual(ans["mode"], "rule-based")
        self.assertIn("50-Home Community Rebound Guard", ans["answer"])
        self.assertIn("₹", ans["answer"])

        serialized = json.dumps(self.state.get_rebound_payload())
        self.assertNotIn("$", serialized)
        self.assertNotIn("USD", serialized)


if __name__ == "__main__":
    unittest.main()
