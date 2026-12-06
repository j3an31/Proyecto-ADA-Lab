"""Estructuras de grafo dirigido y ponderado para AQP Move.

Carga el dataset JSON y construye listas de adyacencia. El costo de cada tramo
se calcula según la franja horaria (tiempo estimado). Las penalizaciones por
transbordo/espera se exponen desde la configuración para que Dijkstra/DP las
apliquen según el contexto (cambio de línea, inicio de viaje).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Iterable, List, Optional


VALID_TIME_PROFILES = {"hora_valle", "hora_punta"}


@dataclass(frozen=True)
class Edge:
    """Arista dirigida en la lista de adyacencia."""

    origin: str
    destination: str
    line_id: str
    edge_type: str  # "bus" | "caminata"
    travel_time_min: float  # tiempo estimado del tramo según franja
    distance_km: float
    sector_origin: Optional[str] = None
    sector_destination: Optional[str] = None

    @property
    def weight_min(self) -> float:
        """Peso base para caminos (tiempo de viaje)."""
        return self.travel_time_min


class Graph:
    """Grafo dirigido con listas de adyacencia."""

    def __init__(self) -> None:
        self.adjacency: Dict[str, List[Edge]] = {}
        self.stops: Dict[str, dict] = {}
        self.lines: Dict[str, dict] = {}
        self.sectors: Dict[str, dict] = {}
        self.config: dict = {}
        self.meta: dict = {}
        self.time_profile: str = "hora_valle"

    @classmethod
    def from_json(cls, path: str | Path, time_profile: str = "hora_valle") -> "Graph":
        graph = cls()
        graph.load_from_json(path, time_profile=time_profile)
        return graph

    def load_from_json(self, path: str | Path, time_profile: str = "hora_valle") -> None:
        """Carga el dataset JSON y construye la lista de adyacencia."""
        if time_profile not in VALID_TIME_PROFILES:
            raise ValueError(f"Franja horaria inválida: {time_profile}")

        data = json.loads(Path(path).read_text(encoding="utf-8"))
        self.meta = data.get("meta", {})
        self.config = data.get("configuracion", {})
        self.stops = {p["id"]: p for p in data.get("paraderos", [])}
        self.lines = {l["id"]: l for l in data.get("lineas", [])}
        self.sectors = {s["id"]: s for s in data.get("sectores", [])}
        self.time_profile = time_profile

        self._validate_references(data)
        self.adjacency = {stop_id: [] for stop_id in self.stops}
        self._build_adjacency(data.get("tramos", []), time_profile=time_profile)

    def _validate_references(self, data: dict) -> None:
        stop_ids = set(self.stops)
        line_ids = set(self.lines) | {"CAMINATA"}

        for sector in data.get("sectores", []):
            for stop_id in sector.get("nodos_frontera", []):
                if stop_id not in stop_ids:
                    raise ValueError(f"Nodo frontera inexistente en sector {sector.get('id')}: {stop_id}")

        for line in data.get("lineas", []):
            for stop_id in line.get("paraderos", []):
                if stop_id not in stop_ids:
                    raise ValueError(f"Paradero inexistente en línea {line.get('id')}: {stop_id}")

        for tramo in data.get("tramos", []):
            if tramo["origen"] not in stop_ids or tramo["destino"] not in stop_ids:
                raise ValueError(f"Tramo con paradero inexistente: {tramo}")
            if tramo.get("linea_id") not in line_ids:
                raise ValueError(f"Tramo con linea_id inexistente: {tramo}")
            if tramo.get("tipo") not in {"bus", "caminata"}:
                raise ValueError(f"Tipo de tramo inválido: {tramo}")
            if tramo.get("tiempo_valle_min", 0) < 0 or tramo.get("tiempo_punta_min", 0) < 0:
                raise ValueError(f"Tiempo negativo en tramo: {tramo}")

    def _build_adjacency(self, tramos: List[dict], time_profile: str) -> None:
        time_key = "tiempo_valle_min" if time_profile == "hora_valle" else "tiempo_punta_min"
        for tramo in tramos:
            origin = tramo["origen"]
            destination = tramo["destino"]
            edge = Edge(
                origin=origin,
                destination=destination,
                line_id=tramo.get("linea_id", ""),
                edge_type=tramo["tipo"],
                travel_time_min=float(tramo[time_key]),
                distance_km=float(tramo.get("distancia_km", 0.0)),
                sector_origin=self.get_sector_for_stop(origin),
                sector_destination=self.get_sector_for_stop(destination),
            )
            self.adjacency.setdefault(origin, []).append(edge)

    # --- Consultas ---
    def get_stop(self, stop_id: str) -> Optional[dict]:
        return self.stops.get(stop_id)

    def has_stop(self, stop_id: str) -> bool:
        return stop_id in self.stops

    def get_neighbors(self, stop_id: str) -> List[Edge]:
        """Retorna aristas salientes desde un paradero."""
        return list(self.adjacency.get(stop_id, []))

    def get_stops(self) -> List[dict]:
        return list(self.stops.values())

    def get_stop_ids(self) -> List[str]:
        return list(self.stops.keys())

    def get_sector_for_stop(self, stop_id: str) -> Optional[str]:
        stop = self.stops.get(stop_id)
        return stop.get("sector") if stop else None

    def get_sectors(self) -> Dict[str, dict]:
        return dict(self.sectors)

    def get_sector_stop_ids(self, sector_id: str) -> List[str]:
        return [sid for sid, stop in self.stops.items() if stop.get("sector") == sector_id]

    def get_border_stop_ids(self, sector_id: Optional[str] = None) -> List[str]:
        """Nodos frontera. Si se pasa sector, filtra por ese sector."""
        result: List[str] = []
        for stop_id, stop in self.stops.items():
            if not stop.get("es_frontera"):
                continue
            if sector_id is None or stop.get("sector") == sector_id:
                result.append(stop_id)
        return result

    def get_transfer_penalty(self, time_profile: Optional[str] = None) -> float:
        profile = time_profile or self.time_profile
        franjas = self.config.get("franjas_horarias", {})
        profile_cfg = franjas.get(profile, {})
        return float(profile_cfg.get("penalizacion_transbordo_min", 0.0))

    def get_wait_penalty(self, time_profile: Optional[str] = None) -> float:
        profile = time_profile or self.time_profile
        franjas = self.config.get("franjas_horarias", {})
        profile_cfg = franjas.get(profile, {})
        return float(profile_cfg.get("penalizacion_espera_min", 0.0))

    def get_max_transfers_allowed(self) -> int:
        return int(self.config.get("transbordos", {}).get("maximo_permitido", 3))

    def get_default_max_transfers(self) -> int:
        return int(self.config.get("transbordos", {}).get("valor_por_defecto", 2))

    def edges(self) -> Iterable[Edge]:
        for edges in self.adjacency.values():
            for edge in edges:
                yield edge
