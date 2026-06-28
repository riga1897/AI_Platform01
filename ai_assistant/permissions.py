"""DRF-permissions для ai_assistant."""

from __future__ import annotations

from typing import Any

from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from electronics_network.docs_auth import _is_admin


class IsAdminOrStaff(BasePermission):
    """
    Разрешает доступ только администраторам платформы.

    Использует ту же логику, что и admin-guard ``/api/docs/``:
    ``request.user.is_staff`` / ``is_superuser`` / ``profile.account_type == 'ADMIN'``.
    """

    message = "Доступ разрешён только администраторам."

    def has_permission(self, request: Request, view: Any) -> bool:
        return _is_admin(request.user)
