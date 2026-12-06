"""Partición sectorial (Divide y Vencerás) para AQP Move.

Divide la red por sectores y expone nodos frontera y enlaces inter-sector,
permitiendo acotar la búsqueda a subgrafos relevantes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Set

from .graph import Edge, Graph


@dataclass
class SectorSubgraph:
    sector_id: str
    stop_ids: Set[str] = field(default_factory=set)
    border_stop_ids: Set[str] = field(default_factory=set)
    internal_edges: List[Edge] = field(default_factory=list)
    outgoing_border_edges: List[Edge] = field(default_factory=list)


class SectorPartition:
    """Partición de paraderos/subgrafos por sector."""

    def __init__(self, graph: Graph) -> None:
        self.graph = graph
        self.sectors: Dict[str, SectorSubgraph] = {}
        self.stop_to_sector: Dict[str, str] = {}
        self._build()

    def _build(self) -> None:
        for stop in self.graph.get_stops():
            sector_id = stop["sector"]
            stop_id = stop["id"]
            self.stop_to_sector[stop_id] = sector_id
            if sector_id not in self.sectors:
                self.sectors[sector_id] = SectorSubgraph(sector_id=sector_id)
            sub = self.sectors[sector_id]
            sub.stop_ids.add(stop_id)
            if stop.get("es_frontera"):
                sub.border_stop_ids.add(stop_id)

        # Clasificar aristas y detectar fronteras por conexión inter-sector.
        for edge in self.graph.edges():
            origin_sector = self.stop_to_sector.get(edge.origin)
            dest_sector = self.stop_to_sector.get(edge.destination)
            if origin_sector is None:
                continue
            sub = self.sectors.setdefault(origin_sector, SectorSubgraph(sector_id=origin_sector))
            if origin_sector == dest_sector:
                sub.internal_edges.append(edge)
            else:
                sub.outgoing_border_edges.append(edge)
                # Si conecta sectores distintos, ambos extremos son frontera funcional.
                sub.border_stop_ids.add(edge.origin)
                if dest_sector in self.sectors:
                    self.sectors[dest_sector].border_stop_ids.add(edge.destination)

    def get_sector(self, sector_id: str) -> SectorSubgraph | None:
        return self.sectors.get(sector_id)

    def get_sector_for_stop(self, stop_id: str) -> str | None:
        return self.stop_to_sector.get(stop_id)

    def get_border_stops(self, sector_id: str | None = None) -> List[str]:
        if sector_id is None:
            borders: Set[str] = set()
            for sub in self.sectors.values():
                borders.update(sub.border_stop_ids)
            return sorted(borders)
        sub = self.sectors.get(sector_id)
        return sorted(sub.border_stop_ids) if sub else []

    def get_relevant_sectors(self, origin_id: str, destination_id: str) -> List[str]:
        """Sectores relevantes para una consulta (origen, destino y vecinos por frontera)."""
        origin_sector = self.get_sector_for_stop(origin_id)
        dest_sector = self.get_sector_for_stop(destination_id)
        relevant: List[str] = []
        for sid in [origin_sector, dest_sector]:
            if sid and sid not in relevant:
                relevant.append(sid)
        # Si son distintos, incluir sectores conectados por fronteras desde origen/destino.
        if origin_sector and dest_sector and origin_sector != dest_sector:
            for sid, sub in self.sectors.items():
                if sid in relevant:
                    continue
                for edge in sub.outgoing_border_edges:
                    if edge.destination in self.sectors.get(dest_sector, SectorSubgraph(dest_sector)).stop_ids or edge.origin in self.sectors.get(origin_sector, SectorSubgraph(origin_sector)).stop_ids:
                        relevant.append(sid)
                        break
        # Fallback: si no se pudo determinar, usar todos.
        if not relevant:
            return sorted(self.sectors.keys())
        # Garantizar determinismo.
        return relevant

    def get_nodes_in_sector(self, sector_id: str) -> List[str]:
        sub = self.sectors.get(sector_id)
        return sorted(sub.stop_ids) if sub else []

    def get_intersector_edges(self) -> List[Edge]:
        edges: List[Edge] = []
        for sub in self.sectors.values():
            edges.extend(sub.outgoing_border_edges)
        return edges

    def summary(self) -> Dict[str, dict]:
        return {
            sid: {
                "stops": len(sub.stop_ids),
                "borders": sorted(sub.border_stop_ids),
                "internal_edges": len(sub.internal_edges),
                "outgoing_edges": len(sub.outgoing_border_edges),
            }
            for sid, sub in sorted(self.sectors.items())
        }
