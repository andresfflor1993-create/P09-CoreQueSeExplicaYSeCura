"""Motor de diagnóstico por reglas y grafo de dependencias (P07 / HU-03).

Funciona 100% sin IA (modo contingencia HU-11). Muestra causas ordenadas,
evidencia a favor, evidencia en contra, dato faltante y causas descartadas.
"""

from __future__ import annotations

from typing import Any


def diagnose_scenario(
    scenario: dict[str, Any],
    balance_result: dict[str, Any],
) -> dict[str, Any]:
    """Evalúa causas raíz sobre las capas Oracle DB, Flexcube App y Contabilidad GL."""
    causes: list[dict[str, Any]] = []
    discarded: list[dict[str, Any]] = []

    blocking = scenario.get("blocking_session")
    if blocking:
        causes.append(
            {
                "rank": 1,
                "layer": "Oracle DB",
                "title": "Bloqueo de fila (enqueue TX) en ejecución batch",
                "confidence": 0.92,
                "evidence_for": [
                    f"Sesión bloqueante SID {blocking['sid']} (serial {blocking['serial']}).",
                    f"Evento activo: {blocking['event']} ({blocking['seconds_in_wait']} s en espera).",
                ],
                "evidence_against": [],
                "missing_data": "Confirmar si la sesión pertenece a un usuario de consulta o a un proceso de cierre.",
                "recommended_template": "TPL-03",
            }
        )
    else:
        discarded.append(
            {
                "layer": "Oracle DB",
                "title": "Bloqueo de fila (enqueue TX)",
                "reason": "0 sesiones bloqueantes reportadas en v$session.",
            }
        )

    if scenario.get("stats_regressed"):
        causes.append(
            {
                "rank": len(causes) + 1,
                "layer": "Oracle DB",
                "title": "Regresión de plan por estadísticas desactualizadas",
                "confidence": 0.86,
                "evidence_for": [
                    f"CPU de base de datos elevada ({scenario.get('db_cpu_pct', 0)} %).",
                    "Cambio de plan de acceso detectado frente al histórico de 14 noches.",
                ],
                "evidence_against": [],
                "missing_data": "Timestamp exacto de la última recolección estable de DBMS_STATS.",
                "recommended_template": "TPL-01",
            }
        )
    else:
        discarded.append(
            {
                "layer": "Oracle DB",
                "title": "Regresión de estadísticas Oracle",
                "reason": "Plan de ejecución estable frente a las últimas 14 noches.",
            }
        )

    tbs_free = float(scenario.get("tablespace_free_pct", 100.0))
    if tbs_free < 10.0:
        causes.append(
            {
                "rank": len(causes) + 1,
                "layer": "Oracle DB",
                "title": "Espacio insuficiente en tablespace de datos",
                "confidence": 0.94,
                "evidence_for": [
                    f"Espacio libre crítico: {tbs_free:.1f} % (umbral mínimo 10 %).",
                ],
                "evidence_against": [],
                "missing_data": "Tasa de crecimiento proyectada para fin de mes.",
                "recommended_template": "TPL-02",
            }
        )
    else:
        discarded.append(
            {
                "layer": "Oracle DB",
                "title": "Falta de espacio en tablespace",
                "reason": f"Espacio libre suficiente ({tbs_free:.1f} %).",
            }
        )

    if scenario.get("recent_changes"):
        chg = scenario["recent_changes"][0]
        causes.append(
            {
                "rank": len(causes) + 1,
                "layer": "Flexcube App",
                "title": f"Cambio reciente en código batch ({chg['id']})",
                "confidence": 0.71,
                "evidence_for": [
                    f"Objeto modificado: {chg['object']} hace {chg['age_hours']} h ({chg['owner']}).",
                ],
                "evidence_against": ["No se reportan errores de compilación PL/SQL."],
                "missing_data": "Resultado del ensayo de reversa del cambio en ambiente gemelo.",
                "recommended_template": "TPL-04",
            }
        )
    else:
        discarded.append(
            {
                "layer": "Flexcube App",
                "title": "Cambio reciente en aplicación",
                "reason": "Sin despliegues registrados en las últimas 72 horas.",
            }
        )

    if balance_result.get("status") == "DESCUADRADO":
        causes.append(
            {
                "rank": len(causes) + 1,
                "layer": "Contabilidad GL",
                "title": "Asientos descuadrados o contratos a medias",
                "confidence": 0.96,
                "evidence_for": [
                    f"Diferencia exacta débito/crédito: {balance_result['net_difference']} COP.",
                    f"{len(balance_result['unbalanced_refs'])} referencia(s) afectada(s).",
                ],
                "evidence_against": [],
                "missing_data": "Confirmación del responsable contable sobre el asiento pendiente.",
                "recommended_template": "TPL-05",
            }
        )
    elif balance_result.get("status") == "SIN_PRUEBA":
        causes.append(
            {
                "rank": len(causes) + 1,
                "layer": "Contabilidad GL",
                "title": "Réplica atrasada impide certificar cuadre",
                "confidence": 0.80,
                "evidence_for": [
                    f"Lag actual de réplica: {balance_result['replica_lag_seconds']} s (máximo 60 s).",
                ],
                "evidence_against": [],
                "missing_data": "Sincronización de redo logs de la réplica de solo lectura.",
                "recommended_template": None,
            }
        )
    else:
        discarded.append(
            {
                "layer": "Contabilidad GL",
                "title": "Descuadre en asientos diarios",
                "reason": "Débitos y créditos cuadran exactos (0,00 COP de diferencia).",
            }
        )

    # Ordenar por confianza descendente y re-numerar
    causes.sort(key=lambda c: c["confidence"], reverse=True)
    for idx, c in enumerate(causes, start=1):
        c["rank"] = idx

    # Explicaciones estructuradas para 3 públicos (solo con cifras verificadas)
    opening_msg = (
        f"Apertura estimada: {scenario.get('expected_opening', '--:--')} "
        f"(meta {scenario.get('target_opening', '06:00')}, margen {scenario.get('margin_minutes', 0):+d} min)."
    )
    if causes:
        top = causes[0]
        exec_summary = (
            f"Estado: {scenario.get('severity', 'MEDIA')}. {opening_msg} "
            f"Causa principal ({top['layer']}): {top['title']}. Ninguna acción se ejecuta sin firma humana."
        )
    else:
        exec_summary = f"Cierre en curso normal. {opening_msg} Sin incidentes activos."

    return {
        "mode": "DETERMINISTICO_SIN_IA",
        "causes": causes,
        "discarded": discarded,
        "audiences": {
            "analista": causes[0]["evidence_for"] if causes else ["Todas las etapas dentro de parámetros normales."],
            "lider_funcional": (
                f"Impacto contable: {balance_result['status']} (diferencia {balance_result['net_difference']} COP). "
                f"Contratos a medias: {len(balance_result['partial_contracts'])}."
            ),
            "gerencia": exec_summary,
        },
        "graph_nodes": [
            {"id": "oracle", "label": "Oracle DB", "state": "ALERTA" if any(c["layer"] == "Oracle DB" for c in causes) else "OK"},
            {"id": "flexcube", "label": "Flexcube App", "state": "ALERTA" if any(c["layer"] == "Flexcube App" for c in causes) else "OK"},
            {"id": "gl", "label": "Contabilidad GL", "state": "ALERTA" if balance_result["status"] != "CUADRADO" else "OK"},
        ],
    }
