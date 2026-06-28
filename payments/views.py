"""
Платёжные эндпоинты (СБП тестовый режим).

POST /api/v1/payments/sbp/init/         — инициировать платёж СБП
POST /api/v1/payments/sbp/{id}/confirm/ — подтвердить оплату (имитация банка)
GET  /api/v1/payments/sbp/{id}/status/  — текущий статус попытки
"""

from __future__ import annotations

import logging
import uuid

from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from payments.models import PaymentAttempt
from payments.providers import get_payment_provider

_logger = logging.getLogger(__name__)


class SBPInitRequestSerializer(serializers.Serializer):
    order_id = serializers.IntegerField(required=False, allow_null=True)
    amount = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=0)
    currency = serializers.CharField(max_length=3, default="RUB")
    description = serializers.CharField(max_length=255, default="Оплата заказа TradeIQ")


class SBPInitResponseSerializer(serializers.Serializer):
    attempt_id = serializers.CharField()
    qr_url = serializers.CharField()
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)
    currency = serializers.CharField()
    provider = serializers.CharField()
    test_mode = serializers.BooleanField()


class SBPStatusResponseSerializer(serializers.Serializer):
    attempt_id = serializers.CharField()
    status = serializers.CharField()
    provider = serializers.CharField()
    test_mode = serializers.BooleanField()
    message = serializers.CharField()
    test_banner = serializers.CharField()


def _transition_order_on_payment(order_id: int | None) -> None:
    """Переводим связанный заказ в статус CONFIRMED при успешном тестовом платеже."""
    if not order_id:
        return
    try:
        from network.models import Order
        Order.objects.filter(
            pk=order_id,
            status=Order.Status.PENDING,
        ).update(status=Order.Status.CONFIRMED)
    except Exception:
        _logger.exception("Failed to transition order %s to CONFIRMED", order_id)


def _check_attempt_access(pa: PaymentAttempt, request: Request) -> bool:
    """True если пользователь имеет доступ к этой попытке оплаты."""
    if request.user.is_staff:
        return True
    if pa.user_id is None:
        # Legacy attempt without user — allow (graceful backward compat)
        return True
    return pa.user_id == request.user.pk


