"""Preparador de correcciones firmadas y ensayo gemelo (P08 / HU-06)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SPEC_DIR = Path(__file__).resolve().parent.parent / "specs"


def load_remedy_templates() -> list[dict[str, Any]]:
    with (SPEC_DIR / "remedy_templates.json").open("r", encoding="utf-8") as fh:
        return json.load(fh)["templates"]


def get_remedy_by_id(template_id: str | None) -> dict[str, Any] | None:
    if not template_id:
        return None
    for tpl in load_remedy_templates():
        if tpl["id"] == template_id:
            return tpl
    return None


def rehearse_in_twin(template_id: str) -> dict[str, Any]:
    """Simula el ensayo de un paquete de corrección y su reversa en ambiente gemelo."""
    tpl = get_remedy_by_id(template_id)
    if tpl is None:
        return {"ok": False, "error": f"Plantilla no encontrada: {template_id}"}

    return {
        "ok": True,
        "template_id": tpl["id"],
        "template_name": tpl["name"],
        "signed": tpl["signed"],
        "twin_rehearsal": {
            "status": "APROBADO",
            "steps": [
                {"step": "00_pre.sql", "result": "OK", "duration_sec": 4},
                {"step": "01_cambio.sql", "result": "OK", "duration_sec": 12},
                {"step": "02_post.sql", "result": "OK", "duration_sec": 5},
                {"step": "99_reversa.sql", "result": "OK (ensayada)", "duration_sec": 7},
            ],
            "total_rehearsal_sec": 28,
            "note": "Ensayo ejecutado en ambiente gemelo sintético; sin impacto en producción.",
        },
    }
