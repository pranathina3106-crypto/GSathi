"""Automated Stage 4 & Acceptance Tests for GridSathi (SCADA, EV/PV/BESS, Budget, Isolation Forest, Health, Results)."""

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

from backend.scada_service import ScadaRelayController
from backend.scheduler_service import DEFAULT_APPLIANCES
from backend.state_service import GridSathiState


class Stage4Tests(unittest.TestCase):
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

    def test_scada_2x2_anova_dynamic_scipy(self) -> None:
        sc_normal = self.state.get_scada_payload()["anova"]
        self.assertEqual(len(sc_normal["cells"]), 4)
        self.assertEqual(sc_normal["total_observations"], 20)
        chiller_row = sc_normal["anova_table"][0]
        self.assertGreater(chiller_row["f_stat"], chiller_row["f_crit"])
        self.assertTrue(chiller_row["significant"])

        self.state.set_scenario("Heatwave")
        sc_hw = self.state.get_scada_payload()["anova"]
        self.assertNotEqual(sc_hw["cells"][3]["mean_kw"], sc_normal["cells"][3]["mean_kw"])

    def test_rapid_relay_toggle_rejected_and_scheduler_ac_interlock(self) -> None:
        # First command succeeds
        res1 = self.state.command_scada_relay("ac", "OFF")
        self.assertTrue(res1["last_command"]["accepted"])

        # Immediate second toggle is rejected due to 5-min (300s) dwell time
        res2 = self.state.command_scada_relay("ac", "ON")
        self.assertFalse(res2["last_command"]["accepted"])
        self.assertIn("REJECTED", res2["last_command"]["reason"])

        # Scheduler AC shift while AC relay is inside dwell window is blocked by SCADA interlock
        dec = self.state.submit_scheduler_decision(choice="Accept", source="benchmark")
        interlock = dec["active_decision"]["scada_ac_interlock"]
        if interlock["switched"]:
            self.assertFalse(interlock["passed"])
            self.assertEqual(dec["active_decision"]["after"]["starts"]["ac"], 18)

        # Verify max switches/hour limit directly with controlled timestamps
        ctrl = ScadaRelayController()
        base_t = ctrl.relays["chiller"]["last_switch_mono"] + 400.0
        for i in range(6):
            target = "OFF" if i % 2 == 0 else "ON"
            r = ctrl.command_relay("chiller", target, now_mono=base_t + i * 350.0)
            self.assertTrue(r["accepted"])
        r_over = ctrl.command_relay("chiller", "OFF", now_mono=base_t + 6 * 350.0)
        self.assertFalse(r_over["accepted"])
        self.assertIn("maximum", r_over["event"]["reason"])

    def test_ev_grid_and_battery_40_pct_floor(self) -> None:
        # Stress battery reserve with small capacity & low PV to verify hard 40% SoC floor
        gr = self.state.update_grid_config(num_evs=75, pv_kwp=1.0, battery_kwh=4.0)["grid"]
        self.assertEqual(gr["ev_fleet"]["num_evs"], 75)
        self.assertLess(
            gr["ev_fleet"]["modes"]["coordinated"]["max_voltage_drop_pct"],
            gr["ev_fleet"]["modes"]["uncoordinated"]["max_voltage_drop_pct"],
        )
        self.assertGreaterEqual(gr["pv_battery"]["min_soc_seen_pct"], 40.0)
        self.assertTrue(gr["pv_battery"]["reserve_guard_respected"])
        for hr in gr["pv_battery"]["hourly"]:
            self.assertGreaterEqual(hr["soc_pct"], 40.0)

    def test_budget_sentinel_never_trims_critical_or_locked(self) -> None:
        self.state.set_scenario("Budget Overrun")
        apps = copy.deepcopy(DEFAULT_APPLIANCES)
        for a in apps:
            if a["id"] == "washing_machine":
                a["locked"] = True
        self.state.update_appliances(apps)
        self.state.update_budget_config(5500.0)

        bud = self.state.get_health_payload()["health"]["budget"]
        self.assertTrue(bud["over_budget"])
        self.assertGreater(len(bud["trim_plan"]), 0)
        trimmed_ids = {t["appliance_id"] for t in bud["trim_plan"]}
        self.assertNotIn("refrigerator", trimmed_ids)
        self.assertNotIn("medical_device", trimmed_ids)
        self.assertNotIn("washing_machine", trimmed_ids)

    def test_isolation_forest_and_health_score(self) -> None:
        hl = self.state.get_health_payload()["health"]
        anom = hl["anomalies"]
        self.assertEqual(anom["injected_total"], 14)
        self.assertGreaterEqual(anom["injected_found"], 12)
        for item in anom["anomalies"]:
            self.assertEqual(item["label"], "Possible anomaly")

        hs = hl["health_score"]
        self.assertGreaterEqual(hs["total_score"], 0.0)
        self.assertLessEqual(hs["total_score"], 100.0)
        self.assertEqual(sum(c["weight"] for c in hs["components"]), 100)
        self.assertIn(hs["grade"], ("A+", "A", "B", "C", "D"))

    def test_results_copilot_and_inr_only(self) -> None:
        res = self.state.get_results_payload()
        self.assertIn("measured", res)
        self.assertIn("synopsis_reference", res)

        for q in (
            "What does SCADA ANOVA show?",
            "Is my battery reserve enough?",
            "How is my budget looking?",
            "What is my energy health score?",
        ):
            ans = self.state.answer_copilot(q)
            self.assertEqual(ans["mode"], "rule-based")
            self.assertTrue(len(ans["answer"]) > 20)

        for payload in (
            self.state.get_scada_payload(),
            self.state.get_grid_payload(),
            self.state.get_health_payload(),
            res,
        ):
            s = json.dumps(payload)
            self.assertNotIn("$", s)
            self.assertNotIn("USD", s)


if __name__ == "__main__":
    unittest.main()
