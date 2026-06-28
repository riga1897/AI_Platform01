"""
Celery-задачи приложения network.

flush_expired_tokens_task — периодически удаляет устаревшие JWT-токены
из базы данных. Запускается планировщиком Celery Beat раз в сутки.

check_wishlist_prices_task — периодически проверяет позиции вишлиста
с целевой ценой и отправляет email-уведомление когда текущая цена
достигает или опускается ниже целевой.

send_wishlist_restock_notifications_task — отправляет email-уведомления
пользователям вишлиста при появлении товара в наличии (product.stock 0 → >0).
Вызывается из post_save сигнала Product асинхронно через Celery.

send_wishlist_price_drop_notifications_task — отправляет email-уведомления
пользователям вишлиста при значительном снижении цены на товар.
Вызывается из post_save сигнала Product асинхронно через Celery.

send_inventory_restock_notifications_task — отправляет email-уведомления
пользователям вишлиста при пополнении склада (Inventory.quantity 0 → >0).
Вызывается из post_save сигнала Inventory асинхронно через Celery.

send_b2b_tier_change_notifications_task — отправляет email-уведомления
всем активным B2B-участникам организации при смене ценового тира.
Вызывается из B2BClientSetTierView асинхронно, чтобы не блокировать
API-ответ при большом количестве участников.

check_inventory_deficit_task — периодически проверяет позиции склада
на дефицит (quantity <= min_stock_level) и отправляет email администраторам.
Запускается каждые 6 часов через Celery Beat.
"""

from __future__ import annotations

import logging

from celery import shared_task

_logger = logging.getLogger(__name__)

_PRICE_NOTIFY_COOLDOWN_DAYS = 7


@shared_task(
    name="network.tasks.flush_expired_tokens_task",
)
def flush_expired_tokens_task() -> dict:
    """
    Удалить устаревшие JWT-токены из базы данных.

    Вызывает ту же логику, что и management-команда flush_expired_tokens.
    Безопасно запускать многократно (идемпотентна).

    Returns:
        dict с полями outstanding_deleted, blacklisted_deleted.
    """
    try:
        from rest_framework_simplejwt.token_blacklist.models import OutstandingToken
    except ImportError:
        _logger.error("flush_expired_tokens_task: rest_framework_simplejwt.token_blacklist не установлен")
        return {"outstanding_deleted": 0, "blacklisted_deleted": 0}

    from django.utils import timezone

    now = timezone.now()
    deleted, breakdown = OutstandingToken.objects.filter(expires_at__lt=now).delete()

    outstanding_deleted = breakdown.get("token_blacklist.OutstandingToken", 0)
    blacklisted_deleted = breakdown.get("token_blacklist.BlacklistedToken", 0)

    _logger.info(
        "flush_expired_tokens_task: удалено %d OutstandingToken, %d BlacklistedToken",
        outstanding_deleted,
        blacklisted_deleted,
    )
    return {"outstanding_deleted": outstanding_deleted, "blacklisted_deleted": blacklisted_deleted}


@shared_task(
    name="network.tasks.check_wishlist_prices_task",
)
def check_wishlist_prices_task() -> dict:
    """
    Проверить позиции вишлиста с целевой ценой и отправить email-уведомления.

    Для каждой позиции WishlistItem с заданной target_price проверяет:
    - текущая цена (price) > 0,
    - текущая цена <= целевой цены (target_price),
    - уведомление не отправлялось в течение последних COOLDOWN дней.

    При выполнении всех условий отправляет email пользователю и обновляет
    price_notified_at.

    Returns:
        dict с полями checked, notified.
    """
    from datetime import timedelta

    from django.core.mail import send_mail
    from django.utils import timezone

    from network.models import WishlistItem

    now = timezone.now()
    cooldown_threshold = now - timedelta(days=_PRICE_NOTIFY_COOLDOWN_DAYS)

    candidates = WishlistItem.objects.filter(
        target_price__isnull=False,
        price__gt=0,
        status="WANT",
    ).select_related("wishlist__user")

    checked = 0
    notified = 0

    for item in candidates:
        checked += 1
        if item.price > item.target_price:
            continue
        if item.price_notified_at and item.price_notified_at > cooldown_threshold:
            continue

        user = item.wishlist.user
        if not user.email:
            continue

        try:
            sent = send_mail(
                subject=f"Целевая цена достигнута: {item.name}",
                message=(
                    f"Привет, {user.get_short_name() or user.username}!\n\n"
                    f"Товар из вашего вишлиста достиг целевой цены:\n\n"
                    f"  {item.name}\n"
                    f"  Текущая цена: {item.price} руб.\n"
                    f"  Ваша целевая цена: {item.target_price} руб.\n"
                    + (f"  Ссылка: {item.url}\n" if item.url else "")
                    + "\nСамое время покупать!\n\nС уважением,\nRETAIL NETWORK"
                ),
                from_email=None,
                recipient_list=[user.email],
                fail_silently=False,
            )
            if sent > 0:
                WishlistItem.objects.filter(pk=item.pk).update(price_notified_at=now)
                notified += 1
                _logger.info(
                    "check_wishlist_prices_task: уведомление отправлено user=%s item=%d price=%s target=%s",
                    user.username,
                    item.pk,
                    item.price,
                    item.target_price,
                )
            else:
                _logger.warning(
                    "check_wishlist_prices_task: send_mail вернул 0 для item=%d user=%s",
                    item.pk,
                    user.username,
                )
        except Exception as exc:
            _logger.warning(
                "check_wishlist_prices_task: ошибка отправки для item=%d: %s",
                item.pk,
                exc,
            )

    _logger.info(
        "check_wishlist_prices_task: проверено=%d, уведомлено=%d",
        checked,
        notified,
    )
    return {"checked": checked, "notified": notified}


