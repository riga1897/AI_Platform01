"""
Сервис для работы с иерархией сети.

Отвечает за расчёт уровня иерархии узла
на основе цепочки поставщиков.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from network.models import NetworkNode


def build_supplier_chain(node: NetworkNode | None) -> list[dict[str, Any]]:
    """
    Возвращает упорядоченную цепочку предков-поставщиков узла.

    Цепочка идёт от корня (завода) к непосредственному поставщику узла,
    сам узел в результат не включается. Для оптимизации без N+1
    используйте ``select_related("supplier__supplier__supplier")``
    при загрузке узла.

    Args:
        node: Узел сети либо ``None``.

    Returns:
        Список словарей ``{id, name, node_type, hierarchy_level}``,
        в порядке от верхнего поставщика к самому близкому.
    """
    if node is None:
        return []

    chain: list[dict[str, Any]] = []
    visited: set[int] = set()
    current = node.supplier
    while current is not None:
        if current.pk in visited:
            break
        visited.add(current.pk)
        chain.append(
            {
                "id": current.pk,
                "name": current.name,
                "node_type": current.node_type,
                "hierarchy_level": current.hierarchy_level,
            }
        )
        current = current.supplier
    chain.reverse()
    return chain


def calculate_hierarchy_level(node: NetworkNode) -> int:
    """
    Рассчитывает уровень иерархии узла сети.

    Уровень определяется количеством звеньев
    в цепочке поставщиков до корневого узла (завода).

    Args:
        node: Узел сети, для которого рассчитывается уровень.

    Returns:
        Целое число — уровень иерархии (0 для завода).
    """
    level: int = 0
    current: NetworkNode | None = node.supplier
    visited: set[int] = set()

    while current is not None:
        if current.pk in visited:
            break
        visited.add(current.pk)
        level += 1
        current = current.supplier

    return level
