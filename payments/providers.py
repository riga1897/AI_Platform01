"""
Абстракция платёжных провайдеров.

PaymentProvider  — Protocol-интерфейс.
SBPMockProvider  — тестовый провайдер СБП (всегда успешный, без реальных денег).

Переключение провайдера: PAYMENT_PROVIDER в env.
Фабрика: ``get_payment_provider()``.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Protocol


@dataclass
class PaymentInitResult:
    """Результат инициализации платежа."""

    attempt_id: str
    qr_url: str
    amount: float
    currency: str
    provider: str
    test_mode: bool = True


@dataclass
class PaymentStatusResult:
    """Текущий статус платежа."""

    attempt_id: str
    status: str
    provider: str
    test_mode: bool = True
    message: str = ""


class PaymentProvider(Protocol):
    """Интерфейс платёжного провайдера."""

    name: str
    test_mode: bool

    def init_payment(
        self,
        *,
        amount: float,
        currency: str,
        order_id: int | None,
        description: str,
    ) -> PaymentInitResult:
        """Инициировать платёж, вернуть QR-URL и attempt_id."""
        ...

    def get_status(self, attempt_id: str) -> PaymentStatusResult:
        """Получить статус платежа."""
        ...


class SBPMockProvider:
    """
    Тестовый провайдер СБП от НСПК.

    Всегда возвращает успешный статус через 5 секунд (симулируется на фронтенде).
    Реальных денег не списывает. Для перехода на боевой режим замените
    этот класс адаптером банка-эквайера и обновите PAYMENT_PROVIDER в env.
    """

    name = "sbp_mock"
    test_mode = True

    _QR_BASE = "https://qr.nspk.ru/test"

    def init_payment(
        self,
        *,
        amount: float,
        currency: str,
        order_id: int | None,
        description: str,
    ) -> PaymentInitResult:
        attempt_id = str(uuid.uuid4())
        qr_url = f"{self._QR_BASE}/{attempt_id}?amount={amount}&cur={currency}"
        return PaymentInitResult(
            attempt_id=attempt_id,
            qr_url=qr_url,
            amount=amount,
            currency=currency,
            provider=self.name,
            test_mode=True,
        )

    def get_status(self, attempt_id: str) -> PaymentStatusResult:
        from payments.models import PaymentAttempt

        try:
            pa = PaymentAttempt.objects.get(attempt_id=attempt_id)
            return PaymentStatusResult(
                attempt_id=attempt_id,
                status=pa.status,
                provider=self.name,
                test_mode=True,
                message="Тестовый режим — реальные средства не списаны"
                if pa.status == PaymentAttempt.Status.COMPLETED
                else "",
            )
        except PaymentAttempt.DoesNotExist:
            return PaymentStatusResult(
                attempt_id=attempt_id,
                status="NOT_FOUND",
                provider=self.name,
                test_mode=True,
            )


def get_payment_provider() -> SBPMockProvider:
    """Фабрика провайдера платежей (PAYMENT_PROVIDER из env)."""
    from electronics_network.config import app_settings

    if app_settings.payment_provider == "sbp_mock":
        return SBPMockProvider()
    raise ValueError(f"Неизвестный PAYMENT_PROVIDER: {app_settings.payment_provider!r}")
