"""Simulador integral de una noche de cierre (pre-cierre, cuadre, diagnóstico y decisión)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from engine.balance import check_balance
from engine.diagnose import diagnose_scenario
from engine.remedy import get_remedy_by_id, load_remedy_templates
from engine.restart import issue_restart_certificate

SPEC_DIR = Path(__file__).resolve().parent.parent / "specs"


def load_program_cards() -> list[dict[str, Any]]:
    with (SPEC_DIR / "program_cards.json").open("r", encoding="utf-8") as fh:
        return json.load(fh)["programs"]


def get_program_card(code: str | None) -> dict[str, Any] | None:
    if not code:
        return None
    for card in load_program_cards():
        if card["code"] == code:
            return card
    return None


def load_scenarios() -> list[dict[str, Any]]:
    with (SPEC_DIR / "scenarios.json").open("r", encoding="utf-8") as fh:
        return json.load(fh)["scenarios"]


def get_scenario_by_id(scenario_id: str) -> dict[str, Any] | None:
    for sc in load_scenarios():
        if sc["id"] == scenario_id:
            return sc
    return None


def evaluate_scenario(scenario: dict[str, Any], action: str = "REINTENTAR") -> dict[str, Any]:
    """Ejecuta todos los motores determinísticos sobre un escenario."""
    program = get_program_card(scenario.get("failed_program")) or get_program_card("EOD_OPEN")
    balance = check_balance(scenario)
    cert_retry = issue_restart_certificate(scenario, program, balance, action="REINTENTAR")
    cert_fix = issue_restart_certificate(scenario, program, balance, action="CORREGIR")
    cert_omit = issue_restart_certificate(scenario, program, balance, action="OMITIR")
    active_cert = {"REINTENTAR": cert_retry, "CORREGIR": cert_fix, "OMITIR": cert_omit}.get(
        action.strip().upper(), cert_retry
    )
    diagnosis = diagnose_scenario(scenario, balance)
    remedy = get_remedy_by_id(scenario.get("recommended_template"))

    # Matriz de decisión comparativa (P09: Reintentar vs Corregir vs Omitir)
    decision_matrix = [
        {
            "option": "REINTENTAR",
            "title": "Reintentar programa",
            "subtitle": "OPCIÓN A · AESBRMTR",
            "estimated_extra_min": program["avg_duration_min"] if program else 20,
            "accounting_effect": "Reproceso sujeto a cuadre previo exacto.",
            "verdict": cert_retry["verdict"],
            "allowed": cert_retry["retry_allowed"],
        },
        {
            "option": "CORREGIR",
            "title": "Corregir con plantilla",
            "subtitle": f"OPCIÓN B · {remedy['id'] if remedy else 'SIN PLANTILLA'}",
            "estimated_extra_min": remedy["estimated_minutes"] if remedy else 0,
            "accounting_effect": (
                "Sin efecto contable directo (solo infraestructura)."
                if remedy and not remedy["accounting_effect"]
                else "Requiere doble firma (maker ≠ checker)."
            ),
            "verdict": "SEGURO" if (remedy and not remedy["accounting_effect"] and balance["replica_ok"]) else cert_fix["verdict"],
            "allowed": bool(remedy),
        },
        {
            "option": "OMITIR",
            "title": "Omitir etapa",
            "subtitle": "OPCIÓN C · EXCEPCIÓN",
            "estimated_extra_min": 0,
            "accounting_effect": "Diferimiento a D+1 con riesgo de descuadre en libro mayor.",
            "verdict": cert_omit["verdict"],
            "allowed": cert_omit["retry_allowed"],
        },
    ]

    return {
        "scenario": scenario,
        "program": program,
        "balance": balance,
        "certificate": active_cert,
        "diagnosis": diagnosis,
        "recommended_remedy": remedy,
        "decision_matrix": decision_matrix,
        "all_templates": load_remedy_templates(),
        "opens_on_time": scenario.get("margin_minutes", 0) >= 0,
    }
