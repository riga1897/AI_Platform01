"""
Сигналы приложения network.

post_save на User:
1. Автоматически создаёт UserProfile с типом CUSTOMER для новых пользователей.
   Это гарантирует минимальный набор прав (CUSTOMER) для самостоятельно
   зарегистрированных пользователей.
2. После создания профиля автоматически принимает pending OrganizationInvite
   по email нового пользователя — привязывает организацию и устанавливает
   account_type=B2B, если приглашение существует.

pre_save / post_save на User:
3. Если User.password изменился (смена пароля через любой источник, включая
   Django Admin) — отзывает все outstanding JWT refresh-токены пользователя.
   Это закрывает путь, при котором украденный токен остаётся действительным
   после admin-initiated смены пароля.

pre_save / post_save на Product:
4. Если Product.stock изменился с 0 до > 0 — уведомляет пользователей, у которых
   этот товар есть в вишлисте со статусом WANT.
5. Если Product.price снизилась на PRICE_DROP_THRESHOLD_PCT% или более — уведомляет
   пользователей вишлиста, у которых включены уведомления о снижении цены.

pre_save / post_save на Inventory:
6. Если Inventory.quantity изменилась с 0 до > 0 (пополнение через StockMovement
   или прямое редактирование) — уведомляет пользователей вишлиста для связанного
   Product. Это покрывает складской сценарий, когда product.stock не обновляется.

pre_save / post_save на Order:
7. При смене статуса заказа отправляет покупателю email-уведомление
   (через network/services/order_notifications.py, via transaction.on_commit).
"""

from __future__ import annotations

import logging

from django.contrib.auth.models import User
from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver
from django.utils import timezone

from network.models import Inventory, Order, OrganizationInvite, Product, UserProfile

_logger = logging.getLogger(__name__)


@receiver(pre_save, sender=User)
def _capture_password_before_save(
    sender: type[User],
    instance: User,
    **kwargs: object,
) -> None:
    """Кэширует хэш пароля до сохранения для обнаружения смены пароля.

    Используется парным обработчиком revoke_tokens_on_password_change.
    """
    if instance.pk is None:
        instance._password_before_save = None  # type: ignore[attr-defined]
        return
    try:
        instance._password_before_save = (  # type: ignore[attr-defined]
            User.objects.values_list("password", flat=True).get(pk=instance.pk)
        )
    except User.DoesNotExist:
        instance._password_before_save = None  # type: ignore[attr-defined]


@receiver(post_save, sender=User)
def revoke_tokens_on_password_change(
    sender: type[User],
    instance: User,
    created: bool,
    **kwargs: object,
) -> None:
    """Отзывает все JWT-токены пользователя при смене пароля.

    Срабатывает при любом изменении User.password, включая:
    - прямое редактирование через Django Admin;
    - password reset через Django Admin «Change password»;
    - любой другой путь, обходящий API-эндпоинты.

    Обработчики на уровне View (PasswordChangeRevokeTokensView,
    PasswordResetConfirmRevokeTokensView) вызывают ту же функцию,
    поэтому для API-путей это идемпотентная двойная защита.
    """
    if created:
        return

    old_password = getattr(instance, "_password_before_save", None)
    if old_password is None:
        return

    if old_password == instance.password:
        return

    try:
        from network.auth_logout import _revoke_all_tokens_for_user  # noqa: PLC0415

        _revoke_all_tokens_for_user(instance)
        _logger.info(
            "Revoked all tokens for user %s after password change (admin/signal path)",
            instance.pk,
        )
    except Exception:
        _logger.exception(
            "Failed to revoke tokens for user %s after password change",
            instance.pk,
        )