class SBPInitView(APIView):
    """
    POST /api/v1/payments/sbp/init/

    Инициирует платёж СБП в тестовом режиме.
    Возвращает attempt_id и QR-ссылку для отображения клиенту.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Инициировать СБП-платёж (тест)",
        request=SBPInitRequestSerializer,
        responses={status.HTTP_201_CREATED: SBPInitResponseSerializer},
    )
    def post(self, request: Request) -> Response:
        ser = SBPInitRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        d = ser.validated_data

        order_id = d.get("order_id")
        effective_amount = d["amount"]
        effective_currency = d["currency"]

        if order_id is not None:
            from network.models import Order as _Order
            try:
                _order = _Order.objects.get(pk=order_id, buyer=request.user)
            except _Order.DoesNotExist:
                return Response(
                    {"detail": "Заказ не найден или не принадлежит вам."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            # Derive amount/currency from order — ignore client-supplied values
            effective_amount = _order.total_amount
            effective_currency = getattr(_order, "currency", effective_currency) or effective_currency

        provider = get_payment_provider()
        result = provider.init_payment(
            amount=float(effective_amount),
            currency=effective_currency,
            order_id=order_id,
            description=d.get("description", "Оплата заказа"),
        )

        PaymentAttempt.objects.create(
            attempt_id=uuid.UUID(result.attempt_id),
            user=request.user,
            order_id=order_id,
            provider=result.provider,
            status=PaymentAttempt.Status.PENDING,
            amount=effective_amount,
            currency=effective_currency,
            test_mode=result.test_mode,
            qr_url=result.qr_url,
        )

        return Response(
            {
                "attempt_id": result.attempt_id,
                "qr_url": result.qr_url,
                "amount": str(effective_amount),
                "currency": effective_currency,
                "provider": result.provider,
                "test_mode": result.test_mode,
            },
            status=status.HTTP_201_CREATED,
        )


class SBPConfirmView(APIView):
    """
    POST /api/v1/payments/sbp/{attempt_id}/confirm/

    Имитирует подтверждение оплаты банком (тестовый режим).
    В production этот эндпоинт заменяется webhook от банка-эквайера.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Подтвердить СБП-платёж (тест — имитация банка)",
        request=None,
        responses={status.HTTP_200_OK: SBPStatusResponseSerializer},
    )
    def post(self, request: Request, attempt_id: str) -> Response:
        try:
            pa = PaymentAttempt.objects.get(attempt_id=attempt_id)
        except PaymentAttempt.DoesNotExist:
            return Response({"detail": "Попытка оплаты не найдена."}, status=status.HTTP_404_NOT_FOUND)
        except Exception:
            _logger.exception("Unexpected error fetching PaymentAttempt %s", attempt_id)
            return Response({"detail": "Внутренняя ошибка сервера."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        if not _check_attempt_access(pa, request):
            return Response({"detail": "Нет доступа."}, status=status.HTTP_403_FORBIDDEN)

        if pa.status == PaymentAttempt.Status.PENDING:
            # Enforce amount integrity: verify attempt amount matches order total_amount
            if pa.order_id is not None:
                try:
                    from network.models import Order as _Order
                    _order = _Order.objects.get(pk=pa.order_id)
                    if _order.total_amount != pa.amount:
                        _logger.warning(
                            "Amount mismatch for attempt %s: attempt=%s order=%s",
                            attempt_id, pa.amount, _order.total_amount,
                        )
                        return Response(
                            {"detail": "Сумма платежа не соответствует сумме заказа."},
                            status=status.HTTP_400_BAD_REQUEST,
                        )
                except _Order.DoesNotExist:
                    _logger.warning("Order %s not found during confirm for attempt %s", pa.order_id, attempt_id)

            pa.status = PaymentAttempt.Status.COMPLETED
            pa.save(update_fields=["status", "updated_at"])
            # Transition linked order to CONFIRMED
            _transition_order_on_payment(pa.order_id)

        return Response(
            {
                "attempt_id": str(pa.attempt_id),
                "status": pa.status,
                "provider": pa.provider,
                "test_mode": pa.test_mode,
                "message": "Оплата подтверждена (тестовый режим)",
                "test_banner": "Тестовый режим — реальные средства не списаны",
            }
        )


class SBPStatusView(APIView):
    """
    GET /api/v1/payments/sbp/{attempt_id}/status/

    Возвращает текущий статус попытки оплаты.
    """

    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Статус СБП-платежа",
        responses={
            status.HTTP_200_OK: SBPStatusResponseSerializer,
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Попытка не найдена."),
        },
    )
    def get(self, request: Request, attempt_id: str) -> Response:
        try:
            pa = PaymentAttempt.objects.get(attempt_id=attempt_id)
        except PaymentAttempt.DoesNotExist:
            return Response({"detail": "Попытка оплаты не найдена."}, status=status.HTTP_404_NOT_FOUND)
        except Exception:
            _logger.exception("Unexpected error fetching PaymentAttempt %s", attempt_id)
            return Response({"detail": "Внутренняя ошибка сервера."}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

        if not _check_attempt_access(pa, request):
            return Response({"detail": "Нет доступа."}, status=status.HTTP_403_FORBIDDEN)

        banner = ""
        if pa.status == PaymentAttempt.Status.COMPLETED:
            banner = "Тестовый режим — реальные средства не списаны"

        return Response(
            {
                "attempt_id": str(pa.attempt_id),
                "status": pa.status,
                "provider": pa.provider,
                "test_mode": pa.test_mode,
                "message": pa.get_status_display(),
                "test_banner": banner,
            }
        )
