"""Servidor HTTP/JSON REST API y archivos estáticos para P09 (Core que se explica y se cura).

Uso:
    python3 engine/server.py
    PORT=8090 python3 engine/server.py
"""

from __future__ import annotations

import json
import mimetypes
import os
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from engine.executor import BoundedExecutor
from engine.remedy import get_remedy_by_id, load_remedy_templates, rehearse_in_twin
from engine.simulator import (
    evaluate_scenario,
    get_scenario_by_id,
    load_program_cards,
    load_scenarios,
)

WEB_DIR = REPO_ROOT / "web"
EXECUTOR = BoundedExecutor()


class P09RequestHandler(BaseHTTPRequestHandler):
    server_version = "P09CoreCurable/0.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        if os.environ.get("P09_QUIET") != "1":
            super().log_message(format, *args)

    def _set_cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._set_cors()
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw) if raw.strip() else {}

    def _serve_static(self, rel_path: str) -> None:
        target = WEB_DIR / "index.html" if rel_path in ("", "/") else (WEB_DIR / rel_path.lstrip("/")).resolve()
        if WEB_DIR.resolve() not in target.parents and target != WEB_DIR.resolve():
            self._send_json(HTTPStatus.FORBIDDEN, {"error": "Acceso denegado."})
            return
        if not target.exists() or not target.is_file():
            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"No encontrado: {rel_path}"})
            return

        ctype, _ = mimetypes.guess_type(str(target))
        ctype = ctype or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype = f"{ctype}; charset=utf-8"

        data = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self._set_cors()
        self.end_headers()
        self.wfile.write(data)

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self._set_cors()
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        try:
            if path == "/api/health":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "status": "ok",
                        "service": "P09 - Core que se explica y se cura",
                        "deterministic_no_llm": True,
                        "read_only_kill_switch": EXECUTOR.read_only_kill_switch,
                        "preapproved_actions_count": 0,
                    },
                )
                return

            if path == "/api/scenarios":
                self._send_json(HTTPStatus.OK, {"scenarios": load_scenarios()})
                return

            if path == "/api/evaluate":
                sc_id = qs.get("scenario", ["SC-01"])[0]
                action = qs.get("action", ["REINTENTAR"])[0]
                sc = get_scenario_by_id(sc_id)
                if not sc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Escenario no encontrado: {sc_id}"})
                    return
                result = evaluate_scenario(sc, action=action)
                result["read_only_kill_switch"] = EXECUTOR.read_only_kill_switch
                self._send_json(HTTPStatus.OK, result)
                return

            if path == "/api/programs":
                self._send_json(HTTPStatus.OK, {"programs": load_program_cards()})
                return

            if path == "/api/remedies":
                self._send_json(HTTPStatus.OK, {"templates": load_remedy_templates()})
                return

            if path == "/api/approvals":
                self._send_json(
                    HTTPStatus.OK,
                    {
                        "read_only_kill_switch": EXECUTOR.read_only_kill_switch,
                        "requests": EXECUTOR.list_requests(),
                        "audit_log": EXECUTOR.get_audit_log(),
                    },
                )
                return

            if path.startswith("/api/"):
                self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Endpoint no encontrado: {path}"})
                return

            self._serve_static(path)
        except Exception as exc:  # noqa: BLE001
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json()

            if path == "/api/rehearse":
                tpl_id = str(body.get("template_id", ""))
                res = rehearse_in_twin(tpl_id)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
                return

            if path == "/api/actions/request":
                sc_id = str(body.get("scenario_id", "SC-01"))
                tpl_id = body.get("template_id")
                actor = str(body.get("actor", "operador_guardia")).strip() or "operador_guardia"
                raw_sql = body.get("raw_sql")
                sc = get_scenario_by_id(sc_id)
                if not sc:
                    self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Escenario no encontrado: {sc_id}"})
                    return
                evaluated = evaluate_scenario(sc)
                tpl = get_remedy_by_id(tpl_id) if tpl_id else evaluated.get("recommended_remedy")
                res = EXECUTOR.request_action(sc_id, tpl, evaluated["certificate"], actor=actor, raw_sql=raw_sql)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
                return

            if path == "/api/actions/sign":
                req_id = str(body.get("request_id", ""))
                actor = str(body.get("actor", "lider_contable")).strip() or "lider_contable"
                decision = str(body.get("decision", "APPROVE"))
                reason = str(body.get("reason", ""))
                res = EXECUTOR.sign_action(req_id, actor=actor, decision=decision, reason=reason)
                self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
                return

            if path == "/api/kill-switch":
                enabled = bool(body.get("enabled", True))
                actor = str(body.get("actor", "operador_guardia")).strip() or "operador_guardia"
                res = EXECUTOR.toggle_kill_switch(enabled, actor=actor)
                self._send_json(HTTPStatus.OK, res)
                return

            self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Endpoint no encontrado: {path}"})
        except Exception as exc:  # noqa: BLE001
            self._send_json(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": str(exc)})


def run(host: str = "0.0.0.0", port: int | None = None) -> None:
    bind_port = port if port is not None else int(os.environ.get("PORT", "8090"))
    server = ThreadingHTTPServer((host, bind_port), P09RequestHandler)
    print(f"P09 · Core que se explica y se cura escuchando en http://{host}:{bind_port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