@receiver(post_save, sender=User)
def create_user_profile(
    sender: type[User],
    instance: User,
    created: bool,
    **kwargs: object,
) -> None:
    """Создаёт UserProfile для нового пользователя и принимает pending-инвайты.

    При создании нового User (created=True):
    1. Создаётся профиль с типом CUSTOMER (ADMIN для is_staff).
    2. Проверяются OrganizationInvite по email пользователя.
       Первый pending-инвайт принимается: UserProfile.organization устанавливается,
       account_type меняется на B2B, invite.accepted = True.

    Не перезаписывает существующий профиль.
    """
    if not created:
        return

    profile, profile_created = UserProfile.objects.get_or_create(
        user=instance,
        defaults={
            "account_type": UserProfile.AccountType.ADMIN if instance.is_staff else UserProfile.AccountType.CUSTOMER,
        },
    )
    if not profile_created:
        return

    if not instance.email:
        return

    try:
        pending_invites = list(
            OrganizationInvite.objects.filter(
                email=instance.email,
                accepted=False,
            )
            .select_related("organization")
            .order_by("-created_at")
        )

        chosen = next(
            (inv for inv in pending_invites if inv.organization.is_active),
            None,
        )

        if chosen is not None:
            profile.organization = chosen.organization
            if profile.account_type == UserProfile.AccountType.CUSTOMER:
                profile.account_type = UserProfile.AccountType.B2B
            profile.save(update_fields=["organization", "account_type"])

            OrganizationInvite.objects.filter(pk=chosen.pk).update(
                accepted=True,
                accepted_at=timezone.now(),
            )

            _logger.info(
                "Auto-accepted B2B invite for %s → org %s",
                instance.email,
                chosen.organization.name,
            )
    except Exception:
        _logger.exception("Failed to auto-accept org invite for user %s", instance.pk)


@receiver(pre_save, sender=Product)
def _cache_product_stock_before_save(
    sender: type[Product],
    instance: Product,
    **kwargs: object,
) -> None:
    """Кэширует текущий stock и price до сохранения, чтобы post_save мог их сравнить."""
    if instance.pk is None:
        instance._stock_before_save = 0  # type: ignore[attr-defined]
        instance._price_before_save = None  # type: ignore[attr-defined]
        return
    try:
        row = Product.objects.values("stock", "price").get(pk=instance.pk)
        instance._stock_before_save = row["stock"]  # type: ignore[attr-defined]
        instance._price_before_save = row["price"]  # type: ignore[attr-defined]
    except Product.DoesNotExist:
        instance._stock_before_save = 0  # type: ignore[attr-defined]
        instance._price_before_save = None  # type: ignore[attr-defined]


def _dispatch_wishlist_task(task_name: str, sync_fn: object, *args: object) -> None:
    """Диспетчеризует задачу уведомлений в Celery или выполняет синхронно.

    Если брокер сконфигурирован как «memory://» (нет реального воркера) или
    при отправке задачи возникает исключение — выполняет sync_fn(*args) напрямую.

    Это гарантирует, что уведомления всегда будут отправлены, даже если
    Celery-воркер недоступен или не запущен.

    Args:
        task_name: имя Celery-задачи (для логирования).
        sync_fn: callable — fallback для синхронного выполнения.
        *args: аргументы для задачи и sync_fn.
    """
    from django.conf import settings  # noqa: PLC0415

    broker_url: str = getattr(settings, "CELERY_BROKER_URL", "memory://")

    if broker_url.startswith("memory://"):
        _logger.debug(
            "%s: broker=memory://, выполняется синхронно",
            task_name,
        )
        try:
            sync_fn(*args)  # type: ignore[operator]
        except Exception:
            _logger.exception("%s: ошибка при синхронном выполнении (args=%s)", task_name, args)
        return

    try:
        from network.tasks import (  # noqa: PLC0415
            send_inventory_restock_notifications_task,
            send_wishlist_price_drop_notifications_task,
            send_wishlist_restock_notifications_task,
        )

        task_map = {
            "send_wishlist_restock_notifications_task": send_wishlist_restock_notifications_task,
            "send_wishlist_price_drop_notifications_task": send_wishlist_price_drop_notifications_task,
            "send_inventory_restock_notifications_task": send_inventory_restock_notifications_task,
        }
        task = task_map[task_name]
        task.delay(*args)  # type: ignore[union-attr]
        _logger.debug("%s: задача отправлена в Celery (args=%s)", task_name, args)
    except Exception:
        _logger.warning(
            "%s: не удалось отправить задачу в Celery, выполняется синхронно (args=%s)",
            task_name,
            args,
        )
        try:
            sync_fn(*args)  # type: ignore[operator]
        except Exception:
            _logger.exception("%s: ошибка при синхронном fallback (args=%s)", task_name, args)


