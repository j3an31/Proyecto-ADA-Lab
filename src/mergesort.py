"""Mergesort propio y estable para ordenar rutas candidatas.

Implementación manual (divide y mezcla recursiva), sin usar funciones de
ordenamiento built-in en la lógica.
"""

from __future__ import annotations

from typing import Any, Callable, List, Sequence, TypeVar

T = TypeVar("T")


def mergesort(items: Sequence[T], key: Callable[[T], Any]) -> List[T]:
    """Ordena una secuencia usando Mergesort estable.

    Args:
        items: secuencia de elementos.
        key: función que retorna la clave de comparación.

    Returns:
        Nueva lista ordenada (no modifica la entrada).
    """
    arr: List[T] = list(items)
    if len(arr) <= 1:
        return arr

    mid = len(arr) // 2
    left = mergesort(arr[:mid], key)
    right = mergesort(arr[mid:], key)
    return _merge(left, right, key)


def _merge(left: List[T], right: List[T], key: Callable[[T], Any]) -> List[T]:
    merged: List[T] = []
    i = 0
    j = 0
    while i < len(left) and j < len(right):
        # <= mantiene estabilidad: ante empate, se conserva el de la izquierda.
        if key(left[i]) <= key(right[j]):
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1

    while i < len(left):
        merged.append(left[i])
        i += 1
    while j < len(right):
        merged.append(right[j])
        j += 1
    return merged
