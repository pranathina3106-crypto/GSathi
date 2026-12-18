"""Automated tests for Puma Optimizer (Abdollahzadeh et al., 2024) MO-DQN tuning & Trust Gate integration."""

from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.scheduler_service import DEFAULT_APPLIANCES, compute_shift_hours, get_feasible_starts
from backend.state_service import GridSathiState


class Stage5PumaTests(unittest.TestCase):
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

    def test_puma_tuning_outputs_trust_gate_and_invalidation(self) -> None:
        payload = self.state.run_puma_tuning(target_preset="Balanced", pop_size=4, max_iter=5, seed=42)
        puma = payload["puma_tuning"]
        self.assertIsNotNone(puma)
        self.assertEqual(puma["algorithm"], "Puma Optimizer (Abdollahzadeh et al., 2024)")
        self.assertEqual(puma["target_preset"], "Balanced")
        self.assertEqual(len(puma["convergence"]), 5)

        phases = [c["phase"] for c in puma["convergence"]]
        self.assertTrue(any("Inexperienced" in p for p in phases))
        self.assertTrue(any("Experienced" in p for p in phases))

        tw = puma["tuned_weights"]
        self.assertAlmostEqual(tw["w_cost"] + tw["w_par"] + tw["w_disc"], 1.0, places=2)
        for v in tw.values():
            self.assertGreaterEqual(v, 0.05)
            self.assertLessEqual(v, 0.85)

        # Verify Trust Gate & window/critical invariants on Puma schedule
        gate = puma["trust_gate_puma"]
        starts = gate["safe_schedule"]["starts"]
        for app in payload["scheduler"]["effective_appliances"]:
            self.assertIn(starts[app["id"]], get_feasible_starts(app))
        self.assertEqual(starts["refrigerator"], 0)
        self.assertEqual(starts["medical_device"], 0)

        # Verify Results & Copilot reflect Puma tuning and remain INR-only
        res = self.state.get_results_payload()
        self.assertTrue(res["measured"]["scheduler"]["puma_tuning"]["tuned"])
        ans = self.state.answer_copilot("How did Puma Optimizer tune the weights?")
        self.assertIn("Puma Optimizer", ans["answer"])
        self.assertIn("₹", ans["answer"])

        serialized = json.dumps({"scheduler": payload, "results": res, "copilot": ans})
        self.assertNotIn("$", serialized)
        self.assertNotIn("USD", serialized)

        # Scenario change must invalidate stale Puma results
        self.state.set_scenario("EV Charging Rush")
        self.assertIsNone(self.state.get_scheduler_payload()["puma_tuning"])

    def test_puma_respects_locks_and_heatwave_uncertainty_and_history(self) -> None:
        apps = copy.deepcopy(DEFAULT_APPLIANCES)
        for a in apps:
            if a["id"] == "washing_machine":
                a["locked"] = True
        self.state.update_appliances(apps)
        self.state.set_scenario("Heatwave")

        payload = self.state.run_puma_tuning(target_preset="Save money", pop_size=3, max_iter=4, seed=42)
        puma = payload["puma_tuning"]
        gate = puma["trust_gate_puma"]
        self.assertTrue(gate["high_uncertainty_active"])
        self.assertTrue(gate["requires_approval"])

        starts = gate["safe_schedule"]["starts"]
        self.assertEqual(starts["washing_machine"], 19)
        for app in payload["scheduler"]["effective_appliances"]:
            self.assertLessEqual(compute_shift_hours(starts[app["id"]], app["usual_start"]), 2)

        # Accept Puma-tuned schedule into Decision History
        dec = self.state.submit_scheduler_decision(choice="Accept", source="puma", note="Puma accept test")
        self.assertEqual(dec["active_decision"]["source_model"], "MO-DQN + Puma")
        self.assertEqual(dec["active_decision"]["choice"], "Accepted")


if __name__ == "__main__":
    unittest.main()