@shared_task(
    name="network.tasks.send_wishlist_restock_notifications_task",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_wishlist_restock_notifications_task(self: object, product_pk: int) -> dict:
    """
    Отправить email-уведомления пользователям вишлиста о появлении товара в наличии.

    Вызывается из post_save сигнала Product (stock изменился с 0 до > 0)
    через transaction.on_commit, чтобы не блокировать сохранение товара.

    Args:
        product_pk: первичный ключ Product.

    Returns:
        dict с полями product_pk и статусом.
    """
    try:
        from network.models import Product  # noqa: PLC0415
        from network.services.wishlist_notifications import notify_wishlist_users_for_product  # noqa: PLC0415

        try:
            product = Product.objects.get(pk=product_pk)
        except Product.DoesNotExist:
            _logger.warning(
                "send_wishlist_restock_notifications_task: product %s не найден",
                product_pk,
            )
            return {"product_pk": product_pk, "status": "product_not_found"}

        notify_wishlist_users_for_product(product)
        _logger.info(
            "send_wishlist_restock_notifications_task: уведомления отправлены для product %s",
            product_pk,
        )
        return {"product_pk": product_pk, "status": "ok"}
    except Exception as exc:
        _logger.exception(
            "send_wishlist_restock_notifications_task: ошибка для product %s",
            product_pk,
        )
        raise self.retry(exc=exc) from exc  # type: ignore[attr-defined]


@shared_task(
    name="network.tasks.send_wishlist_price_drop_notifications_task",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_wishlist_price_drop_notifications_task(
    self: object,
    product_pk: int,
    old_price: str,
    drop_pct: float,
) -> dict:
    """
    Отправить email-уведомления пользователям вишлиста о снижении цены.

    Вызывается из post_save сигнала Product (цена снизилась на PRICE_DROP_THRESHOLD_PCT%
    или более) через transaction.on_commit, чтобы не блокировать сохранение товара.

    Args:
        product_pk: первичный ключ Product.
        old_price: старая цена в виде строки (Decimal-совместимая).
        drop_pct: процент снижения цены.

    Returns:
        dict с полями product_pk и статусом.
    """
    from decimal import Decimal  # noqa: PLC0415

    try:
        from network.models import Product  # noqa: PLC0415
        from network.services.wishlist_notifications import notify_wishlist_users_price_drop  # noqa: PLC0415

        try:
            product = Product.objects.get(pk=product_pk)
        except Product.DoesNotExist:
            _logger.warning(
                "send_wishlist_price_drop_notifications_task: product %s не найден",
                product_pk,
            )
            return {"product_pk": product_pk, "status": "product_not_found"}

        notify_wishlist_users_price_drop(product, Decimal(old_price), drop_pct)
        _logger.info(
            "send_wishlist_price_drop_notifications_task: уведомления отправлены для product %s (drop=%.1f%%)",
            product_pk,
            drop_pct,
        )
        return {"product_pk": product_pk, "status": "ok"}
    except Exception as exc:
        _logger.exception(
            "send_wishlist_price_drop_notifications_task: ошибка для product %s",
            product_pk,
        )
        raise self.retry(exc=exc) from exc  # type: ignore[attr-defined]


@shared_task(
    name="network.tasks.send_b2b_tier_change_notifications_task",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_b2b_tier_change_notifications_task(
    self: object,
    org_pk: int,
    old_tier: str,
    new_tier: str,
) -> dict:
    """
    Отправить email-уведомления всем активным B2B-участникам организации о смене тира.

    Вызывается из B2BClientSetTierView через .delay() после org.save(), чтобы
    не блокировать API-ответ при большом количестве участников.

    Args:
        org_pk: первичный ключ Organization.
        old_tier: предыдущее значение price_tier.
        new_tier: новое значение price_tier.

    Returns:
        dict с полями org_pk, sent (количество отправленных писем), status.
    """
    try:
        from network.models import Organization  # noqa: PLC0415
        from network.services.b2b_tier_notifications import notify_b2b_tier_change  # noqa: PLC0415

        try:
            org = Organization.objects.get(pk=org_pk)
        except Organization.DoesNotExist:
            _logger.warning(
                "send_b2b_tier_change_notifications_task: org %s не найдена",
                org_pk,
            )
            return {"org_pk": org_pk, "sent": 0, "status": "org_not_found"}

        sent = notify_b2b_tier_change(org, old_tier, new_tier)
        _logger.info(
            "send_b2b_tier_change_notifications_task: отправлено %d писем для org %s (%s → %s)",
            sent,
            org_pk,
            old_tier,
            new_tier,
        )
        return {"org_pk": org_pk, "sent": sent, "status": "ok"}
    except Exception as exc:
        _logger.exception(
            "send_b2b_tier_change_notifications_task: ошибка для org %s",
            org_pk,
        )
        raise self.retry(exc=exc) from exc  # type: ignore[attr-defined]


@shared_task(
    name="network.tasks.send_inventory_restock_notifications_task",
    bind=True,
    max_retries=3,
    default_retry_delay=60,
)
def send_inventory_restock_notifications_task(self: object, product_pk: int) -> dict:
    """
    Отправить email-уведомления пользователям вишлиста при пополнении склада.

    Вызывается из post_save сигнала Inventory (quantity изменилась с 0 до > 0)
    через transaction.on_commit, чтобы не блокировать сохранение Inventory.

    Args:
        product_pk: первичный ключ Product, связанного с Inventory.

    Returns:
        dict с полями product_pk и статусом.
    """
    try:
        from network.models import Product  # noqa: PLC0415
        from network.services.wishlist_notifications import notify_wishlist_users_for_product  # noqa: PLC0415

        try:
            product = Product.objects.get(pk=product_pk)
        except Product.DoesNotExist:
            _logger.warning(
                "send_inventory_restock_notifications_task: product %s не найден",
                product_pk,
            )
            return {"product_pk": product_pk, "status": "product_not_found"}

        notify_wishlist_users_for_product(product)
        _logger.info(
            "send_inventory_restock_notifications_task: уведомления отправлены для product %s",
            product_pk,
        )
        return {"product_pk": product_pk, "status": "ok"}
    except Exception as exc:
        _logger.exception(
            "send_inventory_restock_notifications_task: ошибка для product %s",
            product_pk,
        )
        raise self.retry(exc=exc) from exc  # type: ignore[attr-defined]


@shared_task(name="network.tasks.check_inventory_deficit_task")
def check_inventory_deficit_task() -> dict:
    """
    Периодически проверяет позиции склада на дефицит.

    Дефицит определяется как quantity <= min_stock_level.
    При обнаружении дефицитных позиций отправляет email-уведомление
    всем активным ADMIN и EMPLOYEE пользователям платформы.

    Возвращает dict с полями deficit_count и notified.
    """
    try:
        from django.core.mail import send_mail
        from django.db.models import F

        from network.models import Inventory, UserProfile

        deficit_items = list(
            Inventory.objects.filter(
                quantity__lte=F("min_stock_level"),
            )
            .select_related("node", "product")
            .order_by("quantity")[:50]
        )

        if not deficit_items:
            _logger.info("check_inventory_deficit_task: позиций с дефицитом не обнаружено")
            return {"deficit_count": 0, "notified": 0}

        admin_profiles = UserProfile.objects.filter(
            account_type__in=["ADMIN", "EMPLOYEE"],
            user__is_active=True,
        ).select_related("user")
        admin_emails = [
            p.user.email
            for p in admin_profiles
            if p.user.email
        ]

        if not admin_emails:
            _logger.warning(
                "check_inventory_deficit_task: дефицит %d позиций, но нет получателей",
                len(deficit_items),
            )
            return {"deficit_count": len(deficit_items), "notified": 0}

        body_lines = [
            f"Обнаружено {len(deficit_items)} позиций с дефицитом запасов:\n",
        ]
        for item in deficit_items:
            body_lines.append(
                f"- {item.node.name} / {item.product.name}: "
                f"{item.quantity} шт. (мин: {item.min_stock_level})"
            )
        body_lines.append("\nПожалуйста, пополните запасы или скорректируйте минимальный уровень.")

        send_mail(
            subject=f"[Retail Network] Дефицит запасов: {len(deficit_items)} позиций",
            message="\n".join(body_lines),
            from_email=None,
            recipient_list=admin_emails,
            fail_silently=True,
        )

        _logger.info(
            "check_inventory_deficit_task: уведомление отправлено %d получателям, "
            "%d дефицитных позиций",
            len(admin_emails),
            len(deficit_items),
        )
        return {"deficit_count": len(deficit_items), "notified": len(admin_emails)}

    except Exception:
        _logger.exception("check_inventory_deficit_task: неожиданная ошибка")
        return {"deficit_count": 0, "notified": 0}
