"""
/api/v1/health/token-stats/ — статистика таблиц JWT-токенов.

Возвращает количество строк в таблицах SimpleJWT token_blacklist,
чтобы операционная команда могла отслеживать рост таблиц между
запусками задачи flush_expired_tokens.

Доступен только администраторам (IsAdminUser).
"""

from __future__ import annotations

from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAdminUser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView


class TokenStatsView(APIView):
    """
    Возвращает количество строк в таблицах JWT-токенов.

    Response shape
    --------------
    ::

        {
          "outstanding_token_count": 1234,
          "blacklisted_token_count": 56,
          "expired_token_count": 78
        }

    ``outstanding_token_count`` — все записи в ``OutstandingToken``.
    ``blacklisted_token_count`` — все записи в ``BlacklistedToken``.
    ``expired_token_count``     — ``OutstandingToken`` с ``expires_at`` в прошлом.
    """

    permission_classes = [IsAdminUser]

    @extend_schema(
        summary="Статистика таблиц JWT-токенов",
        description=(
            "Возвращает количество строк в таблицах SimpleJWT token_blacklist. "
            "Позволяет операционной команде отслеживать рост таблиц между запусками "
            "задачи flush_expired_tokens. Только для администраторов."
        ),
        responses={200: None},
        tags=["health"],
    )
    def get(self, request: Request) -> Response:
        from rest_framework_simplejwt.token_blacklist.models import (
            BlacklistedToken,
            OutstandingToken,
        )

        now = timezone.now()

        outstanding_count = OutstandingToken.objects.count()
        blacklisted_count = BlacklistedToken.objects.count()
        expired_count = OutstandingToken.objects.filter(expires_at__lt=now).count()

        response = Response(
            {
                "outstanding_token_count": outstanding_count,
                "blacklisted_token_count": blacklisted_count,
                "expired_token_count": expired_count,
            }
        )
        response["Cache-Control"] = "no-store"
        return response
