"""Certificador determinístico de reinicio seguro (P06 / HU-04).

Reglas de propiedad:
- Sin ficha vigente o con réplica atrasada -> SIN_PRUEBA (nunca SEGURO).
- Cualquier descuadre >= 0.01, contrato a medias, duplicado o sesión bloqueante -> NO_SEGURO.
- Omitir un programa con efecto contable siempre es NO_SEGURO.
- Vence a los 10 minutos desde emisión.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone
from typing import Any

CERTIFICATE_TTL_MINUTES = 10


def issue_restart_certificate(
    scenario: dict[str, Any],
    program_card: dict[str, Any] | None,
    balance_result: dict[str, Any],
    action: str = "REINTENTAR",
    issued_at: datetime | None = None,
) -> dict[str, Any]:
    """Emite un certificado determinístico de reinicio seguro."""
    now = issued_at or datetime.now(timezone.utc)
    expires_at = now + timedelta(minutes=CERTIFICATE_TTL_MINUTES)
    action_norm = action.strip().upper()

    evidences: list[dict[str, Any]] = []
    blockers: list[str] = []
    missing_data: list[str] = []

    if program_card is None or not program_card.get("ficha_vigente", False):
        missing_data.append("Ficha vigente del programa")
        evidences.append(
            {
                "check": "Ficha de programa",
                "status": "FALTA",
                "detail": "El programa no tiene ficha vigente aprobada por Contabilidad.",
            }
        )
    else:
        evidences.append(
            {
                "check": "Ficha de programa",
                "status": "OK",
                "detail": f"{program_card['code']} vigente (modo {program_card['branch_mode']}, efecto contable: {'Sí' if program_card['accounting_effect'] else 'No'}).",
            }
        )

    if action_norm == "OMITIR" and (program_card is None or program_card.get("accounting_effect", True)):
        blockers.append("Omitir un programa con efecto contable siempre es NO_SEGURO sin procedimiento aprobado.")
        evidences.append(
            {
                "check": "Política de omisión",
                "status": "BLOQUEADO",
                "detail": "No se permite omitir programas que afectan contabilidad (GL).",
            }
        )

    if not balance_result.get("replica_ok", False):
        missing_data.append("Réplica contable al día (<= 60 s)")
        evidences.append(
            {
                "check": "Frescura de réplica",
                "status": "FALTA",
                "detail": f"Retraso actual {balance_result.get('replica_lag_seconds')} s > 60 s permitidos.",
            }
        )
    else:
        evidences.append(
            {
                "check": "Frescura de réplica",
                "status": "OK",
                "detail": f"Retraso de {balance_result.get('replica_lag_seconds')} s (dentro del límite).",
            }
        )

    if balance_result.get("status") == "DESCUADRADO":
        diff = balance_result.get("net_difference", "0.00")
        unbal_count = len(balance_result.get("unbalanced_refs", []))
        blockers.append(
            f"Cuadre contable con diferencia neta de {diff} COP ({unbal_count} referencia(s) descuadrada(s))."
        )
        evidences.append(
            {
                "check": "Cuadre débitos/créditos",
                "status": "BLOQUEADO",
                "detail": f"Diferencia exacta: {diff} COP.",
            }
        )
    elif balance_result.get("status") == "CUADRADO":
        evidences.append(
            {
                "check": "Cuadre débitos/créditos",
                "status": "OK",
                "detail": f"0,00 COP de diferencia en {balance_result.get('checked_references', 0)} referencia(s).",
            }
        )

    if balance_result.get("partial_contracts"):
        blockers.append(f"Contratos a medias detectados: {', '.join(balance_result['partial_contracts'])}.")
        evidences.append(
            {
                "check": "Contratos a medias",
                "status": "BLOQUEADO",
                "detail": ", ".join(balance_result["partial_contracts"]),
            }
        )

    if balance_result.get("duplicate_refs"):
        blockers.append(f"Referencias duplicadas: {', '.join(balance_result['duplicate_refs'])}.")
        evidences.append(
            {
                "check": "Referencias duplicadas",
                "status": "BLOQUEADO",
                "detail": ", ".join(balance_result["duplicate_refs"]),
            }
        )

    if balance_result.get("contracts_without_entries"):
        blockers.append(
            f"Contratos sin asiento: {', '.join(balance_result['contracts_without_entries'])}."
        )
        evidences.append(
            {
                "check": "Contratos sin asiento",
                "status": "BLOQUEADO",
                "detail": ", ".join(balance_result["contracts_without_entries"]),
            }
        )

    if int(scenario.get("active_sessions", 0)) > 0:
        blockers.append(f"{scenario['active_sessions']} sesión(es) activa(s) / bloqueante(s) en el programa.")
        evidences.append(
            {
                "check": "Sesiones activas",
                "status": "BLOQUEADO",
                "detail": f"{scenario['active_sessions']} sesión(es) activa(s) sobre objetos del cierre.",
            }
        )
    else:
        evidences.append(
            {
                "check": "Sesiones activas",
                "status": "OK",
                "detail": "0 sesiones activas en conflicto.",
            }
        )

    # Prioridad estricta: cualquier blocker -> NO_SEGURO; si no hay blockers y falta evidencia -> SIN_PRUEBA
    if blockers:
        verdict = "NO_SEGURO"
    elif missing_data:
        verdict = "SIN_PRUEBA"
    else:
        verdict = "SEGURO"

    fingerprint_payload = {
        "scenario_id": scenario.get("id"),
        "program": program_card["code"] if program_card else None,
        "action": action_norm,
        "verdict": verdict,
        "balance_status": balance_result.get("status"),
        "net_difference": balance_result.get("net_difference"),
        "blockers": blockers,
        "missing_data": missing_data,
        "issued_at": now.isoformat(),
    }
    sha256_hash = hashlib.sha256(
        json.dumps(fingerprint_payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()

    return {
        "verdict": verdict,
        "action_evaluated": action_norm,
        "retry_allowed": verdict == "SEGURO",
        "requires_dual_signature": bool(program_card and program_card.get("accounting_effect", True)),
        "issued_at": now.isoformat(),
        "expires_at": expires_at.isoformat(),
        "ttl_minutes": CERTIFICATE_TTL_MINUTES,
        "blockers": blockers,
        "missing_data": missing_data,
        "evidences": evidences,
        "sha256": sha256_hash,
        "short_hash": sha256_hash[:12],
        "deterministic_no_llm": True,
    }
