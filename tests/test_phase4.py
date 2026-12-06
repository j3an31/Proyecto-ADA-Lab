"""Pruebas Fase 4 - AQP Move (normales, límite y extremos).

Ejecuta verificaciones reproducibles contra:
- Motor de planificación (src.planner.planificar_rutas)
- Integración API local (src.api.AQPHandler) sobre dataset local

No usa GPS ni servicios externos.
"""

from __future__ import annotations

import io
import json
import os
import sys
import threading
import time
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.api import AQPHandler  # noqa: E402
from src.planner import planificar_rutas  # noqa: E402


class TestFailure(AssertionError):
    pass


def assert_true(cond: bool, msg: str) -> None:
    if not cond:
        raise TestFailure(msg)


def assert_eq(actual, expected, msg: str) -> None:
    if actual != expected:
        raise TestFailure(f"{msg} | esperado={expected!r} actual={actual!r}")


def is_sorted_by_tiempo(routes: list[dict]) -> bool:
    keys = [(r["tiempo_total_min"], r["transbordos"], r["total_caminata_min"], len(r["paradas"])) for r in routes]
    return keys == sorted(keys)


def is_sorted_by_transbordos(routes: list[dict]) -> bool:
    keys = [(r["transbordos"], r["tiempo_total_min"], r["total_caminata_min"], len(r["paradas"])) for r in routes]
    return keys == sorted(keys)


def run_case(results: list[dict], category: str, name: str, fn) -> None:
    start = time.perf_counter()
    try:
        detail = fn()
        results.append({
            "category": category,
            "name": name,
            "status": "PASS",
            "detail": detail,
            "duration_ms": round((time.perf_counter() - start) * 1000, 2),
        })
        print(f"[PASS] {category} | {name} :: {detail}")
    except Exception as e:
        results.append({
            "category": category,
            "name": name,
            "status": "FAIL",
            "detail": str(e),
            "duration_ms": round((time.perf_counter() - start) * 1000, 2),
        })
        print(f"[FAIL] {category} | {name} :: {e}")


