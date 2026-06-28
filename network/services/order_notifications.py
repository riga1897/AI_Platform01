"""
Сервис email-уведомлений о смене статуса заказа.

send_order_status_email(order) — отправляет письмо покупателю
при каждой смене статуса заказа.  Письмо не отправляется, если:
- у заказа нет привязанного покупателя (buyer=None),
- у покупателя нет email,
- статус не изменился (охраняется на уровне вызывающего кода).

Вызывается из сигнала network/signals.py (post_save на Order)
и напрямую из ShopPayOrderView (чтобы email ушёл синхронно
внутри транзакции on_commit).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from django.conf import settings
from django.core.mail import send_mail

if TYPE_CHECKING:
    from network.models import Order

_logger = logging.getLogger(__name__)


def send_order_status_email(order: Order) -> None:
    """Отправляет покупателю email при смене статуса заказа.

    Безопасен к повторному вызову: письмо отправляется при каждом
    вызове, поэтому вызывающий код должен гарантировать вызов только
    при реальной смене статуса.
    """
    buyer = order.buyer
    if buyer is None:
        return
    email = getattr(buyer, "email", None)
    if not email:
        return

    from_email = getattr(settings, "DEFAULT_FROM_EMAIL", "noreply@example.com")
    subject, message = _compose(order)

    try:
        send_mail(
            subject=subject,
            message=message,
            from_email=from_email,
            recipient_list=[email],
            fail_silently=False,
        )
        _logger.info(
            "Order status email sent to user %s (order #%s, status=%s)",
            buyer.pk,
            order.pk,
            order.status,
        )
    except Exception:
        _logger.exception(
            "Failed to send order status email to user %s (order #%s)",
            buyer.pk,
            order.pk,
        )


_STATUS_SUBJECTS: dict[str, str] = {
    "CONFIRMED": "Заказ #{id} подтверждён — оплата получена",
    "SHIPPED": "Заказ #{id} отправлен",
    "DELIVERED": "Заказ #{id} доставлен",
    "CANCELLED": "Заказ #{id} отменён",
    "PENDING": "Заказ #{id} ожидает оплаты",
}

_STATUS_MESSAGES: dict[str, str] = {
    "CONFIRMED": (
        "Ваш заказ #{id} на сумму {amount} {currency} успешно оплачен и подтверждён.\n\n"
        "Продавец: {seller}\n"
        "Мы готовим ваш заказ к отправке.\n\n"
        "Спасибо за покупку!"
    ),
    "SHIPPED": (
        "Ваш заказ #{id} передан в доставку.\n\n"
        "Продавец: {seller}\n"
        "Сумма: {amount} {currency}\n\n"
        "Ожидайте доставку в ближайшее время."
    ),
    "DELIVERED": (
        "Ваш заказ #{id} успешно доставлен.\n\n"
        "Продавец: {seller}\n"
        "Сумма: {amount} {currency}\n\n"
        "Спасибо, что выбираете нас!"
    ),
    "CANCELLED": (
        "Заказ #{id} на сумму {amount} {currency} был отменён.\n\n"
        "Продавец: {seller}\n\n"
        "Если у вас есть вопросы, обратитесь в службу поддержки."
    ),
}


def _compose(order: Order) -> tuple[str, str]:
    """Формирует тему и тело письма по текущему статусу заказа."""
    order_id = order.pk
    amount = order.total_amount
    currency = order.currency
    seller = order.seller_node.name if order.seller_node_id else "—"

    subject_tpl = _STATUS_SUBJECTS.get(order.status, "Обновление по заказу #{id}")
    message_tpl = _STATUS_MESSAGES.get(
        order.status,
        "Статус вашего заказа #{id} обновлён: {status}.",
    )

    subject = subject_tpl.format(id=order_id)
    message = message_tpl.format(
        id=order_id,
        amount=amount,
        currency=currency,
        seller=seller,
        status=order.get_status_display(),  # type: ignore[attr-defined]
    )
    return subject, message
