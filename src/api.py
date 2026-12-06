"""API ligera (stdlib) para AQP Move - Fase 3.

Expone el dataset local y el motor de planificación (Fase 2) para el frontend.
No usa GPS ni datos en vivo. Implementada con biblioteca estándar para ejecutarse
sin dependencias externas.

Endpoints:
- GET  /api/health
- GET  /api/meta
- GET  /api/paraderos
- GET  /api/planificar?origen=...&destino=...&franja=...&max_transbordos=...&criterio=...
- POST /api/planificar  (JSON)

También sirve el frontend estático desde /frontend.
"""

from __future__ import annotations

import json
import mimetypes
import os
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .planner import DEFAULT_DATA_PATH, planificar_rutas


BASE_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = BASE_DIR / "frontend"
DATA_PATH = DEFAULT_DATA_PATH
HOST = os.environ.get("AQP_HOST", "127.0.0.1")
PORT = int(os.environ.get("AQP_PORT", "8000"))


def _load_dataset() -> dict:
    return json.loads(DATA_PATH.read_text(encoding="utf-8"))


def _json_bytes(payload: dict) -> bytes:
    return json.dumps(payload, ensure_ascii=False).encode("utf-8")


def _safe_frontend_path(request_path: str) -> Path | None:
    # Sirve / como index.html
    rel = request_path.lstrip("/")
    if rel == "":
        rel = "index.html"
    candidate = (FRONTEND_DIR / rel).resolve()
    frontend_root = FRONTEND_DIR.resolve()
    if frontend_root not in candidate.parents and candidate != frontend_root:
        return None
    if candidate.is_file():
        return candidate
    return None


class AQPHandler(BaseHTTPRequestHandler):
    server_version = "AQPMove/0.3"

    def _send_json(self, status: int, payload: dict) -> None:
        body = _json_bytes(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        if not raw:
            return {}
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception as e:
            raise ValueError(f"JSON inválido: {e}") from e
        if not isinstance(data, dict):
            raise ValueError("El body JSON debe ser un objeto.")
        return data

    def log_message(self, fmt: str, *args) -> None:
        # Log simple y legible.
        print(f"[aqp-move] {self.address_string()} - {fmt % args}")

    def do_OPTIONS(self) -> None:  # noqa: N802
        self.send_response(HTTPStatus.NO_CONTENT)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        try:
            if path == "/api/health":
                return self._send_json(200, {"ok": True, "service": "aqp-move", "dataset": DATA_PATH.name})

            if path == "/api/meta":
                data = _load_dataset()
                return self._send_json(200, {
                    "ok": True,
                    "meta": data.get("meta", {}),
                    "sectores": data.get("sectores", []),
                    "paraderos": data.get("paraderos", []),
                    "lineas": data.get("lineas", []),
                    "configuracion": data.get("configuracion", {}),
                })

            if path == "/api/paraderos":
                data = _load_dataset()
                return self._send_json(200, {
                    "ok": True,
                    "paraderos": data.get("paraderos", []),
                    "sectores": data.get("sectores", []),
                    "lineas": data.get("lineas", []),
                })

            if path == "/api/planificar":
                origen = (query.get("origen", [""])[0] or "").strip()
                destino = (query.get("destino", [""])[0] or "").strip()
                if not origen or not destino:
                    return self._send_json(400, {"ok": False, "detail": "Debe indicar 'origen' y 'destino'."})
                franja = (query.get("franja", ["hora_valle"])[0] or "hora_valle").strip()
                criterio = (query.get("criterio", ["tiempo"])[0] or "tiempo").strip()
                max_raw = query.get("max_transbordos", ["2"])[0]
                try:
                    max_transbordos = int(max_raw)
                except Exception:
                    max_transbordos = 2
                result = planificar_rutas(
                    origen_id=origen,
                    destino_id=destino,
                    franja=franja,
                    max_transbordos=max_transbordos,
                    criterio=criterio,
                    data_path=DATA_PATH,
                )
                return self._send_json(200, result)

            # Frontend / archivos estáticos
            file_path = _safe_frontend_path(path)
            if file_path is None and path not in ("/api", "/api/"):
                # SPA-like fallback: sirve index para rutas no-api
                file_path = _safe_frontend_path("/index.html")

            if file_path is None:
                return self._send_json(404, {"ok": False, "detail": "Recurso no encontrado."})

            content_type, _ = mimetypes.guess_type(str(file_path))
            content_type = content_type or "application/octet-stream"
            body = file_path.read_bytes()
            # Evitar cache agresiva durante desarrollo.
            self.send_response(200)
            self.send_header("Content-Type", content_type + ("; charset=utf-8" if content_type.startswith("text/") or content_type == "application/javascript" else ""))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)
            return
        except FileNotFoundError as e:
            return self._send_json(500, {"ok": False, "detail": f"Archivo no encontrado: {e}"})
        except Exception as e:
            return self._send_json(500, {"ok": False, "detail": f"Error interno: {e}"})

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            if path != "/api/planificar":
                return self._send_json(404, {"ok": False, "detail": "Endpoint no encontrado."})

            payload = self._read_json_body()
            origen = str(payload.get("origen", "")).strip()
            destino = str(payload.get("destino", "")).strip()
            if not origen or not destino:
                return self._send_json(400, {"ok": False, "detail": "Debe indicar 'origen' y 'destino'."})

            franja = str(payload.get("franja", "hora_valle")).strip() or "hora_valle"
            criterio = str(payload.get("criterio", "tiempo")).strip() or "tiempo"
            max_transbordos = payload.get("max_transbordos", 2)
            try:
                max_transbordos = int(max_transbordos)
            except Exception:
                max_transbordos = 2

            result = planificar_rutas(
                origen_id=origen,
                destino_id=destino,
                franja=franja,
                max_transbordos=max_transbordos,
                criterio=criterio,
                data_path=DATA_PATH,
            )
            return self._send_json(200, result)
        except ValueError as e:
            return self._send_json(400, {"ok": False, "detail": str(e)})
        except Exception as e:
            return self._send_json(500, {"ok": False, "detail": f"Error interno: {e}"})


def run(host: str = HOST, port: int = PORT) -> None:
    server = ThreadingHTTPServer((host, port), AQPHandler)
    print(f"AQP Move ejecutándose en http://{host}:{port}")
    print(f"Frontend: http://{host}:{port}/")
    print(f"API:      http://{host}:{port}/api/meta")
    print("Presiona Ctrl+C para detener.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nServidor detenido.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run()
