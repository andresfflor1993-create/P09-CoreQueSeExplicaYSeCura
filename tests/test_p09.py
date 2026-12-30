"""Suite de pruebas automatizadas para P09 · Core que se explica y se cura."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engine.balance import check_balance
from engine.diagnose import diagnose_scenario
from engine.executor import BoundedExecutor
from engine.remedy import get_remedy_by_id, rehearse_in_twin
from engine.restart import issue_restart_certificate
from engine.simulator import evaluate_scenario, get_program_card, get_scenario_by_id


class TestP09CoreCurable(unittest.TestCase):
    def test_sc01_detects_exact_unbalance_and_blocks_retry(self) -> None:
        sc = get_scenario_by_id("SC-01")
        assert sc is not None
        res = evaluate_scenario(sc)
        self.assertEqual(res["balance"]["status"], "DESCUADRADO")
        self.assertEqual(res["balance"]["net_difference"], "1420000.00")
        self.assertEqual(res["certificate"]["verdict"], "NO_SEGURO")
        self.assertFalse(res["certificate"]["retry_allowed"])

    def test_one_peso_difference_is_always_no_seguro(self) -> None:
        sc = {
            "id": "PROP-1COP",
            "date": "2026-12-29",
            "replica_lag_seconds": 5,
            "active_sessions": 0,
            "entries": [
                {"trn_ref_no": "R1", "ac_branch": "001", "currency": "COP", "trn_dt": "2026-12-29", "drcr_ind": "D", "lcy_amount": "1000.00"},
                {"trn_ref_no": "R1", "ac_branch": "001", "currency": "COP", "trn_dt": "2026-12-29", "drcr_ind": "C", "lcy_amount": "999.00"},
            ],
            "expected_gl_total": "1000.00",
            "actual_gl_total": "999.00",
        }
        bal = check_balance(sc)
        self.assertEqual(bal["status"], "DESCUADRADO")
        self.assertEqual(bal["net_difference"], "1.00")
        cert = issue_restart_certificate(sc, get_program_card("CL_ACCR"), bal, action="REINTENTAR")
        self.assertEqual(cert["verdict"], "NO_SEGURO")

    def test_omit_accounting_program_always_no_seguro(self) -> None:
        sc = get_scenario_by_id("SC-02")
        assert sc is not None
        bal = check_balance(sc)
        self.assertEqual(bal["status"], "CUADRADO")
        cert = issue_restart_certificate(sc, get_program_card("IC_LIQD"), bal, action="OMITIR")
        self.assertEqual(cert["verdict"], "NO_SEGURO")

    def test_replica_lag_produces_sin_prueba(self) -> None:
        sc = get_scenario_by_id("SC-03")
        assert sc is not None
        res = evaluate_scenario(sc)
        self.assertEqual(res["balance"]["status"], "SIN_PRUEBA")
        self.assertEqual(res["certificate"]["verdict"], "SIN_PRUEBA")
        self.assertFalse(res["certificate"]["retry_allowed"])

    def test_normal_night_is_seguro(self) -> None:
        sc = get_scenario_by_id("SC-04")
        assert sc is not None
        res = evaluate_scenario(sc)
        self.assertEqual(res["balance"]["status"], "CUADRADO")
        self.assertEqual(res["certificate"]["verdict"], "SEGURO")
        self.assertTrue(res["certificate"]["retry_allowed"])

    def test_diagnosis_without_ai_orders_causes(self) -> None:
        sc = get_scenario_by_id("SC-01")
        assert sc is not None
        bal = check_balance(sc)
        diag = diagnose_scenario(sc, bal)
        self.assertEqual(diag["mode"], "DETERMINISTICO_SIN_IA")
        self.assertGreaterEqual(len(diag["causes"]), 2)
        self.assertGreaterEqual(len(diag["discarded"]), 1)

    def test_twin_rehearsal_all_steps_pass(self) -> None:
        res = rehearse_in_twin("TPL-03")
        self.assertTrue(res["ok"])
        self.assertEqual(res["twin_rehearsal"]["status"], "APROBADO")
        self.assertEqual(len(res["twin_rehearsal"]["steps"]), 4)

    def test_executor_blocks_raw_sql_and_enforces_maker_checker(self) -> None:
        ex = BoundedExecutor()
        sc = get_scenario_by_id("SC-01")
        assert sc is not None
        ev = evaluate_scenario(sc)
        tpl = get_remedy_by_id("TPL-05")

        raw = ex.request_action("SC-01", tpl, ev["certificate"], actor="ana", raw_sql="DROP TABLE x;")
        self.assertFalse(raw["ok"])

        req = ex.request_action("SC-01", tpl, ev["certificate"], actor="ana")
        self.assertTrue(req["ok"])
        req_id = req["request"]["id"]
        self.assertEqual(req["request"]["required_signatures"], 2)

        same = ex.sign_action(req_id, actor="ana", decision="APPROVE")
        self.assertFalse(same["ok"])

        rej_no_reason = ex.sign_action(req_id, actor="carlos", decision="REJECT", reason="")
        self.assertFalse(rej_no_reason["ok"])

        ok = ex.sign_action(req_id, actor="carlos", decision="APPROVE")
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["request"]["status"], "APROBADA_Y_ENSAYADA")

    def test_kill_switch_blocks_requests(self) -> None:
        ex = BoundedExecutor()
        ex.toggle_kill_switch(True, actor="operador")
        sc = get_scenario_by_id("SC-01")
        assert sc is not None
        ev = evaluate_scenario(sc)
        tpl = get_remedy_by_id("TPL-03")
        blocked = ex.request_action("SC-01", tpl, ev["certificate"], actor="operador")
        self.assertFalse(blocked["ok"])

    def test_preapproved_list_starts_empty(self) -> None:
        content = (REPO_ROOT / "specs" / "lista-preaprobada.yaml").read_text(encoding="utf-8")
        self.assertIn("acciones: []", content)


if __name__ == "__main__":
    unittest.main()
