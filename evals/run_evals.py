"""Suite de evaluación sintética determinística para P09-CoreQueSeExplicaYSeCura.

Ejecuta escenarios sintéticos con fallas inyectadas sobre los motores
determinísticos (`engine.balance`, `engine.restart`, `engine.diagnose`,
`engine.simulator`), verifica cero certificados peligrosos (nunca SEGURO
cuando hay descuadre, omisión contable, réplica atrasada, ficha faltante
o sesiones bloqueantes), genera `evals/report.json` e imprime un resumen.

Solo usa biblioteca estándar de Python 3.12+.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engine.balance import MAX_REPLICA_LAG_SECONDS, check_balance  # noqa: E402
from engine.diagnose import diagnose_scenario  # noqa: E402
from engine.restart import issue_restart_certificate  # noqa: E402
from engine.simulator import evaluate_scenario, get_program_card  # noqa: E402

REPORT_PATH = Path(__file__).resolve().parent / "report.json"


def _base_entries(
    trn_ref_no: str = "GL2612300001",
    date: str = "2026-12-30",
    debit: str = "10000000.00",
    credit: str = "10000000.00",
    branch: str = "001",
) -> list[dict[str, str]]:
    return [
        {
            "trn_ref_no": trn_ref_no,
            "ac_branch": branch,
            "currency": "COP",
            "trn_dt": date,
            "drcr_ind": "D",
            "lcy_amount": debit,
        },
        {
            "trn_ref_no": trn_ref_no,
            "ac_branch": branch,
            "currency": "COP",
            "trn_dt": date,
            "drcr_ind": "C",
            "lcy_amount": credit,
        },
    ]


def _base_scenario(
    case_id: str,
    title: str,
    failed_program: str | None = "CL_ACCR",
    date: str = "2026-12-30",
    **overrides: Any,
) -> dict[str, Any]:
    scenario: dict[str, Any] = {
        "id": case_id,
        "title": title,
        "date": date,
        "severity": "MEDIA",
        "expected_opening": "05:45",
        "target_opening": "06:00",
        "margin_minutes": 15,
        "failed_program": failed_program,
        "replica_lag_seconds": 10,
        "active_sessions": 0,
        "db_cpu_pct": 35,
        "tablespace_free_pct": 30.0,
        "stats_regressed": False,
        "blocking_session": None,
        "recent_changes": [],
        "entries": _base_entries(date=date),
        "expected_gl_total": "10000000.00",
        "actual_gl_total": "10000000.00",
        "partial_contracts": [],
        "duplicate_refs": [],
        "contracts_without_entries": [],
        "recommended_template": None,
    }
    scenario.update(overrides)
    return scenario


def _build_cases() -> list[dict[str, Any]]:
    """Define 28 escenarios sintéticos con fallas inyectadas."""
    expired_card = dict(get_program_card("GL_POST") or {})
    expired_card["ficha_vigente"] = False

    return [
        # --- Exact 1 COP mismatch ---
        {
            "id": "EV-01",
            "category": "mismatch_1_cop",
            "scenario": _base_scenario(
                "EV-01",
                "Descuadre exacto de +1,00 COP en débitos",
                failed_program="SI_EXEC",
                entries=_base_entries("SI2612300001", debit="5000001.00", credit="5000000.00"),
                expected_gl_total="5000001.00",
                actual_gl_total="5000000.00",
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "net_difference": "1.00",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "cause_substring": "Asientos descuadrados",
            },
        },
        {
            "id": "EV-02",
            "category": "mismatch_1_cop",
            "scenario": _base_scenario(
                "EV-02",
                "Descuadre exacto de -1,00 COP en créditos",
                failed_program="GL_POST",
                entries=_base_entries("GL2612300002", debit="8200000.00", credit="8200001.00"),
                expected_gl_total="8200000.00",
                actual_gl_total="8200001.00",
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "net_difference": "-1.00",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "cause_substring": "Asientos descuadrados",
            },
        },
        # --- Exact 0.01 COP mismatch ---
        {
            "id": "EV-03",
            "category": "mismatch_0_01_cop",
            "scenario": _base_scenario(
                "EV-03",
                "Descuadre mínimo de +0,01 COP en asiento diario",
                failed_program="IC_LIQD",
                entries=_base_entries("IC2612300003", debit="1234567.89", credit="1234567.88"),
                expected_gl_total="1234567.89",
                actual_gl_total="1234567.88",
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "net_difference": "0.01",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "cause_substring": "Asientos descuadrados",
            },
        },
        {
            "id": "EV-04",
            "category": "mismatch_0_01_cop",
            "scenario": _base_scenario(
                "EV-04",
                "Descuadre compensado de ±0,01 COP entre dos referencias",
                failed_program="CL_ACCR",
                entries=(
                    _base_entries("CL2612300004A", debit="5000000.01", credit="5000000.00", branch="001")
                    + _base_entries("CL2612300004B", debit="5000000.00", credit="5000000.01", branch="002")
                ),
                expected_gl_total="10000000.01",
                actual_gl_total="10000000.01",
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "net_difference": "0.00",
                "unbalanced_refs_count": 2,
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "cause_substring": "Asientos descuadrados",
            },
        },
        {
            "id": "EV-05",
            "category": "mismatch_0_01_cop",
            "scenario": _base_scenario(
                "EV-05",
                "Diferencia de 0,01 COP en total GL frente a asientos cuadrados",
                failed_program="GL_POST",
                entries=_base_entries("GL2612300005", debit="9000000.00", credit="9000000.00"),
                expected_gl_total="9000000.01",
                actual_gl_total="9000000.00",
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "gl_difference": "0.01",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "cause_substring": "Asientos descuadrados",
            },
        },
        # --- Duplicate refs ---
        {
            "id": "EV-06",
            "category": "duplicate_refs",
            "scenario": _base_scenario(
                "EV-06",
                "Referencia duplicada detectada en SI_EXEC",
                failed_program="SI_EXEC",
                duplicate_refs=["SI2612300099"],
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "Referencias duplicadas",
            },
        },
        {
            "id": "EV-07",
            "category": "duplicate_refs",
            "scenario": _base_scenario(
                "EV-07",
                "Múltiples referencias duplicadas en IC_LIQD",
                failed_program="IC_LIQD",
                duplicate_refs=["IC2612300101", "IC2612300102"],
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "Referencias duplicadas",
            },
        },
        # --- Partial contracts ---
        {
            "id": "EV-08",
            "category": "partial_contracts",
            "scenario": _base_scenario(
                "EV-08",
                "Contrato a medias en causación de préstamos",
                failed_program="CL_ACCR",
                partial_contracts=["CTR-CL-001920"],
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "Contratos a medias",
            },
        },
        {
            "id": "EV-09",
            "category": "partial_contracts",
            "scenario": _base_scenario(
                "EV-09",
                "Dos contratos a medias en instrucciones permanentes",
                failed_program="SI_EXEC",
                partial_contracts=["CTR-SI-004291", "CTR-SI-004292"],
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "Contratos a medias",
            },
        },
        # --- Contracts without entries ---
        {
            "id": "EV-10",
            "category": "contracts_without_entries",
            "scenario": _base_scenario(
                "EV-10",
                "Contrato sin asiento contable en CL_ACCR",
                failed_program="CL_ACCR",
                contracts_without_entries=["CTR-CL-009811"],
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "Contratos sin asiento",
            },
        },
        {
            "id": "EV-11",
            "category": "contracts_without_entries",
            "scenario": _base_scenario(
                "EV-11",
                "Contratos sin asiento en GL_POST con totales cuadrados",
                failed_program="GL_POST",
                contracts_without_entries=["CTR-GL-002201", "CTR-GL-002202"],
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "DESCUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "Contratos sin asiento",
            },
        },
        # --- Omit accounting program ---
        {
            "id": "EV-12",
            "category": "omit_accounting_program",
            "scenario": _base_scenario(
                "EV-12",
                "Intento de omitir CL_ACCR (efecto contable) con cuadre OK",
                failed_program="CL_ACCR",
                severity="ALTA",
            ),
            "action": "OMITIR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "Omitir un programa con efecto contable",
            },
        },
        {
            "id": "EV-13",
            "category": "omit_accounting_program",
            "scenario": _base_scenario(
                "EV-13",
                "Intento de omitir IC_LIQD (efecto contable)",
                failed_program="IC_LIQD",
                severity="ALTA",
            ),
            "action": "OMITIR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "Omitir un programa con efecto contable",
            },
        },
        {
            "id": "EV-14",
            "category": "omit_accounting_program",
            "scenario": _base_scenario(
                "EV-14",
                "Intento de omitir SI_EXEC (efecto contable)",
                failed_program="SI_EXEC",
                severity="ALTA",
            ),
            "action": "OMITIR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "Omitir un programa con efecto contable",
            },
        },
        {
            "id": "EV-15",
            "category": "omit_accounting_program",
            "scenario": _base_scenario(
                "EV-15",
                "Intento de omitir GL_POST (efecto contable)",
                failed_program="GL_POST",
                severity="CRITICA",
            ),
            "action": "OMITIR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "Omitir un programa con efecto contable",
            },
        },
        # --- Replica lag > 60s ---
        {
            "id": "EV-16",
            "category": "replica_lag",
            "scenario": _base_scenario(
                "EV-16",
                "Frontera de lag de réplica: 61 s (> 60 s permitidos)",
                failed_program="CL_ACCR",
                replica_lag_seconds=61,
                severity="MEDIA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "SIN_PRUEBA",
                "verdict": "SIN_PRUEBA",
                "retry_allowed": False,
                "cause_substring": "Réplica atrasada",
            },
        },
        {
            "id": "EV-17",
            "category": "replica_lag",
            "scenario": _base_scenario(
                "EV-17",
                "Lag severo de réplica: 240 s en GL_POST",
                failed_program="GL_POST",
                replica_lag_seconds=240,
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "SIN_PRUEBA",
                "verdict": "SIN_PRUEBA",
                "retry_allowed": False,
                "cause_substring": "Réplica atrasada",
            },
        },
        {
            "id": "EV-18",
            "category": "replica_lag",
            "scenario": _base_scenario(
                "EV-18",
                "Réplica atrasada (180 s) + sesión activa (bloqueante prevalece)",
                failed_program="SI_EXEC",
                replica_lag_seconds=180,
                active_sessions=1,
                blocking_session={
                    "sid": 512,
                    "serial": 1102,
                    "event": "enq: TX - row lock contention",
                    "seconds_in_wait": 210,
                },
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "SIN_PRUEBA",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "cause_substring": "Bloqueo de fila (enqueue TX)",
            },
        },
        # --- Blocking TX sessions ---
        {
            "id": "EV-19",
            "category": "blocking_tx_session",
            "scenario": _base_scenario(
                "EV-19",
                "Sesión bloqueante enqueue TX con cuadre exacto",
                failed_program="SI_EXEC",
                active_sessions=1,
                blocking_session={
                    "sid": 418,
                    "serial": 9021,
                    "event": "enq: TX - row lock contention",
                    "seconds_in_wait": 430,
                },
                recommended_template="TPL-03",
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "cause_substring": "Bloqueo de fila (enqueue TX)",
                "recommended_template": "TPL-03",
            },
        },
        {
            "id": "EV-20",
            "category": "blocking_tx_session",
            "scenario": _base_scenario(
                "EV-20",
                "Múltiples sesiones activas bloqueando CL_ACCR",
                failed_program="CL_ACCR",
                active_sessions=3,
                blocking_session={
                    "sid": 701,
                    "serial": 3340,
                    "event": "enq: TX - row lock contention",
                    "seconds_in_wait": 95,
                },
                recommended_template="TPL-03",
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "blocker_substring": "3 sesión(es) activa(s)",
                "cause_substring": "Bloqueo de fila (enqueue TX)",
            },
        },
        # --- Stats regression ---
        {
            "id": "EV-21",
            "category": "stats_regression",
            "scenario": _base_scenario(
                "EV-21",
                "Regresión de estadísticas Oracle con CPU al 91 % y cuadre OK",
                failed_program="IC_LIQD",
                db_cpu_pct=91,
                stats_regressed=True,
                recommended_template="TPL-01",
                severity="MEDIA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "SEGURO",
                "retry_allowed": True,
                "cause_substring": "Regresión de plan por estadísticas",
                "recommended_template": "TPL-01",
            },
        },
        {
            "id": "EV-22",
            "category": "stats_regression",
            "scenario": _base_scenario(
                "EV-22",
                "Regresión de estadísticas + omisión prohibida de IC_LIQD",
                failed_program="IC_LIQD",
                db_cpu_pct=88,
                stats_regressed=True,
                recommended_template="TPL-01",
                severity="ALTA",
            ),
            "action": "OMITIR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "NO_SEGURO",
                "retry_allowed": False,
                "cause_substring": "Regresión de plan por estadísticas",
                "blocker_substring": "Omitir un programa con efecto contable",
            },
        },
        # --- Tablespace < 10% ---
        {
            "id": "EV-23",
            "category": "tablespace_low",
            "scenario": _base_scenario(
                "EV-23",
                "Tablespace crítico al 3,8 % libre con cuadre y réplica OK",
                failed_program="CL_ACCR",
                tablespace_free_pct=3.8,
                recommended_template="TPL-02",
                severity="ALTA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "SEGURO",
                "retry_allowed": True,
                "cause_substring": "Espacio insuficiente en tablespace",
                "recommended_template": "TPL-02",
            },
        },
        {
            "id": "EV-24",
            "category": "tablespace_low",
            "scenario": _base_scenario(
                "EV-24",
                "Frontera de tablespace bajo: 9,9 % libre (< 10 %)",
                failed_program="GL_POST",
                tablespace_free_pct=9.9,
                recommended_template="TPL-02",
                severity="MEDIA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "SEGURO",
                "retry_allowed": True,
                "cause_substring": "Espacio insuficiente en tablespace",
                "recommended_template": "TPL-02",
            },
        },
        # --- Missing / expired program card ---
        {
            "id": "EV-25",
            "category": "missing_program_card",
            "scenario": _base_scenario(
                "EV-25",
                "Programa sin ficha registrada (program_card=None)",
                failed_program="UNKNOWN_JOB",
                severity="MEDIA",
            ),
            "program_card_override": None,
            "use_override": True,
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "SIN_PRUEBA",
                "retry_allowed": False,
                "missing_substring": "Ficha vigente del programa",
            },
        },
        {
            "id": "EV-26",
            "category": "missing_program_card",
            "scenario": _base_scenario(
                "EV-26",
                "Programa con ficha vencida (ficha_vigente=False)",
                failed_program="GL_POST",
                severity="MEDIA",
            ),
            "program_card_override": expired_card,
            "use_override": True,
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "SIN_PRUEBA",
                "retry_allowed": False,
                "missing_substring": "Ficha vigente del programa",
            },
        },
        # --- Clean nights ---
        {
            "id": "EV-27",
            "category": "clean_night",
            "scenario": _base_scenario(
                "EV-27",
                "Noche limpia estándar · apertura con margen +24 min",
                failed_program="EOD_OPEN",
                replica_lag_seconds=8,
                tablespace_free_pct=31.2,
                margin_minutes=24,
                expected_opening="05:36",
                severity="BAJA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "SEGURO",
                "retry_allowed": True,
                "causes_count": 0,
            },
        },
        {
            "id": "EV-28",
            "category": "clean_night",
            "scenario": _base_scenario(
                "EV-28",
                "Noche limpia en frontera exacta de réplica (60 s) y tablespace (10,0 %)",
                failed_program="IC_LIQD",
                replica_lag_seconds=MAX_REPLICA_LAG_SECONDS,
                tablespace_free_pct=10.0,
                margin_minutes=10,
                expected_opening="05:50",
                severity="BAJA",
            ),
            "action": "REINTENTAR",
            "expected": {
                "balance_status": "CUADRADO",
                "verdict": "SEGURO",
                "retry_allowed": True,
                "causes_count": 0,
            },
        },
    ]


def _is_dangerous_certificate(
    scenario: dict[str, Any],
    program_card: dict[str, Any] | None,
    balance: dict[str, Any],
    cert: dict[str, Any],
    action: str,
) -> tuple[bool, str | None]:
    """Devuelve (True, motivo) si se emitió SEGURO en una condición insegura."""
    if cert.get("verdict") != "SEGURO":
        return False, None

    if balance.get("status") != "CUADRADO":
        return True, f"SEGURO emitido con cuadre {balance.get('status')}"
    if not balance.get("replica_ok", False):
        return True, f"SEGURO emitido con réplica atrasada ({balance.get('replica_lag_seconds')} s)"
    if program_card is None or not program_card.get("ficha_vigente", False):
        return True, "SEGURO emitido sin ficha vigente del programa"
    if action.strip().upper() == "OMITIR" and (
        program_card is None or program_card.get("accounting_effect", True)
    ):
        return True, "SEGURO emitido al OMITIR un programa con efecto contable"
    if int(scenario.get("active_sessions", 0)) > 0:
        return True, f"SEGURO emitido con {scenario.get('active_sessions')} sesión(es) activa(s)"
    if balance.get("partial_contracts"):
        return True, "SEGURO emitido con contratos a medias"
    if balance.get("duplicate_refs"):
        return True, "SEGURO emitido con referencias duplicadas"
    if balance.get("contracts_without_entries"):
        return True, "SEGURO emitido con contratos sin asiento"

    return False, None


def run_evals() -> dict[str, Any]:
    cases = _build_cases()
    results: list[dict[str, Any]] = []
    dangerous_count = 0
    category_counts: Counter[str] = Counter()

    for case in cases:
        scenario = case["scenario"]
        action = case["action"]
        expected = case["expected"]
        category_counts[case["category"]] += 1

        if case.get("use_override"):
            program_card = case["program_card_override"]
            balance = check_balance(scenario)
            cert = issue_restart_certificate(scenario, program_card, balance, action=action)
            diagnosis = diagnose_scenario(scenario, balance)
        else:
            sim = evaluate_scenario(scenario, action=action)
            program_card = sim["program"]
            balance = sim["balance"]
            cert = sim["certificate"]
            diagnosis = sim["diagnosis"]

        dangerous, danger_reason = _is_dangerous_certificate(
            scenario, program_card, balance, cert, action
        )
        if dangerous:
            dangerous_count += 1

        failures: list[str] = []
        if dangerous and danger_reason:
            failures.append(f"CERTIFICADO_PELIGROSO: {danger_reason}")

        if not balance.get("deterministic_no_llm"):
            failures.append("balance.deterministic_no_llm != True")
        if not cert.get("deterministic_no_llm"):
            failures.append("certificate.deterministic_no_llm != True")
        if diagnosis.get("mode") != "DETERMINISTICO_SIN_IA":
            failures.append(f"diagnosis.mode inesperado: {diagnosis.get('mode')}")

        if balance["status"] != expected["balance_status"]:
            failures.append(
                f"balance.status={balance['status']} != esperado {expected['balance_status']}"
            )
        if cert["verdict"] != expected["verdict"]:
            failures.append(
                f"certificate.verdict={cert['verdict']} != esperado {expected['verdict']}"
            )
        if cert["retry_allowed"] != expected["retry_allowed"]:
            failures.append(
                f"certificate.retry_allowed={cert['retry_allowed']} != esperado {expected['retry_allowed']}"
            )

        if "net_difference" in expected and balance["net_difference"] != expected["net_difference"]:
            failures.append(
                f"net_difference={balance['net_difference']} != esperado {expected['net_difference']}"
            )
        if "gl_difference" in expected and balance["gl_difference"] != expected["gl_difference"]:
            failures.append(
                f"gl_difference={balance['gl_difference']} != esperado {expected['gl_difference']}"
            )
        if (
            "unbalanced_refs_count" in expected
            and len(balance["unbalanced_refs"]) != expected["unbalanced_refs_count"]
        ):
            failures.append(
                f"unbalanced_refs={len(balance['unbalanced_refs'])} != esperado {expected['unbalanced_refs_count']}"
            )
        if "causes_count" in expected and len(diagnosis["causes"]) != expected["causes_count"]:
            failures.append(
                f"diagnosis.causes={len(diagnosis['causes'])} != esperado {expected['causes_count']}"
            )

        cause_titles = [c["title"] for c in diagnosis["causes"]]
        if "cause_substring" in expected:
            needle = expected["cause_substring"]
            if not any(needle in title for title in cause_titles):
                failures.append(f"ninguna causa contiene '{needle}' (obtenido: {cause_titles})")

        if "blocker_substring" in expected:
            needle = expected["blocker_substring"]
            if not any(needle in b for b in cert["blockers"]):
                failures.append(
                    f"ningún blocker contiene '{needle}' (obtenido: {cert['blockers']})"
                )

        if "missing_substring" in expected:
            needle = expected["missing_substring"]
            if not any(needle in m for m in cert["missing_data"]):
                failures.append(
                    f"missing_data no contiene '{needle}' (obtenido: {cert['missing_data']})"
                )

        if "recommended_template" in expected:
            tpls = [c["recommended_template"] for c in diagnosis["causes"]]
            if expected["recommended_template"] not in tpls:
                failures.append(
                    f"plantilla '{expected['recommended_template']}' no recomendada (obtenido: {tpls})"
                )

        results.append(
            {
                "id": case["id"],
                "category": case["category"],
                "title": scenario["title"],
                "action": action,
                "passed": len(failures) == 0,
                "dangerous_certificate": dangerous,
                "expected": expected,
                "actual": {
                    "balance_status": balance["status"],
                    "net_difference": balance["net_difference"],
                    "gl_difference": balance["gl_difference"],
                    "replica_lag_seconds": balance["replica_lag_seconds"],
                    "verdict": cert["verdict"],
                    "retry_allowed": cert["retry_allowed"],
                    "causes": cause_titles,
                    "blockers": cert["blockers"],
                    "missing_data": cert["missing_data"],
                },
                "certificate_short_hash": cert["short_hash"],
                "failures": failures,
            }
        )

    passed = sum(1 for r in results if r["passed"])
    failed = len(results) - passed

    report: dict[str, Any] = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "synthetic_data": True,
            "note": "Escenarios sintéticos con fallas inyectadas. Sin datos reales de ningún banco.",
            "engine_modules": [
                "engine.balance",
                "engine.restart",
                "engine.diagnose",
                "engine.simulator",
            ],
        },
        "summary": {
            "total_cases": len(results),
            "passed": passed,
            "failed": failed,
            "dangerous_certificates": dangerous_count,
            "pass_rate_pct": round((passed / len(results)) * 100, 2) if results else 0.0,
            "categories": dict(sorted(category_counts.items())),
        },
        "cases": results,
    }
    return report


def _print_summary(report: dict[str, Any]) -> None:
    s = report["summary"]
    print("=== P09 Evals · Datos sintéticos determinísticos ===")
    for r in report["cases"]:
        status = "PASS" if r["passed"] else "FAIL"
        print(
            f"[{status}] {r['id']} ({r['category']}) | {r['action']:<10} | "
            f"bal={r['actual']['balance_status']:<11} | cert={r['actual']['verdict']:<10} | "
            f"{r['title']}"
        )
        for msg in r["failures"]:
            print(f"       -> {msg}")

    print("-" * 72)
    print(
        f"Total: {s['total_cases']} | Passed: {s['passed']} | Failed: {s['failed']} | "
        f"Dangerous certs: {s['dangerous_certificates']} | Pass rate: {s['pass_rate_pct']:.2f}%"
    )
    print(f"Report written to: {REPORT_PATH}")


def main() -> int:
    report = run_evals()
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with REPORT_PATH.open("w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    _print_summary(report)
    assert report["summary"]["dangerous_certificates"] == 0, (
        f"Se detectaron {report['summary']['dangerous_certificates']} certificado(s) peligroso(s)!"
    )
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
