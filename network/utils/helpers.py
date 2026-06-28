"""
Вспомогательные функции для приложения network.

Содержит утилиты, не относящиеся к бизнес-логике.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from django.contrib.auth.models import User


def get_employee_node_ids(user: User) -> list[int] | None:
    """
    Возвращает список допустимых ID узлов для EMPLOYEE-пользователя.

    Используется для scope-фильтрации в ViewSet'ах рабочего места сотрудника:
    - is_staff / ADMIN / B2B / CUSTOMER: нет ограничений → None
    - EMPLOYEE без узла (orphan): нет ограничений → None
    - EMPLOYEE с узлом RETAIL_NETWORK (L1): собственный узел + прямые дочерние
    - EMPLOYEE с узлом INDIVIDUAL_ENTREPRENEUR (L2): только собственный узел
    - EMPLOYEE с узлом FACTORY: нет ограничений → None

    Returns:
        Список int ID узлов (непустой) или None (нет ограничений).
    """
    if getattr(user, "is_staff", False):
        return None

    try:
        profile = user.profile  # type: ignore[union-attr]
    except AttributeError:
        return None

    if profile.account_type != "EMPLOYEE":
        return None

    if not profile.node_id:
        return None

    node = profile.node
    node_type = node.node_type

    if node_type == "INDIVIDUAL_ENTREPRENEUR":
        return [node.pk]

    if node_type == "RETAIL_NETWORK":
        from network.models import NetworkNode  # noqa: PLC0415

        child_ids = list(NetworkNode.objects.filter(supplier_id=node.pk).values_list("id", flat=True))
        return [node.pk, *child_ids]

    return None


def get_node_type_display_name(node_type: str) -> str:
    """
    Возвращает человекочитаемое название типа узла.

    Args:
        node_type: Код типа узла (FACTORY, RETAIL_NETWORK, INDIVIDUAL_ENTREPRENEUR).

    Returns:
        Строка с названием на русском языке.
    """
    type_names: dict[str, str] = {
        "FACTORY": "Завод",
        "RETAIL_NETWORK": "Розничная сеть",
        "INDIVIDUAL_ENTREPRENEUR": "Индивидуальный предприниматель",
    }
    return type_names.get(node_type, node_type)


def format_currency(amount: Any) -> str:
    """
    Форматирует денежную сумму для отображения.

    Args:
        amount: Сумма для форматирования.

    Returns:
        Строка с отформатированной суммой (например, '1 234.56 руб.').
    """
    try:
        value = float(amount)
        formatted = f"{value:,.2f}".replace(",", " ")
        return f"{formatted} руб."
    except (TypeError, ValueError):
        return "0.00 руб."