def start_test_server():
    server = ThreadingHTTPServer(("127.0.0.1", 0), AQPHandler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address
    return server, host, port


def http_get_json(host: str, port: int, path: str):
    conn = HTTPConnection(host, port, timeout=10)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        body = resp.read()
        return resp.status, json.loads(body.decode("utf-8"))
    finally:
        conn.close()


def http_post_json(host: str, port: int, path: str, payload: dict):
    conn = HTTPConnection(host, port, timeout=10)
    try:
        raw = json.dumps(payload).encode("utf-8")
        conn.request("POST", path, body=raw, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        body = resp.read()
        return resp.status, json.loads(body.decode("utf-8"))
    finally:
        conn.close()


def main() -> int:
    results: list[dict] = []

    # ------------------- CASOS NORMALES -------------------
    def normal_directa():
        r = planificar_rutas("P01", "P08", franja="hora_valle", max_transbordos=0, criterio="tiempo")
        assert_true(r["ok"], "debe encontrar ruta")
        assert_eq(r["max_transbordos"], 0, "K debe respetarse")
        assert_true(len(r["rutas"]) >= 1, "debe haber al menos 1 ruta")
        best = r["rutas"][0]
        assert_eq(best["transbordos"], 0, "ruta directa debe tener 0 transbordos")
        assert_true(is_sorted_by_tiempo(r["rutas"]), "rutas deben estar ordenadas por tiempo")
        return f"rutas={len(r['rutas'])} mejor={best['tiempo_total_min']}min/{best['transbordos']}t"

    def normal_con_transbordos_123():
        details = []
        for k in (1, 2, 3):
            r = planificar_rutas("P13", "P01", franja="hora_valle", max_transbordos=k, criterio="tiempo")
            if k == 1:
                assert_true(not r["ok"], "K=1 no debe alcanzar P13->P01")
                assert_true("máximo 1 transbordo" in r["mensaje"], "mensaje debe mencionar límite K")
            else:
                assert_true(r["ok"], f"K={k} debe encontrar ruta")
                best = r["rutas"][0]
                assert_true(best["transbordos"] <= k, "transbordos debe respetar K")
                details.append(f"K={k}:{best['tiempo_total_min']}min/{best['transbordos']}t")
        return "; ".join(details)

    def normal_franjas_mismo_par():
        rv = planificar_rutas("P01", "P12", franja="hora_valle", max_transbordos=2, criterio="tiempo")
        rp = planificar_rutas("P01", "P12", franja="hora_punta", max_transbordos=2, criterio="tiempo")
        assert_true(rv["ok"] and rp["ok"], "ambas franjas deben devolver ruta")
        bv, bp = rv["rutas"][0], rp["rutas"][0]
        assert_true(bp["tiempo_total_min"] > bv["tiempo_total_min"], "hora_punta debe ser más lenta que hora_valle")
        assert_eq(rv["franja"], "hora_valle", "franja valle")
        assert_eq(rp["franja"], "hora_punta", "franja punta")
        return f"valle={bv['tiempo_total_min']}min punta={bp['tiempo_total_min']}min"

    def normal_criterio_tradeoff():
        rt = planificar_rutas("P05", "P11", franja="hora_valle", max_transbordos=3, criterio="tiempo")
        rc = planificar_rutas("P05", "P11", franja="hora_valle", max_transbordos=3, criterio="transbordos")
        assert_true(rt["ok"] and rc["ok"], "ambas consultas deben devolver rutas")
        assert_true(len(rt["rutas"]) >= 2, "debe haber alternativas")
        assert_true(is_sorted_by_tiempo(rt["rutas"]), "orden por tiempo inválido")
        assert_true(is_sorted_by_transbordos(rc["rutas"]), "orden por transbordos inválido")
        bt, bc = rt["rutas"][0], rc["rutas"][0]
        assert_true((bt["tiempo_total_min"], bt["transbordos"]) != (bc["tiempo_total_min"], bc["transbordos"]),
                    "el mejor resultado debe cambiar por criterio")
        assert_true(bt["tiempo_total_min"] <= bc["tiempo_total_min"], "criterio tiempo debe priorizar menor tiempo")
        assert_true(bc["transbordos"] <= bt["transbordos"], "criterio transbordos debe priorizar menos transbordos")
        return f"tiempo={bt['tiempo_total_min']}min/{bt['transbordos']}t vs transbordos={bc['tiempo_total_min']}min/{bc['transbordos']}t"

    # ------------------- CASOS LÍMITE -------------------
    def limite_mismo_origen_destino():
        r = planificar_rutas("P08", "P08", franja="hora_punta", max_transbordos=2, criterio="tiempo")
        assert_true(r["ok"], "origen==destino debe ser ok")
        assert_true(len(r["rutas"]) == 1, "debe devolver 1 ruta")
        ruta = r["rutas"][0]
        assert_eq(ruta["tiempo_total_min"], 0, "tiempo debe ser 0")
        assert_eq(ruta["transbordos"], 0, "transbordos debe ser 0")
        assert_eq(ruta["paradas"], ["P08"], "parada debe ser solo origen")
        assert_true("mismo paradero" in r["mensaje"].lower(), "mensaje debe ser claro")
        return r["mensaje"]

    def limite_k0_sin_ruta_valida():
        r = planificar_rutas("P13", "P01", franja="hora_valle", max_transbordos=0, criterio="tiempo")
        assert_true(not r["ok"], "K=0 no debe encontrar ruta para P13->P01")
        assert_eq(r["rutas"], [], "rutas debe estar vacío")
        assert_true("máximo 0 transbordo" in r["mensaje"].lower(), "mensaje debe mencionar K=0")
        assert_true("aumenta k" in r["mensaje"].lower() and "hasta 3" in r["mensaje"].lower(), "debe sugerir subir K")
        return r["mensaje"]

    def limite_k3_maximo_y_ruta_tope():
        r = planificar_rutas("P13", "P01", franja="hora_valle", max_transbordos=3, criterio="tiempo")
        assert_true(r["ok"], "K=3 debe encontrar ruta")
        assert_eq(r["max_transbordos"], 3, "K debe ser 3")
        assert_true(any(rt["transbordos"] == 3 for rt in r["rutas"]), "debe existir al menos una ruta con 3 transbordos")
        assert_true(all(rt["transbordos"] <= 3 for rt in r["rutas"]), "ninguna ruta debe exceder K=3")
        return f"rutas={len(r['rutas'])} transbordos={[rt['transbordos'] for rt in r['rutas']]}"

    def limite_fronteras_sectores():
        r = planificar_rutas("P14", "P01", franja="hora_valle", max_transbordos=3, criterio="tiempo")
        assert_true(r["ok"], "debe encontrar ruta")
        best = r["rutas"][0]
        sectores = {p.get("sector") for p in best.get("paradas_detalle", [])}
        assert_true({"Sur", "Norte"}.issubset(sectores), "debe atravesar sectores Sur y Norte")
        assert_true(best["transbordos"] >= 1, "la ruta debe incluir transbordo(s)")
        return f"sectores={sorted(s for s in sectores if s)} transbordos={best['transbordos']}"

    # ------------------- CASOS EXTREMOS / INVÁLIDOS -------------------
    def extremo_k_fuera_rango_y_tipo():
        r_neg = planificar_rutas("P01", "P08", franja="hora_valle", max_transbordos=-1, criterio="tiempo")
        r_hi = planificar_rutas("P01", "P08", franja="hora_valle", max_transbordos=5, criterio="tiempo")
        r_str = planificar_rutas("P01", "P12", franja="hora_valle", max_transbordos="dos", criterio="tiempo")
        assert_eq(r_neg["max_transbordos"], 0, "K negativo debe ajustarse a 0")
        assert_true(any("ajustó a 0" in a.lower() for a in r_neg["avisos"]), "aviso K negativo")
        assert_eq(r_hi["max_transbordos"], 3, "K>3 debe ajustarse a 3")
        assert_true(any("ajustó a 3" in a.lower() for a in r_hi["avisos"]), "aviso K alto")
        assert_eq(r_str["max_transbordos"], 2, "K inválido tipo debe usar default 2")
        assert_true(any("valor por defecto" in a.lower() for a in r_str["avisos"]), "aviso K tipo inválido")
        assert_true(r_neg["ok"] and r_hi["ok"] and r_str["ok"], "consultas deben responder controladamente")
        return "K=-1->0, K=5->3, K='dos'->2 (avisos OK)"

    def extremo_origen_destino_inexistente():
        r1 = planificar_rutas("P99", "P01", franja="hora_valle", max_transbordos=2, criterio="tiempo")
        r2 = planificar_rutas("P01", "XXX", franja="hora_valle", max_transbordos=2, criterio="tiempo")
        assert_true(not r1["ok"] and not r2["ok"], "debe fallar controladamente")
        assert_eq(r1["rutas"], [], "sin rutas P99")
        assert_eq(r2["rutas"], [], "sin rutas XXX")
        assert_true("origen inexistente" in r1["mensaje"].lower(), "mensaje origen inexistente")
        assert_true("destino inexistente" in r2["mensaje"].lower(), "mensaje destino inexistente")
        return f"P99:{r1['mensaje']} | XXX:{r2['mensaje']}"

    def extremo_franja_criterio_invalidos():
        r = planificar_rutas("P01", "P12", franja="noche", max_transbordos=2, criterio="raro")
        assert_true(r["ok"], "debe responder con fallback")
        assert_eq(r["franja"], "hora_valle", "franja fallback a hora_valle")
        assert_eq(r["criterio"], "tiempo", "criterio fallback a tiempo")
        assert_true(any("franja inválida" in a.lower() for a in r["avisos"]), "debe avisar franja inválida")
        assert_true(is_sorted_by_tiempo(r["rutas"]), "fallback criterio tiempo debe ordenar por tiempo")
        return f"franja={r['franja']} criterio={r['criterio']} avisos={len(r['avisos'])}"

    # ------------------- INTEGRACIÓN API -------------------
    def api_integracion_basica_y_bordes():
        server, host, port = start_test_server()
        try:
            st, health = http_get_json(host, port, "/api/health")
            assert_eq(st, 200, "health status")
            assert_true(health.get("ok") is True, "health ok")

            st, meta = http_get_json(host, port, "/api/meta")
            assert_eq(st, 200, "meta status")
            assert_eq(len(meta.get("paraderos", [])), 20, "20 paraderos")
            assert_eq(len(meta.get("lineas", [])), 6, "6 lineas")

            st, plan = http_post_json(host, port, "/api/planificar", {
                "origen": "P01", "destino": "P12", "franja": "hora_valle", "max_transbordos": 2, "criterio": "tiempo"
            })
            assert_eq(st, 200, "plan normal status")
            assert_true(plan["ok"] and len(plan["rutas"]) >= 1, "plan normal debe devolver rutas")

            st, borde = http_post_json(host, port, "/api/planificar", {
                "origen": "P08", "destino": "P08", "franja": "hora_valle", "max_transbordos": 2, "criterio": "tiempo"
            })
            assert_eq(st, 200, "origen==destino status")
            assert_true(borde["ok"] and borde["rutas"][0]["tiempo_total_min"] == 0, "borde origen==destino")

            st, inval = http_post_json(host, port, "/api/planificar", {
                "origen": "P99", "destino": "P01", "franja": "hora_valle", "max_transbordos": 2, "criterio": "tiempo"
            })
            assert_eq(st, 200, "inexistente status controlado")
            assert_true(inval["ok"] is False, "inexistente ok false")

            st, bad = http_post_json(host, port, "/api/planificar", {"origen": "P01"})
            assert_eq(st, 400, "faltan campos debe ser 400")
            assert_true("destino" in bad.get("detail", "").lower(), "mensaje 400 claro")
            return "health/meta/plan/borde/inexistente/400 OK"
        finally:
            server.shutdown()
            server.server_close()

    # Registrar casos
    run_case(results, "Normal", "Ruta directa (0 transbordos)", normal_directa)
    run_case(results, "Normal", "Rutas con 1,2,3 transbordos (P13->P01)", normal_con_transbordos_123)
    run_case(results, "Normal", "Misma ruta en hora_valle vs hora_punta", normal_franjas_mismo_par)
    run_case(results, "Normal", "Criterio tiempo vs transbordos (trade-off)", normal_criterio_tradeoff)

    run_case(results, "Límite", "origen == destino", limite_mismo_origen_destino)
    run_case(results, "Límite", "K=0 sin ruta válida (sugerencia subir K)", limite_k0_sin_ruta_valida)
    run_case(results, "Límite", "K=3 máximo y ruta con tope 3 transbordos", limite_k3_maximo_y_ruta_tope)
    run_case(results, "Límite", "Ruta atraviesa sectores/nodos frontera", limite_fronteras_sectores)

    run_case(results, "Extremo", "K fuera de rango/tipo inválido (-1,5,'dos')", extremo_k_fuera_rango_y_tipo)
    run_case(results, "Extremo", "Origen/destino inexistente (P99, XXX)", extremo_origen_destino_inexistente)
    run_case(results, "Extremo", "Franja y criterio inválidos (fallback)", extremo_franja_criterio_invalidos)
    run_case(results, "Integración", "API local /api/health,/api/meta,/api/planificar", api_integracion_basica_y_bordes)

    # Resumen
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = total - passed

    print("\n" + "=" * 90)
    print("RESUMEN FASE 4")
    print("=" * 90)
    print(f"Total: {total} | PASS: {passed} | FAIL: {failed}")
    for r in results:
        print(f"- [{r['status']}] ({r['category']}) {r['name']} [{r['duration_ms']} ms]")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
