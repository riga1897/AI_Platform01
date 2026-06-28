"""
Уведомления B2B-клиентов об изменении ценового тира.

notify_b2b_tier_change(org, old_tier, new_tier):
    Отправляет email всем активным B2B-участникам организации при смене тира.
    Использует стандартный Django email backend (SMTP в prod, console в dev).
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

from django.conf import settings
from django.core.mail import send_mail

if TYPE_CHECKING:
    from network.models import Organization

_logger = logging.getLogger(__name__)


def notify_b2b_tier_change(org: "Organization", old_tier: str, new_tier: str) -> int:
    """Уведомляет всех активных B2B-участников организации о смене ценового тира.

    Письмо содержит:
    - Название организации
    - Старый тир
    - Новый тир
    - Новый процент скидки
    - Ссылку на B2B-каталог

    Ошибки отправки логируются, но не прерывают работу (API-ответ не страдает).

    Args:
        org: Организация, чей тир изменился.
        old_tier: Предыдущее значение price_tier.
        new_tier: Новое значение price_tier.

    Returns:
        Количество успешно отправленных писем.
    """
    from network.models import UserProfile  # noqa: PLC0415
    from network.services.b2b_pricing import _TIER_DISCOUNTS  # noqa: PLC0415

    members = list(
        UserProfile.objects.filter(
            organization=org,
            account_type=UserProfile.AccountType.B2B,
            user__is_active=True,
        ).select_related("user")
    )
    if not members:
        return 0

    from_email = settings.DEFAULT_FROM_EMAIL or "noreply@example.com"
    site_url = getattr(settings, "SITE_URL", "").rstrip("/")
    catalog_url = f"{site_url}/b2b"

    discount_pct = int(_TIER_DISCOUNTS.get(new_tier, 0) * 100)

    old_tier_display = _tier_display(old_tier)
    new_tier_display = _tier_display(new_tier)

    subject = f"Изменение ценового тира: {old_tier_display} → {new_tier_display}"

    sent = 0
    for profile in members:
        user = profile.user
        email = user.email
        if not email:
            continue

        greeting = f"Здравствуйте{', ' + user.first_name if user.first_name else ''}!"
        message = (
            f"{greeting}\n\n"
            f"Сообщаем, что ценовой тир вашей организации «{org.name}» был изменён.\n\n"
            f"  Предыдущий тир: {old_tier_display}\n"
            f"  Новый тир:      {new_tier_display}\n"
            f"  Скидка:         {discount_pct}%\n\n"
            f"Новые цены уже доступны в B2B-каталоге:\n"
            f"  {catalog_url}\n\n"
            f"Если у вас есть вопросы, обратитесь к вашему менеджеру.\n\n"
            f"С уважением,\nКоманда платформы"
        )

        try:
            send_mail(
                subject=subject,
                message=message,
                from_email=from_email,
                recipient_list=[email],
                fail_silently=False,
            )
            sent += 1
            _logger.info(
                "B2B tier change notification sent to user %s (org %s): %s → %s",
                user.pk,
                org.pk,
                old_tier,
                new_tier,
            )
        except Exception:
            _logger.exception(
                "Failed to send tier change notification to user %s (org %s)",
                user.pk,
                org.pk,
            )

    return sent


def _tier_display(tier: str) -> str:
    """Возвращает читаемое название тира."""
    _LABELS = {
        "RETAIL": "Розничный",
        "BRONZE": "Бронза (−5%)",
        "SILVER": "Серебро (−10%)",
        "GOLD": "Золото (−15%)",
    }
    return _LABELS.get(tier, tier)
