"""Automated Stage 2 tests for GridSathi (Benchmark, MO-DQN, Trust Gate, Decision History, Copilot)."""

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


class Stage2Tests(unittest.TestCase):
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

    def test_critical_and_locked_appliances_never_move(self) -> None:
        # Lock washing_machine and verify it stays at usual_start across optimizer & manual Edit
        apps = copy.deepcopy(DEFAULT_APPLIANCES)
        for a in apps:
            if a["id"] == "washing_machine":
                a["locked"] = True
        payload = self.state.update_appliances(apps)
        dqn_starts = payload["scheduler"]["trust_gate_dqn"]["safe_schedule"]["starts"]
        bench_starts = payload["scheduler"]["trust_gate_benchmark"]["safe_schedule"]["starts"]

        for starts in (dqn_starts, bench_starts):
            self.assertEqual(starts["refrigerator"], 0)
            self.assertEqual(starts["medical_device"], 0)
            self.assertEqual(starts["washing_machine"], 19)

        # Even if user tries to manually edit locked/critical appliances, Trust Gate blocks those moves
        edited = self.state.submit_scheduler_decision(
            choice="Edit",
            source="dqn",
            edited_starts={"refrigerator": 5, "medical_device": 8, "washing_machine": 10, "dishwasher": 14},
            note="Test lock protection",
        )
        after_starts = edited["active_decision"]["after"]["starts"]
        self.assertEqual(after_starts["refrigerator"], 0)
        self.assertEqual(after_starts["medical_device"], 0)
        self.assertEqual(after_starts["washing_machine"], 19)
        self.assertEqual(after_starts["dishwasher"], 14)

    def test_deadlines_and_windows_preserved(self) -> None:
        payload = self.state.get_scheduler_payload()["scheduler"]
        for gate_key in ("trust_gate_benchmark", "trust_gate_dqn"):
            starts = payload[gate_key]["safe_schedule"]["starts"]
            for app in payload["effective_appliances"]:
                self.assertIn(starts[app["id"]], get_feasible_starts(app))

        # Manual edit with out-of-window start for AC (allowed start 18..20) gets clamped to feasible
        edited = self.state.submit_scheduler_decision(
            choice="Edit",
            source="dqn",
            edited_starts={"ac": 3},
        )
        ac_app = next(a for a in payload["effective_appliances"] if a["id"] == "ac")
        self.assertIn(edited["active_decision"]["after"]["starts"]["ac"], get_feasible_starts(ac_app))

    def test_high_uncertainty_forces_approval_and_caps_2h(self) -> None:
        self.state.set_scenario("Heatwave")
        payload = self.state.get_scheduler_payload()["scheduler"]
        for gate_key in ("trust_gate_benchmark", "trust_gate_dqn"):
            gate = payload[gate_key]
            self.assertTrue(gate["high_uncertainty_active"])
            self.assertTrue(gate["requires_approval"])
            for app in payload["effective_appliances"]:
                s = gate["safe_schedule"]["starts"][app["id"]]
                self.assertLessEqual(compute_shift_hours(s, app["usual_start"]), 2)

    def test_presets_pareto_and_dqn_vs_benchmark_gap(self) -> None:
        for preset in ("Save money", "Balanced", "Comfort first"):
            payload = self.state.run_scheduler(preset=preset, dqn_seed=42)
            sc = payload["scheduler"]
            self.assertEqual(sc["preset"], preset)
            self.assertEqual(len(sc["dqn_training"]["reward_curve"]), 220)
            self.assertGreater(len(sc["pareto_frontier"]), 0)
            self.assertIn("objective_gap_pct", sc["comparison_gap"])
            self.assertLessEqual(sc["trust_gate_benchmark"]["safe_schedule"]["cost_inr"], sc["baseline"]["cost_inr"] + 1e-6)

    def test_decision_history_persistence_accept_reject_edit(self) -> None:
        hist_path = self.root / "data" / "decision_history.json"
        before_count = len(json.loads(hist_path.read_text(encoding="utf-8")))

        self.state.submit_scheduler_decision(choice="Accept", source="dqn", note="Accept test")
        self.state.submit_scheduler_decision(choice="Reject", source="benchmark", note="Reject test")
        self.state.submit_scheduler_decision(
            choice="Edit",
            source="dqn",
            edited_starts={"dishwasher": 15, "water_heater": 6},
            note="Edit test",
        )

        saved = json.loads(hist_path.read_text(encoding="utf-8"))
        self.assertEqual(len(saved), before_count + 3)
        choices = [row["choice"] for row in saved[-3:]]
        self.assertEqual(choices, ["Accepted", "Rejected", "Edited"])
        for row in saved[-3:]:
            self.assertIn("before", row)
            self.assertIn("after", row)
            self.assertIn("safety_checks", row)
            self.assertIn("high_uncertainty_active", row)
            self.assertTrue(len(row["reason"]) > 10)

    def test_copilot_answers_stage2_questions(self) -> None:
        r1 = self.state.answer_copilot("Why was my washing machine moved?")
        self.assertEqual(r1["mode"], "rule-based")
        self.assertIn("₹", r1["answer"])
        self.assertNotIn("scheduled for Stage 2", r1["answer"])

        r2 = self.state.answer_copilot("How much can I save?")
        self.assertIn("₹", r2["answer"])
        self.assertIn("MO-DQN", r2["answer"])

    def test_no_dollars_in_scheduler_payload(self) -> None:
        payload = self.state.get_scheduler_payload()
        serialized = json.dumps(payload)
        self.assertNotIn("$", serialized)
        self.assertNotIn("USD", serialized)


if __name__ == "__main__":
    unittest.main()
