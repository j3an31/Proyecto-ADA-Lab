"""Cola de prioridad mínima (Min-Heap) para AQP Move.

Implementación explícita y legible. Internamente usa heapq, pero expone
una interfaz propia para dejar clara la estructura de datos usada por Dijkstra.
"""

from __future__ import annotations

import heapq
from typing import Any, List, Tuple


class MinHeap:
    """Min-heap genérico.

    Los elementos se almacenan como tuplas (prioridad, contador, item) para:
    - ordenar por prioridad (menor primero),
    - desempatar de forma estable cuando la prioridad es igual,
    - evitar comparaciones directas entre items complejos.
    """

    def __init__(self) -> None:
        self._data: List[Tuple[float, int, Any]] = []
        self._counter = 0

    def push(self, priority: float, item: Any) -> None:
        """Inserta un item con la prioridad dada."""
        heapq.heappush(self._data, (priority, self._counter, item))
        self._counter += 1

    def pop(self) -> Tuple[float, Any]:
        """Extrae el item con menor prioridad.

        Returns:
            (priority, item)

        Raises:
            IndexError: si el heap está vacío.
        """
        priority, _, item = heapq.heappop(self._data)
        return priority, item

    def peek(self) -> Tuple[float, Any]:
        """Retorna el mínimo sin extraerlo."""
        if not self._data:
            raise IndexError("peek from empty MinHeap")
        priority, _, item = self._data[0]
        return priority, item

    def is_empty(self) -> bool:
        """Indica si no hay elementos."""
        return len(self._data) == 0

    def __len__(self) -> int:
        return len(self._data)
