"""
Сервис уведомлений о появлении товаров из вишлиста.

notify_wishlist_users_for_product(product):
    Находит пользователей с product в вишлисте (status=WANT),
    у которых включено notify_wishlist_available и дано GDPR-согласие.
    Отправляет каждому email (не чаще раза в 24 часа).
    Дедупликация по пользователю: один email на пользователя,
    даже если product встречается в нескольких позициях вишлиста.

notify_wishlist_users_price_drop(product, old_price, drop_pct):
    Находит пользователей с product в вишлисте (status=WANT),
    у которых включено notify_wishlist_price_drop и дано GDPR-согласие.
    Отправляет email со старой ценой, новой ценой и ссылкой на товар.
    Срабатывает только если снижение >= PRICE_DROP_THRESHOLD_PCT (10%).
    Дедупликация по пользователю, кулдаун 24 часа.
"""

from __future__ import annotations

import logging
from datetime import timedelta
from decimal import Decimal
from typing import TYPE_CHECKING

from django.conf import settings
from django.core.mail import send_mail
from django.utils import timezone

if TYPE_CHECKING:
    from network.models import Product

_logger = logging.getLogger(__name__)

_NOTIFY_COOLDOWN_HOURS = 24
PRICE_DROP_THRESHOLD_PCT: float = 10.0


def notify_wishlist_users_for_product(product: Product) -> None:
    """Отправляет email пользователям, у которых product есть в вишлисте.

    Условия отправки (на позицию WishlistItem):
    - status == WANT
    - UserProfile.notify_wishlist_available == True
    - UserProfile.consent_date is not None (GDPR)
    - last_notified_at is None ИЛИ старше 24 часов

    Дедупликация: одно письмо на пользователя независимо от числа совпадающих
    позиций в вишлисте (выбирается первый подходящий item для обновления
    last_notified_at, остальные также обновляются).

    После успешной отправки обновляет last_notified_at для всех уведомлённых позиций.
    """
    from network.models import WishlistItem  # noqa: PLC0415

    cutoff = timezone.now() - timedelta(hours=_NOTIFY_COOLDOWN_HOURS)

    base_qs = WishlistItem.objects.filter(
        product=product,
        status=WishlistItem.Status.WANT,
        wishlist__user__profile__notify_wishlist_available=True,
        wishlist__user__profile__consent_date__isnull=False,
    )
    eligible_items = list(
        (base_qs.filter(last_notified_at__isnull=True) | base_qs.filter(last_notified_at__lt=cutoff)).select_related(
            "wishlist__user"
        )
    )

    if not eligible_items:
        return

    from_email = settings.DEFAULT_FROM_EMAIL or "noreply@example.com"
    site_url = getattr(settings, "SITE_URL", "").rstrip("/")
    product_url = f"{site_url}/shop/products/{product.pk}"

    subject = f"Товар «{product.name}» снова в наличии!"
    now = timezone.now()

    # Дедупликация по пользователю: группируем все подходящие items по user_id
    # и отправляем только одно письмо на пользователя.
    user_to_items: dict[int, list[WishlistItem]] = {}
    for item in eligible_items:
        uid = item.wishlist.user_id
        user_to_items.setdefault(uid, []).append(item)

    notified_pks: list[int] = []
    for uid, items in user_to_items.items():
        user = items[0].wishlist.user
        email = user.email
        if not email:
            continue

        price_str = f"{product.price:,.2f}".replace(",", " ")
        message = (
            f"Здравствуйте{', ' + user.first_name if user.first_name else ''}!\n\n"
            f"Товар из вашего вишлиста снова появился в наличии:\n\n"
            f"  {product.name}\n"
            f"  Цена: {price_str} ₽\n"
            f"  Посмотреть: {product_url}\n\n"
            f"Если вы больше не хотите получать такие уведомления, "
            f"отключите их в настройках профиля на странице вишлиста.\n\n"
            f"С уважением,\nКоманда магазина"
        )

        try:
            send_mail(
                subject=subject,
                message=message,
                from_email=from_email,
                recipient_list=[email],
                fail_silently=False,
            )
            notified_pks.extend(item.pk for item in items)
            _logger.info(
                "Wishlist availability notification sent to user %s for product %s",
                uid,
                product.pk,
            )
        except Exception:
            _logger.exception(
                "Failed to send wishlist notification to user %s for product %s",
                uid,
                product.pk,
            )

    if notified_pks:
        WishlistItem.objects.filter(pk__in=notified_pks).update(last_notified_at=now)