@receiver(post_save, sender=Product)
def notify_wishlist_on_restock(
    sender: type[Product],
    instance: Product,
    created: bool,
    **kwargs: object,
) -> None:
    """Уведомляет пользователей вишлиста при появлении товара в наличии.

    Срабатывает когда stock изменяется с 0 до > 0.
    Уведомления диспетчеризуются через Celery-задачу после коммита транзакции,
    чтобы не блокировать сохранение товара. При недоступном воркере — fallback sync.
    """
    if created:
        return

    stock_before: int = getattr(instance, "_stock_before_save", None)
    if stock_before is None:
        return

    if stock_before == 0 and instance.stock > 0:
        product_pk = instance.pk

        def _dispatch_restock_notifications() -> None:
            from network.models import Product as _Product  # noqa: PLC0415
            from network.services.wishlist_notifications import notify_wishlist_users_for_product  # noqa: PLC0415

            def _sync_fn(pk: int) -> None:
                try:
                    product = _Product.objects.get(pk=pk)
                    notify_wishlist_users_for_product(product)
                except Exception:
                    _logger.exception("Failed to send wishlist restock notifications for product %s", pk)

            _dispatch_wishlist_task(
                "send_wishlist_restock_notifications_task",
                _sync_fn,
                product_pk,
            )

        from django.db import transaction  # noqa: PLC0415

        transaction.on_commit(_dispatch_restock_notifications)


@receiver(post_save, sender=Product)
def notify_wishlist_on_price_drop(
    sender: type[Product],
    instance: Product,
    created: bool,
    **kwargs: object,
) -> None:
    """Уведомляет пользователей вишлиста при значительном снижении цены на товар.

    Срабатывает когда цена снижается на PRICE_DROP_THRESHOLD_PCT% или более.
    Пороговое значение: 10% (задаётся константой в wishlist_notifications).
    """
    if created:
        return

    from decimal import Decimal  # noqa: PLC0415

    price_before = getattr(instance, "_price_before_save", None)
    if price_before is None:
        return

    price_before = Decimal(str(price_before))
    price_now = instance.price

    if price_before <= 0:
        return

    drop_pct = (price_before - price_now) / price_before * 100
    if drop_pct <= 0:
        return

    from network.services.wishlist_notifications import PRICE_DROP_THRESHOLD_PCT  # noqa: PLC0415

    if drop_pct < PRICE_DROP_THRESHOLD_PCT:
        return

    product_pk = instance.pk
    drop_pct_value = float(drop_pct)
    price_before_str = str(price_before)

    def _dispatch_price_drop_notifications() -> None:
        from decimal import Decimal as _Decimal  # noqa: PLC0415

        from network.models import Product as _Product  # noqa: PLC0415
        from network.services.wishlist_notifications import notify_wishlist_users_price_drop  # noqa: PLC0415

        def _sync_fn(pk: int, old_price_s: str, dp: float) -> None:
            try:
                product = _Product.objects.get(pk=pk)
                notify_wishlist_users_price_drop(product, _Decimal(old_price_s), dp)
            except Exception:
                _logger.exception("Failed to send wishlist price-drop notifications for product %s", pk)

        _dispatch_wishlist_task(
            "send_wishlist_price_drop_notifications_task",
            _sync_fn,
            product_pk,
            price_before_str,
            drop_pct_value,
        )

    from django.db import transaction  # noqa: PLC0415

    transaction.on_commit(_dispatch_price_drop_notifications)


