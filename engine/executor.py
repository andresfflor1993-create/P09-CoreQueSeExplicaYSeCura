"""Ejecutor acotado, doble firma (maker-checker), kill switch y bitácora SHA-256 (P08 / HU-07 / HU-09)."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

AUDIT_FILE = Path(__file__).resolve().parent / "audit_log.json"


class BoundedExecutor:
    """Solo acepta plantillas firmadas. Nunca ejecuta SQL libre ni texto de IA."""

    def __init__(self) -> None:
        self.read_only_kill_switch: bool = False
        self.pending_approvals: dict[str, dict[str, Any]] = {}
        self.audit_log: list[dict[str, Any]] = self._load_audit()

    def _load_audit(self) -> list[dict[str, Any]]:
        if AUDIT_FILE.exists():
            try:
                return json.loads(AUDIT_FILE.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                pass
        return [
            {
                "id": "AUD-0001",
                "timestamp": "2026-12-29T04:00:00+00:00",
                "event": "INIT",
                "actor": "sistema",
                "detail": "Lista preaprobada iniciada VACÍA. Modo solo lectura por defecto.",
                "prev_hash": "0" * 64,
                "hash": hashlib.sha256(b"P09-INIT-EMPTY-PREAPPROVED").hexdigest(),
            }
        ]

    def _append_audit(self, event: str, actor: str, detail: str) -> dict[str, Any]:
        prev_hash = self.audit_log[-1]["hash"] if self.audit_log else "0" * 64
        entry = {
            "id": f"AUD-{len(self.audit_log) + 1:04d}",
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            "actor": actor,
            "detail": detail,
            "prev_hash": prev_hash,
        }
        entry["hash"] = hashlib.sha256(
            json.dumps(entry, sort_keys=True, ensure_ascii=False).encode("utf-8")
        ).hexdigest()
        self.audit_log.append(entry)
        try:
            AUDIT_FILE.write_text(json.dumps(self.audit_log, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
        return entry

    def toggle_kill_switch(self, enabled: bool, actor: str) -> dict[str, Any]:
        self.read_only_kill_switch = bool(enabled)
        state = "SOLO_LECTURA_ACTIVADO" if self.read_only_kill_switch else "SOLO_LECTURA_DESACTIVADO"
        entry = self._append_audit(state, actor, f"Interruptor de emergencia cambiado por {actor}.")
        return {"read_only_kill_switch": self.read_only_kill_switch, "audit": entry}

    def request_action(
        self,
        scenario_id: str,
        template: dict[str, Any] | None,
        certificate: dict[str, Any],
        actor: str,
        raw_sql: str | None = None,
    ) -> dict[str, Any]:
        if self.read_only_kill_switch:
            self._append_audit("BLOCKED_KILL_SWITCH", actor, f"Intento bloqueado en {scenario_id}: solo lectura activo.")
            return {"ok": False, "error": "Interruptor de solo lectura activo. Ninguna acción permitida."}

        if raw_sql:
            self._append_audit("BLOCKED_RAW_SQL", actor, "Intento de SQL libre rechazado por política P08.")
            return {"ok": False, "error": "SQL libre rechazado. Solo se aceptan plantillas firmadas."}

        if template is None or not template.get("signed", False):
            return {"ok": False, "error": "Plantilla ausente o sin firma criptográfica."}

        req_id = f"REQ-{len(self.pending_approvals) + 1:03d}"
        requires_dual = bool(template.get("accounting_effect", False))
        item = {
            "id": req_id,
            "scenario_id": scenario_id,
            "template_id": template["id"],
            "template_name": template["name"],
            "accounting_effect": requires_dual,
            "required_signatures": 2 if requires_dual else 1,
            "certificate_verdict": certificate.get("verdict"),
            "certificate_hash": certificate.get("short_hash"),
            "signatures": [
                {
                    "actor": actor,
                    "role": "operador_solicitante",
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                }
            ],
            "status": "PENDIENTE_SEGUNDA_FIRMA" if requires_dual else "LISTO_PARA_EJECUTAR",
        }
        self.pending_approvals[req_id] = item
        self._append_audit(
            "REQUEST_CREATED",
            actor,
            f"Solicitud {req_id} ({template['id']}) creada. Firmas requeridas: {item['required_signatures']}.",
        )
        return {"ok": True, "request": item}

    def sign_action(self, req_id: str, actor: str, decision: str = "APPROVE", reason: str = "") -> dict[str, Any]:
        if self.read_only_kill_switch:
            return {"ok": False, "error": "Interruptor de solo lectura activo."}

        item = self.pending_approvals.get(req_id)
        if not item:
            return {"ok": False, "error": f"Solicitud no encontrada: {req_id}"}

        decision_norm = decision.strip().upper()
        if decision_norm == "REJECT":
            if not reason.strip():
                return {"ok": False, "error": "Rechazar exige un motivo explícito (P09 / HU-07)."}
            item["status"] = "RECHAZADA"
            item["rejection_reason"] = reason.strip()
            self._append_audit("REQUEST_REJECTED", actor, f"{req_id} rechazada por {actor}: {reason.strip()}")
            return {"ok": True, "request": item}

        existing_actors = {s["actor"].strip().lower() for s in item["signatures"]}
        if actor.strip().lower() in existing_actors:
            return {"ok": False, "error": "La misma persona no puede firmar dos veces (segregación de funciones)."}

        item["signatures"].append(
            {
                "actor": actor,
                "role": "aprobador_contable",
                "timestamp": datetime.now(timezone.utc).isoformat(),
            }
        )
        if len(item["signatures"]) >= item["required_signatures"]:
            item["status"] = "APROBADA_Y_ENSAYADA"
            self._append_audit("REQUEST_APPROVED", actor, f"{req_id} completó {len(item['signatures'])} firma(s).")
        return {"ok": True, "request": item}

    def list_requests(self) -> list[dict[str, Any]]:
        return list(self.pending_approvals.values())

    def get_audit_log(self) -> list[dict[str, Any]]:
        return list(reversed(self.audit_log))
