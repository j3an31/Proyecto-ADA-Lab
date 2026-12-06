"""Orquestador del planificador AQP Move (Fase 2).

Integra: JSON -> Graph -> SectorPartition -> Dijkstra -> DP (K<=3) -> Mergesort.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from .dijkstra import dijkstra_shortest_path
from .dp_rutas import RouteResult, optimize_with_transfers
from .graph import Graph
from .mergesort import mergesort
from .sector_partition import SectorPartition


DEFAULT_DATA_PATH = Path(__file__).resolve().parents[1] / "data" / "rutas_aqp.json"


def _normalize_profile(franja: str) -> str:
    return franja if franja in {"hora_valle", "hora_punta"} else "hora_valle"


def _normalize_criterion(criterio: str) -> str:
    c = (criterio or "").strip().lower()
    if c in {"tiempo", "tiempo_total", "menor_tiempo"}:
        return "tiempo"
    if c in {"transbordos", "menos_transbordos", "menor_transbordos"}:
        return "transbordos"
    return "tiempo"


def _clamp_k(max_transbordos: Any, default_k: int = 2) -> tuple[int, Optional[str]]:
    """Valida/ajusta K al rango 0..3. Retorna (k, aviso)."""
    aviso = None
    try:
        k = int(max_transbordos)
    except Exception:
        return default_k, f"max_transbordos inválido ({max_transbordos!r}); se usó valor por defecto {default_k}."

    if k < 0:
        return 0, "max_transbordos menor que 0; se ajustó a 0."
    if k > 3:
        return 3, "max_transbordos mayor que 3; se ajustó a 3 (límite del proyecto)."
    return k, aviso


def _route_key(route: RouteResult, criterio: str):
    if criterio == "transbordos":
        return (route.transfers, route.total_time_min, route.total_walk_min, len(route.stops))
    return (route.total_time_min, route.transfers, route.total_walk_min, len(route.stops))


def _format_route(route: RouteResult, graph: Graph) -> Dict[str, Any]:
    data = route.to_dict()
    paradas_detalle = []
    for stop_id in route.stops:
        stop = graph.get_stop(stop_id) or {}
        paradas_detalle.append({
            "id": stop_id,
            "nombre": stop.get("nombre"),
            "sector": stop.get("sector"),
            "lat": stop.get("lat"),
            "lng": stop.get("lng"),
            "es_frontera": stop.get("es_frontera"),
        })
    data["paradas_detalle"] = paradas_detalle

    total_dist_km = 0.0
    for step in data.get("pasos", []):
        total_dist_km += float(step.get("distancia_km", 0.0) or 0.0)
        # enriquecer paso con nombres para consumo UI/informe
        o = graph.get_stop(step.get("origen")) or {}
        d = graph.get_stop(step.get("destino")) or {}
        step["origen_nombre"] = o.get("nombre")
        step["destino_nombre"] = d.get("nombre")
        step["origen_sector"] = o.get("sector")
        step["destino_sector"] = d.get("sector")
    data["total_distancia_km"] = round(total_dist_km, 3)
    data["total_caminata_km"] = round(sum(float(s.get("distancia_km", 0.0) or 0.0) for s in data.get("pasos", []) if s.get("tipo") == "caminata"), 3)
    return data


def planificar_rutas(
    origen_id: str,
    destino_id: str,
    franja: str = "hora_valle",
    max_transbordos: int = 2,
    criterio: str = "tiempo",
    data_path: str | Path = DEFAULT_DATA_PATH,
) -> Dict[str, Any]:
    """Planifica rutas integrando todas las estructuras/algoritmos de Fase 2.

    Retorna un diccionario serializable con estado, mensaje y rutas.
    Nunca lanza excepción no controlada para casos de usuario (nodos/ruta/K).
    """
    avisos: List[str] = []
    franja_norm = _normalize_profile(franja)
    if franja != franja_norm:
        avisos.append(f"Franja inválida ({franja!r}); se usó 'hora_valle'.")
    criterio_norm = _normalize_criterion(criterio)

    try:
        graph = Graph.from_json(data_path, time_profile=franja_norm)
    except Exception as e:
        return {
            "ok": False,
            "mensaje": f"No se pudo cargar el dataset: {e}",
            "origen": origen_id,
            "destino": destino_id,
            "franja": franja_norm,
            "max_transbordos": max_transbordos,
            "criterio": criterio_norm,
            "rutas": [],
            "avisos": avisos,
        }

    k, aviso_k = _clamp_k(max_transbordos, default_k=graph.get_default_max_transfers())
    if aviso_k:
        avisos.append(aviso_k)

    # Validación de nodos.
    if not graph.has_stop(origen_id):
        return {
            "ok": False,
            "mensaje": f"Paradero de origen inexistente: {origen_id}",
            "origen": origen_id,
            "destino": destino_id,
            "franja": franja_norm,
            "max_transbordos": k,
            "criterio": criterio_norm,
            "rutas": [],
            "avisos": avisos,
        }
    if not graph.has_stop(destino_id):
        return {
            "ok": False,
            "mensaje": f"Paradero de destino inexistente: {destino_id}",
            "origen": origen_id,
            "destino": destino_id,
            "franja": franja_norm,
            "max_transbordos": k,
            "criterio": criterio_norm,
            "rutas": [],
            "avisos": avisos,
        }

    # Caso borde: origen == destino.
    if origen_id == destino_id:
        stop = graph.get_stop(origen_id) or {"id": origen_id}
        return {
            "ok": True,
            "mensaje": "El origen y el destino son el mismo paradero. No se requiere viaje.",
            "origen": origen_id,
            "destino": destino_id,
            "franja": franja_norm,
            "max_transbordos": k,
            "criterio": criterio_norm,
            "rutas": [
                {
                    "tiempo_total_min": 0,
                    "transbordos": 0,
                    "paradas": [origen_id],
                    "paradas_detalle": [{
                        "id": origen_id,
                        "nombre": stop.get("nombre"),
                        "sector": stop.get("sector"),
                        "lat": stop.get("lat"),
                        "lng": stop.get("lng"),
                        "es_frontera": stop.get("es_frontera"),
                    }],
                    "pasos": [],
                    "total_caminata_min": 0,
                    "total_espera_min": 0,
                    "total_penalizacion_transbordo_min": 0,
                    "total_distancia_km": 0,
                    "total_caminata_km": 0,
                }
            ],
            "resumen": {
                "origen_nombre": stop.get("nombre"),
                "destino_nombre": stop.get("nombre"),
                "origen_sector": stop.get("sector"),
                "destino_sector": stop.get("sector"),
                "sectores_relevantes": [stop.get("sector")] if stop.get("sector") else [],
                "total_rutas": 1,
                "dijkstra_global_reachable": True,
                "dijkstra_global_costo_min": 0,
                "dijkstra_acotado_reachable": True,
                "particion_sectorial": SectorPartition(graph).summary(),
            },
            "avisos": avisos,
        }

    # 1) Partición sectorial (Divide y Vencerás).
    partition = SectorPartition(graph)
    origen_sector = partition.get_sector_for_stop(origen_id)
    destino_sector = partition.get_sector_for_stop(destino_id)
    sectores_relevantes = partition.get_relevant_sectors(origen_id, destino_id)

    # Nodos relevantes (sectores involucrados + fronteras) para acotar Dijkstra informativo.
    nodos_relevantes = set()
    for sid in sectores_relevantes:
        for nid in partition.get_nodes_in_sector(sid):
            nodos_relevantes.add(nid)
    for nid in partition.get_border_stops():
        nodos_relevantes.add(nid)
    if not nodos_relevantes:
        nodos_relevantes = set(graph.get_stop_ids())

    # 2) Dijkstra (goloso + min-heap): referencia de menor costo sin límite K.
    dijkstra_global = dijkstra_shortest_path(graph, origen_id, destino_id)
    dijkstra_acotado = dijkstra_shortest_path(graph, origen_id, destino_id, allowed_nodes=nodos_relevantes)

    # 3) DP con límite de transbordos (K <= 3).
    rutas_dp: List[RouteResult] = optimize_with_transfers(
        graph=graph,
        origin=origen_id,
        destination=destino_id,
        max_transfers=k,
        time_profile=franja_norm,
    )

    # 4) Ordenamiento con Mergesort propio (estable).
    rutas_ordenadas = mergesort(rutas_dp, key=lambda r: _route_key(r, criterio_norm))

    # Mensaje de resultado.
    if not rutas_ordenadas:
        # Diagnóstico claro.
        if not dijkstra_global.get("reachable"):
            mensaje = (
                "No existe una ruta conectada entre los paraderos seleccionados en el dataset actual."
            )
        else:
            mensaje = (
                f"No se encontró una ruta válida con máximo {k} transbordo(s). "
                "Sugerencia: aumenta K (hasta 3) o prueba otros paraderos."
            )
    else:
        mensaje = f"Se encontraron {len(rutas_ordenadas)} ruta(s) válida(s) con K <= {k}."

    return {
        "ok": len(rutas_ordenadas) > 0,
        "mensaje": mensaje,
        "origen": origen_id,
        "destino": destino_id,
        "franja": franja_norm,
        "max_transbordos": k,
        "criterio": criterio_norm,
        "rutas": [_format_route(r, graph) for r in rutas_ordenadas],
        "resumen": {
            "origen_nombre": (graph.get_stop(origen_id) or {}).get("nombre"),
            "destino_nombre": (graph.get_stop(destino_id) or {}).get("nombre"),
            "origen_sector": origen_sector,
            "destino_sector": destino_sector,
            "sectores_relevantes": sectores_relevantes,
            "total_rutas": len(rutas_ordenadas),
            "dijkstra_global_reachable": bool(dijkstra_global.get("reachable")),
            "dijkstra_global_costo_min": (
                round(float(dijkstra_global["cost"]), 2)
                if dijkstra_global.get("reachable") and dijkstra_global.get("cost") is not None
                else None
            ),
            "dijkstra_acotado_reachable": bool(dijkstra_acotado.get("reachable")),
            "particion_sectorial": partition.summary(),
        },
        "avisos": avisos,
    }
