"""Benchmark Fase 5 - AQP Move (escalabilidad simulada).

Mide tiempos para tamaños de entrada N = 100, 500, 1000, 5000.

Definición de tamaño de entrada (explícita y reproducible):
- N = número de nodos/paraderos en un grafo dirigido sintético generado localmente.
- Para cada N se usa la misma semilla (seed=42) y grado de salida aprox. 4.
- Se mide `dijkstra_shortest_path` (usa MinHeap del proyecto) desde un origen fijo
  sobre el grafo completo (sin destino, para recorrer alcanzables).
- Se mide `mergesort` del proyecto sobre N rutas candidatas sintéticas.

Alcance: simulación local, sin GPS ni tráfico en vivo.
No modifica la lógica algorítmica del núcleo.
"""

from __future__ import annotations

import os
import random
import resource
import sys
import time
import tracemalloc

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from src.dijkstra import dijkstra_shortest_path
from src.mergesort import mergesort


class SyntheticGraph:
    """Grafo mínimo compatible con dijkstra_shortest_path (duck typing)."""

    def __init__(self, n: int, seed: int = 42, out_degree: int = 4):
        self.nodes = {}
        self.adjacency = {}
        rng = random.Random(seed)
        sectors = ["Norte", "Oeste", "Sur", "Este"]
        for i in range(n):
            nid = f"N{i:04d}"
            self.nodes[nid] = {
                "id": nid,
                "nombre": f"Nodo {i}",
                "lat": -16.4 + (i % 100) * 0.001,
                "lng": -71.55 + (i // 100) * 0.001,
                "sector": sectors[i % len(sectors)],
                "es_frontera": i % 10 == 0,
            }
            self.adjacency[nid] = []

        ids = list(self.nodes.keys())
        for i, src in enumerate(ids):
            targets = set()
            for k in range(1, out_degree + 1):
                targets.add(ids[(i + k) % n])
            # salto extra para variabilidad/conectividad
            targets.add(ids[(i + rng.randint(1, max(1, n - 1))) % n])
            targets.discard(src)
            for dst in sorted(targets):
                tv = round(rng.uniform(2.0, 12.0), 2)   # "hora_valle"
                tp = round(tv * rng.uniform(1.3, 1.9), 2) # "hora_punta"
                # Dijkstra usa edge.weight_min; exponemos ambos perfiles por atributo.
                edge = _Edge(
                    origin=src,
                    destination=dst,
                    line_id=f"L{(i % 6) + 1}",
                    edge_type="bus",
                    weight_min_valle=tv,
                    weight_min_punta=tp,
                )
                self.adjacency[src].append(edge)

    def has_stop(self, stop_id: str) -> bool:
        return stop_id in self.nodes

    def get_neighbors(self, stop_id: str):
        # dijkstra_shortest_path usa edge.weight_min; por defecto dejamos valle.
        return list(self.adjacency.get(stop_id, []))

    def set_profile(self, profile: str) -> None:
        for edges in self.adjacency.values():
            for e in edges:
                e.set_profile(profile)


class _Edge:
    """Arista sintética compatible (atributos usados por dijkstra/planner)."""

    def __init__(self, origin, destination, line_id, edge_type, weight_min_valle, weight_min_punta):
        self.origin = origin
        self.destination = destination
        self.line_id = line_id
        self.edge_type = edge_type
        self._valle = weight_min_valle
        self._punta = weight_min_punta
        self.weight_min = weight_min_valle
        self.distance_km = round(weight_min_valle * 0.18, 3)
        self.travel_time_min = weight_min_valle
        self.sector_origin = None
        self.sector_destination = None

    def set_profile(self, profile: str) -> None:
        if profile == "hora_punta":
            self.weight_min = self._punta
            self.travel_time_min = self._punta
        else:
            self.weight_min = self._valle
            self.travel_time_min = self._valle


def build_route_candidates(n: int, seed: int = 42) -> list[dict]:
    rng = random.Random(seed)
    routes = []
    for i in range(n):
        routes.append({
            "id": f"R{i:05d}",
            "tiempo_total_min": round(rng.uniform(10, 180), 2),
            "transbordos": rng.randint(0, 3),
            "total_caminata_min": round(rng.uniform(0, 15), 2),
            "paradas": ["P"] * rng.randint(2, 12),
        })
    return routes


def measure_case(n: int) -> dict:
    tracemalloc.start()
    rss_before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    t0 = time.perf_counter()
    g = SyntheticGraph(n=n, seed=42, out_degree=4)
    t_build = time.perf_counter() - t0

    source = "N0000"
    g.set_profile("hora_valle")
    t1 = time.perf_counter()
    dj = dijkstra_shortest_path(g, source, target=None, allowed_nodes=None)
    t_dijkstra_valle = time.perf_counter() - t1

    g.set_profile("hora_punta")
    t2 = time.perf_counter()
    dj2 = dijkstra_shortest_path(g, source, target=None, allowed_nodes=None)
    t_dijkstra_punta = time.perf_counter() - t2

    candidates = build_route_candidates(n, seed=42)
    t3 = time.perf_counter()
    ordered = mergesort(
        candidates,
        key=lambda r: (r["tiempo_total_min"], r["transbordos"], r["total_caminata_min"], len(r["paradas"])),
    )
    t_mergesort = time.perf_counter() - t3

    current_mem, peak_mem = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    rss_after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss

    reachable = sum(1 for v in dj["distances"].values() if v != float("inf"))
    reachable_punta = sum(1 for v in dj2["distances"].values() if v != float("inf"))
    # validación mínima: mergesort ordenado
    ok_sorted = all(
        (ordered[i]["tiempo_total_min"], ordered[i]["transbordos"]) <= (ordered[i+1]["tiempo_total_min"], ordered[i+1]["transbordos"])
        or (ordered[i]["tiempo_total_min"] != ordered[i+1]["tiempo_total_min"] or ordered[i]["transbordos"] != ordered[i+1]["transbordos"])
        for i in range(min(len(ordered)-1, 200))
    )
    # verificación estricta completa para confianza
    keys = [(r["tiempo_total_min"], r["transbordos"], r["total_caminata_min"], len(r["paradas"])) for r in ordered]
    ok_sorted = keys == sorted(keys)

    return {
        "n": n,
        "build_s": t_build,
        "dijkstra_valle_s": t_dijkstra_valle,
        "dijkstra_punta_s": t_dijkstra_punta,
        "mergesort_s": t_mergesort,
        "total_s": t_build + t_dijkstra_valle + t_dijkstra_punta + t_mergesort,
        "reachable": reachable,
        "reachable_punta": reachable_punta,
        "mergesort_ok": ok_sorted,
        "py_peak_kib": peak_mem / 1024,
        "py_current_kib": current_mem / 1024,
        "rss_before_kib": rss_before,
        "rss_after_kib": rss_after,
        "rss_delta_kib": rss_after - rss_before,
    }


def main() -> int:
    sizes = [100, 500, 1000, 5000]
    print("BENCHMARK FASE 5 - AQP Move")
    print("Definicion de N: nodos/paraderos en grafo dirigido sintetico reproducible (seed=42, grado_salida~4).")
    print("Medicion: construccion grafo + Dijkstra (hora_valle y hora_punta, sin destino) + Mergesort de N candidatos.")
    print("Sin GPS ni trafico en vivo. Ejecucion local.\n")

    # Calentamiento (reduce ruido de primera ejecucion)
    wg = SyntheticGraph(50, seed=1)
    wg.set_profile("hora_valle")
    dijkstra_shortest_path(wg, "N0000")
    mergesort(build_route_candidates(50, seed=1), key=lambda x: x["tiempo_total_min"])

    results = []
    for n in sizes:
        r = measure_case(n)
        results.append(r)
        print(
            f"N={n:>4} | build={r['build_s']*1000:8.2f} ms | "
            f"dijkstra_valle={r['dijkstra_valle_s']*1000:8.2f} ms | "
            f"dijkstra_punta={r['dijkstra_punta_s']*1000:8.2f} ms | "
            f"mergesort={r['mergesort_s']*1000:8.2f} ms | "
            f"total={r['total_s']*1000:8.2f} ms | "
            f"py_peak={r['py_peak_kib']:.1f} KiB | rss_delta={r['rss_delta_kib']} KiB | "
            f"alcanzables={r['reachable']} | sort_ok={r['mergesort_ok']}"
        )

    print("\nTABLA (resumen)")
    print("| N | build (ms) | Dijkstra valle (ms) | Dijkstra punta (ms) | Mergesort (ms) | Total (ms) | Pico mem Python tracemalloc (KiB) | Delta RSS proceso (KiB) | Alcanzables |")
    print("|---:|---:|---:|---:|---:|---:|---:|---:|---:|")
    for r in results:
        print(
            f"| {r['n']} | {r['build_s']*1000:.2f} | {r['dijkstra_valle_s']*1000:.2f} | "
            f"{r['dijkstra_punta_s']*1000:.2f} | {r['mergesort_s']*1000:.2f} | {r['total_s']*1000:.2f} | "
            f"{r['py_peak_kib']:.1f} | {r['rss_delta_kib']} | {r['reachable']} |"
        )

    print("\nLIMITACIONES DE MEDICION DE MEMORIA")
    print("- Pico mem Python (tracemalloc): mide asignaciones Python rastreadas durante el caso; no incluye toda la memoria nativa interna del proceso.")
    print("- Delta RSS proceso (ru_maxrss, Linux): es referencia del pico RSS del proceso; puede permanecer igual aunque se libere memoria (el allocator puede retenerla), por eso no aísla perfectamente por caso.")
    print("- Las mediciones son locales y reproducibles (seed fija), pero dependen del hardware/carga del equipo.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
