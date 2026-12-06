"""Dijkstra con Min-Heap (goloso) para AQP Move.

Calcula caminos de menor costo con pesos no negativos.
Puede restringirse a un conjunto de nodos permitidos (subgrafo/sector).
"""

from __future__ import annotations

from typing import Dict, Iterable, List, Optional, Set, Tuple

from .graph import Edge, Graph
from .min_heap import MinHeap


Path = List[Edge]


def _reconstruct_path(predecessor_edge: Dict[str, Edge], source: str, target: str) -> Path:
    if target == source:
        return []
    if target not in predecessor_edge:
        return []
    path: Path = []
    cur = target
    guard = 0
    while cur != source:
        edge = predecessor_edge.get(cur)
        if edge is None:
            return []
        path.append(edge)
        cur = edge.origin
        guard += 1
        if guard > 10000:
            # Protección ante ciclos inesperados en reconstrucción.
            return []
    path.reverse()
    return path


def dijkstra_shortest_path(
    graph: Graph,
    source: str,
    target: Optional[str] = None,
    allowed_nodes: Optional[Iterable[str]] = None,
) -> dict:
    """Ejecuta Dijkstra desde `source`.

    Args:
        graph: grafo cargado.
        source: paradero origen.
        target: paradero destino (opcional; si se da, se puede cortar al extraerlo).
        allowed_nodes: conjunto de nodos permitidos (para búsqueda acotada por sector).

    Returns:
        dict con:
            - distances: Dict[str, float]
            - predecessor_edge: Dict[str, Edge]
            - path_to(target): List[Edge] (helper via función aparte)
            - reachable: bool (si target fue pedido)
    """
    if not graph.has_stop(source):
        return {
            "distances": {},
            "predecessor_edge": {},
            "target": target,
            "reachable": False,
            "error": f"Origen inexistente: {source}",
        }
    if target is not None and not graph.has_stop(target):
        return {
            "distances": {},
            "predecessor_edge": {},
            "target": target,
            "reachable": False,
            "error": f"Destino inexistente: {target}",
        }

    allowed: Optional[Set[str]] = set(allowed_nodes) if allowed_nodes is not None else None
    if allowed is not None:
        if source not in allowed:
            return {
                "distances": {},
                "predecessor_edge": {},
                "target": target,
                "reachable": False,
                "error": f"Origen fuera del subgrafo permitido: {source}",
            }
        if target is not None and target not in allowed:
            # Puede no ser alcanzable dentro del subgrafo; se devuelve sin excepción.
            pass

    distances: Dict[str, float] = {source: 0.0}
    predecessor_edge: Dict[str, Edge] = {}
    heap = MinHeap()
    heap.push(0.0, source)
    visited: Set[str] = set()

    while not heap.is_empty():
        cost_u, u = heap.pop()
        if u in visited:
            continue
        # Entrada obsoleta.
        if cost_u != distances.get(u, float("inf")):
            continue
        visited.add(u)

        if target is not None and u == target:
            break

        for edge in graph.get_neighbors(u):
            v = edge.destination
            if allowed is not None and v not in allowed:
                continue
            new_cost = cost_u + edge.weight_min
            if new_cost < distances.get(v, float("inf")):
                distances[v] = new_cost
                predecessor_edge[v] = edge
                heap.push(new_cost, v)

    path: Path = _reconstruct_path(predecessor_edge, source, target) if target is not None else []
    reachable = target is None or (target in distances and (target == source or len(path) > 0))
    # Caso source==target
    if target is not None and source == target:
        reachable = True
        path = []

    return {
        "distances": distances,
        "predecessor_edge": predecessor_edge,
        "source": source,
        "target": target,
        "path": path,
        "reachable": reachable,
        "cost": distances.get(target, float("inf")) if target is not None else None,
    }


def reconstruct_path(predecessor_edge: Dict[str, Edge], source: str, target: str) -> Path:
    """Reconstruye camino desde el mapa de predecesores de Dijkstra."""
    return _reconstruct_path(predecessor_edge, source, target)
