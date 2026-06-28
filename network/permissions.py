"""
Классы прав доступа для API приложения network.

Ролевая модель:
- IsActiveEmployee: сотрудники и администраторы (is_staff=True ИЛИ profile.EMPLOYEE/ADMIN).
  Это дефолтный guard для внутренних ресурсов компании (/api/v1/network-nodes/, /api/v1/products/ и т.д.).
  Самостоятельно зарегистрированные пользователи (CUSTOMER/B2B) не проходят эту проверку.
- IsCustomer: розничный покупатель (account_type=CUSTOMER)
- IsB2BBuyer: оптовый покупатель (account_type=B2B)
- IsNodeStaff: сотрудник или администратор узла сети (account_type=EMPLOYEE|ADMIN)
- IsEmployeeOrB2B: сотрудники/администраторы ИЛИ B2B-клиенты.
- Requires2FA: B2B и EMPLOYEE обязаны иметь two_factor_enabled=True.
- IsOrgMemberWithActiveOrg: пользователь привязан к активной организации (B2B/EMPLOYEE/ADMIN).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from rest_framework.permissions import BasePermission

if TYPE_CHECKING:
    from rest_framework.request import Request


class IsActiveEmployee(BasePermission):
    """
    Разрешает доступ только сотрудникам и администраторам сети.

    Пропускает пользователя если:
    - Он аутентифицирован и активен, И
    - Имеет флаг is_staff=True (Django-администратор), ИЛИ
    - Имеет UserProfile с account_type=EMPLOYEE или account_type=ADMIN.

    Самостоятельно зарегистрированные пользователи (account_type=CUSTOMER/B2B,
    is_staff=False) НЕ получают доступ к внутренним ресурсам компании.
    """

    message: str = "Доступ разрешён только активным сотрудникам."

    def has_permission(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False

        if request.user.is_staff:
            return True

        try:
            profile = request.user.profile
            return profile.account_type in ("EMPLOYEE", "ADMIN")
        except AttributeError:
            return False


class IsCustomer(BasePermission):
    """
    Разрешает доступ розничным покупателям (account_type=CUSTOMER).

    Требует наличия профиля UserProfile с типом CUSTOMER.
    """

    message: str = "Доступ разрешён только покупателям."

    def has_permission(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False
        try:
            return request.user.profile.account_type == "CUSTOMER"
        except AttributeError:
            return False


class IsB2BBuyer(BasePermission):
    """
    Разрешает доступ оптовым покупателям (account_type=B2B).

    Требует наличия профиля UserProfile с типом B2B.
    """

    message: str = "Доступ разрешён только B2B-клиентам."

    def has_permission(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False
        try:
            return request.user.profile.account_type == "B2B"
        except AttributeError:
            return False


class IsNodeStaff(BasePermission):
    """
    Разрешает доступ сотрудникам и администраторам узлов сети (account_type=EMPLOYEE|ADMIN).

    Требует наличия профиля UserProfile с типом EMPLOYEE или ADMIN.
    """

    message: str = "Доступ разрешён только сотрудникам узлов сети."

    def has_permission(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False
        try:
            return request.user.profile.account_type in ("EMPLOYEE", "ADMIN")
        except AttributeError:
            return False


class IsEmployeeOrB2B(BasePermission):
    """
    Разрешает доступ сотрудникам, администраторам ИЛИ B2B-клиентам.

    Используется для ресурсов, доступных и сотрудникам, и B2B-покупателям (например, /api/v1/organizations/).
    CUSTOMER блокируется (403).
    """

    message: str = "Доступ разрешён только сотрудникам и B2B-клиентам."

    def has_permission(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False
        if request.user.is_staff:
            return True
        try:
            return request.user.profile.account_type in ("EMPLOYEE", "ADMIN", "B2B")
        except AttributeError:
            return False


class Requires2FA(BasePermission):
    """
    Требует активированную 2FA для B2B-клиентов и сотрудников.

    CUSTOMER и ADMIN без 2FA — пропускает (2FA опциональна для них).
    B2B / EMPLOYEE с two_factor_enabled=False — блокирует (403) со ссылкой на /auth/2fa/setup/.
    """

    message: str = (
        "2FA обязательна для B2B-аккаунтов и сотрудников. Настройте двухфакторную аутентификацию: POST /auth/2fa/setup/"
    )

    _ROLES_REQUIRING_2FA = ("B2B", "EMPLOYEE")

    def has_permission(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False
        try:
            profile = request.user.profile
            if profile.account_type in self._ROLES_REQUIRING_2FA:
                return profile.two_factor_enabled
            return True
        except AttributeError:
            return True


class IsOrgMemberWithActiveOrg(BasePermission):
    """
    Разрешает доступ пользователям, привязанным к активной организации.

    Применяется для ресурсов с «расширенным» корпоративным доступом:
    B2B/EMPLOYEE/ADMIN + organization.is_active=True.
    CUSTOMER без организации — блокируется.
    is_staff — пропускается без проверки организации.
    """

    message: str = "Корпоративный доступ недоступен: организация не активна или пользователь не привязан к организации."

    def has_permission(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False
        if request.user.is_staff:
            return True
        try:
            profile = request.user.profile
            if profile.account_type not in ("B2B", "EMPLOYEE", "ADMIN"):
                return False
            org = profile.organization
            return org is not None and org.is_active
        except AttributeError:
            return False


class IsAuthenticatedOrgActive(BasePermission):
    """
    Guard для AI-эндпоинтов: разрешает доступ всем аутентифицированным пользователям.

    Логика:
    - CUSTOMER (без организации) → разрешён (индивидуальный доступ к AI)
    - EMPLOYEE / ADMIN / is_staff → разрешён
    - B2B → разрешён (в AI Shop B2B-клиент действует как частный покупатель,
      статус организации не проверяется)

    B2B-портал (оптовые заказы, поставки) использует отдельные permission-классы.
    """

    message: str = "Доступ к AI-эндпоинтам разрешён только аутентифицированным пользователям."

    def has_permission(self, request: Request, view: Any) -> bool:
        if not (request.user and request.user.is_authenticated and request.user.is_active):
            return False
        if request.user.is_staff:
            return True
        try:
            profile = request.user.profile
        except AttributeError:
            return True

        if profile.account_type in ("CUSTOMER", "EMPLOYEE", "ADMIN"):
            return True

        if profile.account_type == "B2B":
            return True

        return True