def notify_wishlist_users_price_drop(
    product: Product,
    old_price: Decimal,
    drop_pct: float,
) -> None:
    """Отправляет email пользователям при значительном снижении цены на товар из вишлиста.

    Условия отправки:
    - drop_pct >= PRICE_DROP_THRESHOLD_PCT (10%)
    - WishlistItem.status == WANT
    - UserProfile.notify_wishlist_price_drop == True
    - UserProfile.consent_date is not None (GDPR)
    - price_drop_notified_at is None ИЛИ старше 24 часов

    Email содержит: старую цену, новую цену, процент снижения, ссылку на товар.
    Дедупликация: одно письмо на пользователя.
    """
    if drop_pct < PRICE_DROP_THRESHOLD_PCT:
        return

    from network.models import WishlistItem  # noqa: PLC0415

    cutoff = timezone.now() - timedelta(hours=_NOTIFY_COOLDOWN_HOURS)

    base_qs = WishlistItem.objects.filter(
        product=product,
        status=WishlistItem.Status.WANT,
        wishlist__user__profile__notify_wishlist_price_drop=True,
        wishlist__user__profile__consent_date__isnull=False,
    )
    eligible_items = list(
        (
            base_qs.filter(price_drop_notified_at__isnull=True) | base_qs.filter(price_drop_notified_at__lt=cutoff)
        ).select_related("wishlist__user")
    )

    if not eligible_items:
        return

    from_email = settings.DEFAULT_FROM_EMAIL or "noreply@example.com"
    site_url = getattr(settings, "SITE_URL", "").rstrip("/")
    product_url = f"{site_url}/shop/products/{product.pk}"

    old_price_str = f"{old_price:,.2f}".replace(",", " ")
    new_price_str = f"{product.price:,.2f}".replace(",", " ")
    drop_pct_str = f"{drop_pct:.0f}"

    subject = f"Цена на «{product.name}» снизилась на {drop_pct_str}%!"
    now = timezone.now()

    user_to_items: dict[int, list[WishlistItem]] = {}
    for item in eligible_items:
        uid = item.wishlist.user_id
        user_to_items.setdefault(uid, []).append(item)

    notified_pks: list[int] = []
    for uid, items in user_to_items.items():
        user = items[0].wishlist.user
        email = user.email
        if not email:
            continue

        message = (
            f"Здравствуйте{', ' + user.first_name if user.first_name else ''}!\n\n"
            f"Цена на товар из вашего вишлиста снизилась на {drop_pct_str}%:\n\n"
            f"  {product.name}\n"
            f"  Старая цена: {old_price_str} ₽\n"
            f"  Новая цена:  {new_price_str} ₽\n"
            f"  Посмотреть: {product_url}\n\n"
            f"Если вы больше не хотите получать такие уведомления, "
            f"отключите их в настройках профиля на странице вишлиста.\n\n"
            f"С уважением,\nКоманда магазина"
        )

        try:
            send_mail(
                subject=subject,
                message=message,
                from_email=from_email,
                recipient_list=[email],
                fail_silently=False,
            )
            notified_pks.extend(item.pk for item in items)
            _logger.info(
                "Wishlist price-drop notification sent to user %s for product %s (drop=%.1f%%)",
                uid,
                product.pk,
                drop_pct,
            )
        except Exception:
            _logger.exception(
                "Failed to send wishlist price-drop notification to user %s for product %s",
                uid,
                product.pk,
            )

    if notified_pks:
        WishlistItem.objects.filter(pk__in=notified_pks).update(price_drop_notified_at=now)