@receiver(pre_save, sender=Inventory)
def _cache_inventory_quantity_before_save(
    sender: type[Inventory],
    instance: Inventory,
    **kwargs: object,
) -> None:
    """Кэширует quantity до сохранения Inventory для сравнения в post_save."""
    if instance.pk is None:
        instance._quantity_before_save = 0
        return
    try:
        instance._quantity_before_save = Inventory.objects.values_list("quantity", flat=True).get(pk=instance.pk)
    except Inventory.DoesNotExist:
        instance._quantity_before_save = 0


@receiver(post_save, sender=Inventory)
def notify_wishlist_on_inventory_restock(
    sender: type[Inventory],
    instance: Inventory,
    created: bool,
    **kwargs: object,
) -> None:
    """Уведомляет пользователей вишлиста при пополнении склада (Inventory.quantity 0 → >0).

    Покрывает сценарий, когда пополнение происходит через StockMovement /
    прямое изменение Inventory, а не через Product.stock напрямую.
    """
    if created:
        return

    quantity_before: int = getattr(instance, "_quantity_before_save", None)
    if quantity_before is None:
        return

    if quantity_before == 0 and instance.quantity > 0:
        product_id = instance.product_id

        def _dispatch_inventory_notifications() -> None:
            from network.models import Product as _Product  # noqa: PLC0415
            from network.services.wishlist_notifications import notify_wishlist_users_for_product  # noqa: PLC0415

            def _sync_fn(pk: int) -> None:
                try:
                    product = _Product.objects.get(pk=pk)
                    notify_wishlist_users_for_product(product)
                except Exception:
                    _logger.exception(
                        "Failed to send wishlist restock notifications for inventory product %s",
                        pk,
                    )

            _dispatch_wishlist_task(
                "send_inventory_restock_notifications_task",
                _sync_fn,
                product_id,
            )

        from django.db import transaction  # noqa: PLC0415

        transaction.on_commit(_dispatch_inventory_notifications)


@receiver(pre_save, sender=Order)
def _cache_order_status_before_save(
    sender: type[Order],
    instance: Order,
    **kwargs: object,
) -> None:
    """Кэширует статус заказа до сохранения для обнаружения смены статуса."""
    if instance.pk is None:
        instance._status_before_save = None  # type: ignore[attr-defined]
        return
    try:
        instance._status_before_save = (  # type: ignore[attr-defined]
            Order.objects.values_list("status", flat=True).get(pk=instance.pk)
        )
    except Order.DoesNotExist:
        instance._status_before_save = None  # type: ignore[attr-defined]


@receiver(post_save, sender=Order)
def notify_buyer_on_order_status_change(
    sender: type[Order],
    instance: Order,
    created: bool,
    **kwargs: object,
) -> None:
    """Отправляет покупателю email при смене статуса заказа.

    Срабатывает при любом сохранении Order. Отправка происходит только
    если статус изменился (сравнение с кэшированным значением из pre_save)
    и это не первое создание заказа (created=False).
    """
    if created:
        return

    old_status = getattr(instance, "_status_before_save", None)
    if old_status is None:
        return

    if old_status == instance.status:
        return

    order_pk = instance.pk

    def _send_notification() -> None:
        try:
            from network.models import Order as _Order  # noqa: PLC0415
            from network.services.order_notifications import send_order_status_email  # noqa: PLC0415

            order = _Order.objects.select_related("seller_node", "buyer").get(pk=order_pk)
            send_order_status_email(order)
        except Exception:
            _logger.exception(
                "Failed to send order status notification for order %s",
                order_pk,
            )

    from django.db import transaction  # noqa: PLC0415

    transaction.on_commit(_send_notification)
