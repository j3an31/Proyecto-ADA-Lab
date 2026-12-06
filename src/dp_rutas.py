"""Programación Dinámica / búsqueda de menor costo con límite de transbordos.

Resuelve rutas óptimas respetando un máximo de K transbordos (K <= 3).
Se modelan estados por (nodo, linea_actual, transbordos_usados) y se
relajan costos mínimos (tipo Dijkstra sobre grafo de estados, con restricción
de recurso = transbordos), lo que equivale a una DP por capas de transbordos.

Reglas de costo:
- Se suma el tiempo estimado del tramo (según franja ya cargada en el grafo).
- Al iniciar en bus se suma penalización de espera.
- Al cambiar de una línea de bus a otra línea de bus se suma penalización de
  transbordo y cuenta +1 transbordo.
- Caminar no crea transbordo de bus; si se venía en bus y luego se toma otro bus,
  el cambio de bus sí cuenta como transbordo.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

from .graph import Edge, Graph
from .min_heap import MinHeap


@dataclass(frozen=True)
class StateKey:
    node: str
    line: str  # linea actual o "WALK" / "NONE"
    transfers: int


@dataclass
class Prev:
    prev_key: StateKey
    edge: Edge
    transfer_inc: int
    wait_penalty: float
    transfer_penalty: float


@dataclass
class RouteResult:
    total_time_min: float
    transfers: int
    stops: List[str]
    edges: List[Edge]
    steps: List[dict]
    total_walk_min: float
    total_wait_min: float
    total_transfer_penalty_min: float

    def to_dict(self) -> dict:
        return {
            "tiempo_total_min": round(self.total_time_min, 2),
            "transbordos": self.transfers,
            "paradas": self.stops,
            "pasos": self.steps,
            "total_caminata_min": round(self.total_walk_min, 2),
            "total_espera_min": round(self.total_wait_min, 2),
            "total_penalizacion_transbordo_min": round(self.total_transfer_penalty_min, 2),
        }


def _is_bus(edge: Edge) -> bool:
    return edge.edge_type == "bus"


def _edge_line(edge: Edge) -> str:
    return edge.line_id if _is_bus(edge) else "WALK"


def optimize_with_transfers(
    graph: Graph,
    origin: str,
    destination: str,
    max_transfers: int = 2,
    time_profile: Optional[str] = None,
) -> List[RouteResult]:
    """Calcula rutas válidas de menor costo respetando K transbordos.

    Retorna una lista de rutas candidatas (una por estado óptimo alcanzable en
    destino con distinto número de transbordos/línea final), para luego ordenar.
    """
    profile = time_profile or graph.time_profile
    if not graph.has_stop(origin):
        return []
    if not graph.has_stop(destination):
        return []

    # Validación defensiva de K.
    try:
        k_limit = int(max_transfers)
    except Exception:
        k_limit = 2
    if k_limit < 0:
        k_limit = 0
    if k_limit > 3:
        k_limit = 3

    if origin == destination:
        return [
            RouteResult(
                total_time_min=0.0,
                transfers=0,
                stops=[origin],
                edges=[],
                steps=[],
                total_walk_min=0.0,
                total_wait_min=0.0,
                total_transfer_penalty_min=0.0,
            )
        ]

    wait_penalty = graph.get_wait_penalty(profile)
    transfer_penalty = graph.get_transfer_penalty(profile)

    # best_cost[(node,line,transfers)] = min_cost
    best_cost: Dict[StateKey, float] = {}
    prev: Dict[StateKey, Prev] = {}
    heap = MinHeap()

    # Estado inicial: estamos en origen sin línea.
    start_key = StateKey(origin, "NONE", 0)
    best_cost[start_key] = 0.0
    heap.push(0.0, start_key)

    while not heap.is_empty():
        cost, key = heap.pop()
        if cost != best_cost.get(key):
            continue  # entrada obsoleta

        # Si ya llegamos al destino, no expandimos más este estado (cualquier
        # expansión solo aumentaría costo con pesos no negativos).
        if key.node == destination and key.line != "NONE":
            # Permitimos también estado destino en NONE? no ocurre.
            pass

        for edge in graph.get_neighbors(key.node):
            next_node = edge.destination
            edge_is_bus = _is_bus(edge)
            edge_line = _edge_line(edge)

            transfer_inc = 0
            add_transfer_penalty = 0.0
            add_wait = 0.0
            next_line = edge_line

            if key.line == "NONE":
                # Primer movimiento.
                if edge_is_bus:
                    add_wait = wait_penalty
                # no cuenta transbordo
            elif edge_is_bus:
                if key.line == "WALK":
                    # Veníamos caminando y tomamos bus: cuenta como transbordo/abordaje.
                    transfer_inc = 1
                    add_transfer_penalty = transfer_penalty
                elif key.line != edge_line:
                    # Cambio de bus a bus.
                    transfer_inc = 1
                    add_transfer_penalty = transfer_penalty
                else:
                    # Misma línea de bus: no transbordo.
                    transfer_inc = 0
            else:
                # edge es caminata: mantener referencia de línea previa si venía en bus
                # para detectar transbordo al volver a subir. Si ya venía caminando, sigue WALK.
                next_line = "WALK" if key.line == "WALK" else key.line
                transfer_inc = 0

            new_transfers = key.transfers + transfer_inc
            if new_transfers > k_limit:
                continue

            new_cost = cost + edge.travel_time_min + add_wait + add_transfer_penalty
            next_key = StateKey(next_node, next_line, new_transfers)

            old = best_cost.get(next_key)
            if old is None or new_cost < old:
                best_cost[next_key] = new_cost
                prev[next_key] = Prev(
                    prev_key=key,
                    edge=edge,
                    transfer_inc=transfer_inc,
                    wait_penalty=add_wait,
                    transfer_penalty=add_transfer_penalty,
                )
                heap.push(new_cost, next_key)

    # Recolectar estados finales en destino.
    candidates: List[RouteResult] = []
    for state_key, cost in best_cost.items():
        if state_key.node != destination or state_key.line == "NONE":
            continue
        route = _reconstruct_route(state_key, prev, cost)
        if route is not None:
            candidates.append(route)

    # Deduplicar por (paradas, lineas, transbordos, tiempo) para evitar repetidos.
    unique: List[RouteResult] = []
    seen = set()
    for r in candidates:
        sig = (
            tuple(r.stops),
            tuple(step["linea_id"] for step in r.steps),
            r.transfers,
            round(r.total_time_min, 4),
        )
        if sig in seen:
            continue
        seen.add(sig)
        unique.append(r)
    return unique


def _reconstruct_route(final_key: StateKey, prev: Dict[StateKey, Prev], total_cost: float) -> Optional[RouteResult]:
    edges_rev: List[Edge] = []
    transfer_incs: List[int] = []
    wait_total = 0.0
    transfer_penalty_total = 0.0
    cur = final_key
    guard = 0
    while cur.line != "NONE":
        p = prev.get(cur)
        if p is None:
            return None
        edges_rev.append(p.edge)
        transfer_incs.append(p.transfer_inc)
        wait_total += p.wait_penalty
        transfer_penalty_total += p.transfer_penalty
        cur = p.prev_key
        guard += 1
        if guard > 10000:
            return None
    edges_rev.reverse()
    transfer_incs.reverse()

    stops = [cur.node] + [e.destination for e in edges_rev] if edges_rev else [final_key.node]
    steps: List[dict] = []
    walk_total = 0.0
    for edge, t_inc in zip(edges_rev, transfer_incs):
        is_transfer = t_inc > 0
        step = {
            "origen": edge.origin,
            "destino": edge.destination,
            "linea_id": edge.line_id,
            "tipo": edge.edge_type,
            "tiempo_min": round(edge.travel_time_min, 2),
            "distancia_km": round(edge.distance_km, 3),
            "es_transbordo": is_transfer,
        }
        steps.append(step)
        if edge.edge_type == "caminata":
            walk_total += edge.travel_time_min

    return RouteResult(
        total_time_min=total_cost,
        transfers=sum(transfer_incs),
        stops=stops,
        edges=edges_rev,
        steps=steps,
        total_walk_min=walk_total,
        total_wait_min=wait_total,
        total_transfer_penalty_min=transfer_penalty_total,
    )
