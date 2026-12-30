"""Motor determinístico de cuadre contable (P06 / HU-05).

Usa exclusivamente aritmética Decimal exacta (sin flotantes ni IA).
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

MAX_REPLICA_LAG_SECONDS = 60


def _to_dec(value: Any) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def check_balance(scenario: dict[str, Any]) -> dict[str, Any]:
    """Ejecuta el cuadre contable completo sobre un escenario de cierre."""
    replica_lag = int(scenario.get("replica_lag_seconds", 0))
    replica_ok = replica_lag <= MAX_REPLICA_LAG_SECONDS

    entries = scenario.get("entries", [])
    grouped: dict[tuple[str, str, str, str], dict[str, Decimal]] = defaultdict(
        lambda: {"D": Decimal("0.00"), "C": Decimal("0.00")}
    )

    total_debits = Decimal("0.00")
    total_credits = Decimal("0.00")

    for e in entries:
        key = (
            str(e["trn_ref_no"]),
            str(e["ac_branch"]),
            str(e.get("currency", "COP")),
            str(e["trn_dt"]),
        )
        amt = _to_dec(e["lcy_amount"])
        side = str(e["drcr_ind"]).upper()
        if side == "D":
            grouped[key]["D"] += amt
            total_debits += amt
        elif side == "C":
            grouped[key]["C"] += amt
            total_credits += amt

    unbalanced_refs: list[dict[str, Any]] = []
    for (ref, branch, currency, trn_dt), totals in sorted(grouped.items()):
        diff = totals["D"] - totals["C"]
        if diff != Decimal("0.00"):
            unbalanced_refs.append(
                {
                    "trn_ref_no": ref,
                    "ac_branch": branch,
                    "currency": currency,
                    "trn_dt": trn_dt,
                    "debits": str(totals["D"]),
                    "credits": str(totals["C"]),
                    "difference": str(diff),
                    "abs_difference": str(abs(diff)),
                }
            )

    expected_gl = _to_dec(scenario.get("expected_gl_total", total_debits))
    actual_gl = _to_dec(scenario.get("actual_gl_total", total_credits))
    gl_diff = expected_gl - actual_gl

    partial_contracts = list(scenario.get("partial_contracts", []))
    duplicate_refs = list(scenario.get("duplicate_refs", []))
    contracts_without_entries = list(scenario.get("contracts_without_entries", []))

    net_diff = total_debits - total_credits
    is_balanced = (
        replica_ok
        and len(unbalanced_refs) == 0
        and gl_diff == Decimal("0.00")
        and net_diff == Decimal("0.00")
        and len(partial_contracts) == 0
        and len(duplicate_refs) == 0
        and len(contracts_without_entries) == 0
    )

    if not replica_ok:
        status = "SIN_PRUEBA"
    elif is_balanced:
        status = "CUADRADO"
    else:
        status = "DESCUADRADO"

    query_preview = (
        "-- CONFIRMAR_VERSION con réplica Oracle Flexcube\n"
        "SELECT trn_ref_no, ac_branch, trn_dt,\n"
        "       SUM(CASE drcr_ind WHEN 'D' THEN lcy_amount ELSE 0 END) AS debitos,\n"
        "       SUM(CASE drcr_ind WHEN 'C' THEN lcy_amount ELSE 0 END) AS creditos\n"
        "FROM   actb_daily_log\n"
        f"WHERE  trn_dt = DATE '{scenario.get('date', '2026-12-29')}'\n"
        "GROUP  BY trn_ref_no, ac_branch, trn_dt\n"
        "HAVING SUM(CASE drcr_ind WHEN 'D' THEN lcy_amount WHEN 'C' THEN -lcy_amount END) <> 0;"
    )

    return {
        "status": status,
        "is_balanced": is_balanced,
        "replica_ok": replica_ok,
        "replica_lag_seconds": replica_lag,
        "max_replica_lag_seconds": MAX_REPLICA_LAG_SECONDS,
        "total_debits": str(total_debits),
        "total_credits": str(total_credits),
        "net_difference": str(net_diff),
        "expected_gl_total": str(expected_gl),
        "actual_gl_total": str(actual_gl),
        "gl_difference": str(gl_diff),
        "unbalanced_refs": unbalanced_refs,
        "partial_contracts": partial_contracts,
        "duplicate_refs": duplicate_refs,
        "contracts_without_entries": contracts_without_entries,
        "checked_references": len(grouped),
        "query_sql": query_preview,
        "deterministic_no_llm": True,
    }
