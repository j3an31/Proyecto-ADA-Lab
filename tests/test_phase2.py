"""Prueba rápida de Fase 2 (consola).

Ejecuta consultas de ejemplo sobre el dataset y muestra un resumen legible.
No usa frameworks de testing externos.
"""

from __future__ import annotations

import os
import sys

# Permite ejecutar: python tests/test_phase2.py
ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.planner import planificar_rutas


def print_result(title: str, result: dict) -> None:
    print("=" * 80)
    print(title)
    print(f"ok: {result.get('ok')}")
    print(f"mensaje: {result.get('mensaje')}")
    print(
        f"origen={result.get('origen')} destino={result.get('destino')} "
        f"franja={result.get('franja')} K={result.get('max_transbordos')} criterio={result.get('criterio')}"
    )
    resumen = result.get("resumen", {})
    if resumen:
        print(
            "resumen:",
            f"sectores={resumen.get('origen_sector')}->{resumen.get('destino_sector')}",
            f"relevantes={resumen.get('sectores_relevantes')}",
            f"dijkstra_global={resumen.get('dijkstra_global_costo_min')}",
        )
    for aviso in result.get("avisos", []):
        print(f"aviso: {aviso}")

    rutas = result.get("rutas", [])
    if not rutas:
        print("rutas: (ninguna)")
        return

    for i, ruta in enumerate(rutas[:3], start=1):
        print(
            f"ruta #{i}: tiempo={ruta['tiempo_total_min']} min, "
            f"transbordos={ruta['transbordos']}, caminata={ruta['total_caminata_min']} min"
        )
        print(f"  paradas: {' -> '.join(ruta['paradas'])}")
        if ruta["pasos"]:
            pasos_txt = []
            for p in ruta["pasos"]:
                marca = "*" if p.get("es_transbordo") else " "
                pasos_txt.append(
                    f"{marca}{p['origen']}-{p['destino']}({p['linea_id']}/{p['tipo']},{p['tiempo_min']}m)"
                )
            print("  pasos: " + " | ".join(pasos_txt))
        else:
            print("  pasos: (sin viaje)")


def main() -> int:
    cases = [
        (
            "Caso 1: ruta directa (misma línea, 0 transbordos esperables)",
            dict(origen_id="P01", destino_id="P08", franja="hora_valle", max_transbordos=0, criterio="tiempo"),
        ),
        (
            "Caso 2: ruta con transbordos (Norte -> Sur, permitir hasta 2)",
            dict(origen_id="P01", destino_id="P12", franja="hora_valle", max_transbordos=2, criterio="tiempo"),
        ),
        (
            "Caso 3: origen == destino",
            dict(origen_id="P08", destino_id="P08", franja="hora_valle", max_transbordos=2, criterio="tiempo"),
        ),
        (
            "Caso 4: límite restrictivo de transbordos (K=1 para ruta que requiere 2)",
            dict(origen_id="P13", destino_id="P01", franja="hora_valle", max_transbordos=1, criterio="tiempo"),
        ),
        (
            "Caso 5: misma consulta con K=3 y criterio por menos transbordos",
            dict(origen_id="P13", destino_id="P01", franja="hora_punta", max_transbordos=3, criterio="transbordos"),
        ),
        (
            "Caso 6: nodo inexistente (manejo controlado)",
            dict(origen_id="P99", destino_id="P01", franja="hora_valle", max_transbordos=2, criterio="tiempo"),
        ),
    ]

    for title, kwargs in cases:
        result = planificar_rutas(**kwargs)
        print_result(title, result)

    print("=" * 80)
    print("Prueba rápida de Fase 2 finalizada.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
