"""
Management-команда для загрузки демо-данных.

Создаёт тестовые данные для демонстрации работы приложения:
категории, заводы, розничные сети, ИП, продукты, заказы, остатки, возвраты,
поставщики (B2B-каталог) и заявки на закупку (RFQ).

Безопасное поведение:
- По умолчанию команда **не трогает** существующие данные. Если в базе уже есть
  записи (узлы сети, продукты, категории, заказы, инвентарь, движения, возвраты),
  загрузка пропускается с информационным сообщением.
- Флаг ``--reset`` разрешает удалить существующие данные и пересоздать демо-набор.
  Перед удалением запрашивается интерактивное подтверждение, которое можно
  отключить флагом ``--no-input`` (для CI и Docker-окружений).
- Флаг ``--dry-run`` показывает, сколько записей было бы удалено и что было бы
  создано, но не вносит никаких изменений в базу.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django_otp.plugins.otp_totp.models import TOTPDevice

from electronics_network.config import app_settings
from network.models import (
    Category,
    Inventory,
    NetworkNode,
    Order,
    OrderItem,
    Organization,
    Product,
    RFQ,
    RFQItem,
    ReturnRequest,
    StockMovement,
    UserProfile,
)

User = get_user_model()

DEMO_ORGANIZATION_INNS: tuple[str, ...] = (
    "7707083893",
    "7728168971",
    "7825706086",
)

DEMO_USERNAMES: tuple[str, ...] = (
    "demo_b2b_alfa",
    "demo_b2b_beta",
    "demo_customer",
    "demo_employee",
    "demo_admin",
)

# Модели, которые относятся к набору демо-данных. Используются и для проверки
# "пустая ли база", и для подсчёта количества удаляемых записей в --dry-run.
_DEMO_MODELS: tuple[Any, ...] = (
    RFQItem,
    RFQ,
    StockMovement,
    ReturnRequest,
    OrderItem,
    Inventory,
    Order,
    Product,
    NetworkNode,
    Category,
)


class Command(BaseCommand):
    """Команда для загрузки демонстрационных данных."""

    help: str = (
        "Загружает демонстрационные данные в базу. По умолчанию пропускает "
        "загрузку, если данные уже есть. Используйте --reset для пересоздания."
    )

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument(
            "--reset",
            action="store_true",
            default=False,
            help=(
                "Удалить существующие демо-данные и создать набор заново. "
                "Перед удалением запрашивается подтверждение (отключается через --no-input)."
            ),
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            default=False,
            help=(
                "Показать, что было бы удалено и/или создано, не внося "
                "никаких изменений в базу данных."
            ),
        )
        parser.add_argument(
            "--no-input",
            "--noinput",
            action="store_false",
            dest="interactive",
            default=True,
            help="Не запрашивать подтверждение перед удалением данных.",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        reset: bool = options["reset"]
        dry_run: bool = options["dry_run"]
        interactive: bool = options["interactive"]

        existing_counts = self._count_existing_data()
        has_existing_data = any(count > 0 for count in existing_counts.values())

        if dry_run:
            self._handle_dry_run(reset=reset, existing_counts=existing_counts)
            return

        if has_existing_data and not reset:
            self._reset_demo_user_consents()
            self.stdout.write(
                self.style.WARNING(
                    "В базе уже есть данные — загрузка пропущена. "
                    "Используйте --reset, чтобы удалить существующие данные и "
                    "пересоздать демо-набор, или --dry-run, чтобы увидеть, что было бы изменено."
                )
            )
            return

        if reset and has_existing_data and interactive:
            self._confirm_reset(existing_counts)

        with transaction.atomic():
            if reset and has_existing_data:
                self._clear_existing_data()
            self._create_demo_data()

        self.stdout.write(self.style.SUCCESS("Демо-данные успешно загружены!"))
        self._print_credentials_summary()

    # ------------------------------------------------------------------ helpers

    def _count_existing_data(self) -> dict[str, int]:
        """Возвращает количество записей по каждой демо-модели."""
        return {model.__name__: model.objects.count() for model in _DEMO_MODELS}

    def _reset_demo_user_consents(self) -> None:
        """
        Сбрасывает согласия демо-пользователей при обычном dev-старте.

        Для MVP важно, чтобы экран профиля начинался с понятного сценария:
        пользователь видит непринятое согласие, принимает его и может
        демонстрационно отозвать. Команда load_demo_data часто запускается
        при старте dev-окружения и обычно пропускает загрузку, если данные уже
        есть, поэтому отдельно возвращаем demo consent в исходное состояние.
        """
        usernames = set(DEMO_USERNAMES)
        usernames.add(app_settings.django_superuser_username or "admin")
        updated = UserProfile.objects.filter(user__username__in=usernames).update(consent_date=None)
        if updated:
            self.stdout.write(
                self.style.NOTICE(
                    f"Согласие 152-ФЗ сброшено для demo-пользователей: {updated}."
                )
            )

    def _confirm_reset(self, existing_counts: dict[str, int]) -> None:
        """Запрашивает у пользователя подтверждение удаления данных."""
        self.stdout.write(
            self.style.WARNING(
                "ВНИМАНИЕ: флаг --reset удалит существующие данные:"
            )
        )
        for model_name, count in existing_counts.items():
            if count > 0:
                self.stdout.write(f"  - {model_name}: {count}")
        answer = input(
            "Введите 'yes' для продолжения, любой другой ввод отменит операцию: "
        )
        if answer.strip().lower() != "yes":
            raise CommandError("Операция отменена пользователем.")

    def _handle_dry_run(
        self,
        *,
        reset: bool,
        existing_counts: dict[str, int],
    ) -> None:
        """Показывает план без изменений в базе."""
        has_existing_data = any(count > 0 for count in existing_counts.values())

        self.stdout.write(self.style.NOTICE("[dry-run] Изменения в базе не вносятся."))

        if has_existing_data and not reset:
            self.stdout.write(
                "[dry-run] В базе есть данные, флаг --reset не указан — "
                "загрузка была бы пропущена."
            )
            for model_name, count in existing_counts.items():
                if count > 0:
                    self.stdout.write(f"  - {model_name}: {count}")
            return

        if reset and has_existing_data:
            self.stdout.write("[dry-run] Было бы удалено:")
            for model_name, count in existing_counts.items():
                if count > 0:
                    self.stdout.write(f"  - {model_name}: {count}")
        elif not has_existing_data:
            self.stdout.write("[dry-run] База пуста — удаление не требуется.")

        self.stdout.write(
            "[dry-run] Было бы создано: 28 категорий, 10 узлов сети "
            "(3 завода, 4 розничных сети, 3 ИП), 300 продуктов, "
            "4 записи остатков, 6 движений, 3 заказа, 4 позиции, 3 заявки на возврат, "
            "3 организации, 5 пользователей (2 B2B, 1 CUSTOMER, 1 EMPLOYEE, 1 ADMIN), "
            "4 RFQ (DRAFT/SUBMITTED/ACCEPTED/SUBMITTED), 9 позиций RFQ."
        )
        self.stdout.write(
            "[dry-run] Была бы предварительно включена 2FA (TOTP) для 3 пользователей: "
            "demo_b2b_alfa, demo_b2b_beta, demo_employee."
        )

    def _clear_existing_data(self) -> None:
        """Удаляет все существующие демо-данные перед повторной загрузкой."""
        RFQItem.objects.all().delete()
        RFQ.objects.all().delete()
        StockMovement.objects.all().delete()
        ReturnRequest.objects.all().delete()
        OrderItem.objects.all().delete()
        Inventory.objects.all().delete()
        Order.objects.all().delete()
        Product.objects.all().delete()
        NetworkNode.objects.update(supplier=None)
        NetworkNode.objects.all().delete()
        Category.objects.update(parent=None)
        Category.objects.all().delete()
        # Удаляем только демо-пользователей по фиксированным username,
        # чтобы не задеть суперпользователя и реальные аккаунты.
        User.objects.filter(username__in=DEMO_USERNAMES).delete()
        # Удаляем только демо-организации по фиксированным ИНН,
        # чтобы не задеть других организаций, заведённых вручную.
        Organization.objects.filter(inn__in=DEMO_ORGANIZATION_INNS).delete()
        self.stdout.write("  Существующие данные очищены.")

    def _create_demo_data(self) -> None:
        """Создаёт все демо-данные в транзакции."""
        categories = self._create_categories()
        nodes = self._create_network_nodes()
        products = self._create_products(nodes, categories)
        self._create_inventory(nodes, products)
        self._create_orders(nodes, products)
        self._create_return_requests(nodes, products)
        organizations = self._create_organizations()
        users = self._create_demo_users(organizations, nodes)
        self._create_rfqs(nodes, products, organizations, users)

    def _create_categories(self) -> dict[str, Category]:
        """Создаёт иерархию категорий товаров."""
        electronics = Category.objects.create(
            name="Электроника",
            slug="electronics",
            description="Потребительская электроника",
        )
        smartphones = Category.objects.create(
            name="Смартфоны",
            slug="smartphones",
            description="Мобильные телефоны и смартфоны",
            parent=electronics,
        )
        laptops = Category.objects.create(
            name="Ноутбуки",
            slug="laptops",
            description="Портативные компьютеры",
            parent=electronics,
        )
        tablets = Category.objects.create(
            name="Планшеты",
            slug="tablets",
            description="Планшетные компьютеры",
            parent=electronics,
        )
        audio = Category.objects.create(
            name="Аудио",
            slug="audio",
            description="Наушники, колонки, гарнитуры",
            parent=electronics,
        )
        wearables = Category.objects.create(
            name="Носимая электроника",
            slug="wearables",
            description="Умные часы, фитнес-браслеты",
            parent=electronics,
        )
        networking = Category.objects.create(
            name="Сетевое оборудование",
            slug="networking",
            description="Роутеры, коммутаторы, точки доступа",
            parent=electronics,
        )
        tv = Category.objects.create(
            name="Телевизоры",
            slug="tv",
            description="Телевизоры и мониторы",
            parent=electronics,
        )
        business = Category.objects.create(
            name="Бизнес-инфраструктура",
            slug="business-infrastructure",
            description="Оборудование и активы для запуска и операционного управления бизнесом.",
        )
        horeca = Category.objects.create(
            name="HoReCa и кофейни",
            slug="horeca-coffee",
            description="Оборудование для кофеен, ресторанов и dark kitchen.",
            parent=business,
        )
        beauty = Category.objects.create(
            name="Beauty и салон",
            slug="beauty-salon",
            description="Инфраструктура и оборудование для салонов красоты.",
            parent=business,
        )
        warehouse_ops = Category.objects.create(
            name="Склад и логистика",
            slug="warehouse-logistics",
            description="Складская и логистическая инфраструктура.",
            parent=business,
        )
        retail_ops = Category.objects.create(
            name="Ритейл-инфраструктура",
            slug="retail-infrastructure",
            description="POS, касса, торговое и сервисное оборудование.",
            parent=business,
        )
        office = Category.objects.create(
            name="Офис и стартап",
            slug="office-startup",
            description="Базовая офисная инфраструктура и коллаборация.",
            parent=business,
        )
        franchise = Category.objects.create(
            name="Франшиза и контроль",
            slug="franchise-control",
            description="Оборудование и системы для управления сетью точек.",
            parent=business,
        )
        smart_retail = Category.objects.create(
            name="Smart Retail",
            slug="smart-retail",
            description="Умные ритейл-системы и автоматизация торговых точек.",
            parent=business,
        )
        kitchen_infra = Category.objects.create(
            name="Kitchen Infrastructure",
            slug="kitchen-infrastructure",
            description="Кухонная и ресторанная инфраструктура.",
            parent=business,
        )
        procurement_tools = Category.objects.create(
            name="Procurement Tools",
            slug="procurement-tools",
            description="Инструменты закупок и управления поставщиками.",
            parent=business,
        )
        logistics_systems = Category.objects.create(
            name="Logistics Systems",
            slug="logistics-systems",
            description="Логистические системы, трекинг и отгрузка.",
            parent=business,
        )
        retail_security = Category.objects.create(
            name="Retail Security",
            slug="retail-security",
            description="Безопасность торговых точек и мониторинг.",
            parent=business,
        )
        payment_systems = Category.objects.create(
            name="Payment Systems",
            slug="payment-systems",
            description="Платёжные устройства и инфраструктура оплаты.",
            parent=business,
        )
        customer_display = Category.objects.create(
            name="Customer Display",
            slug="customer-display",
            description="Клиентские экраны, smart signage и digital menu.",
            parent=business,
        )
        refrigeration = Category.objects.create(
            name="Refrigeration",
            slug="refrigeration",
            description="Холодильное и морозильное оборудование.",
            parent=business,
        )
        packaging_supplies = Category.objects.create(
            name="Packaging Supplies",
            slug="packaging-supplies",
            description="Системы упаковки и расходные материалы.",
            parent=business,
        )
        cleaning_systems = Category.objects.create(
            name="Cleaning Systems",
            slug="cleaning-systems",
            description="Клининговая инфраструктура и гигиенические системы.",
            parent=business,
        )
        queue_management = Category.objects.create(
            name="Queue Management",
            slug="queue-management",
            description="Системы электронной очереди и self-service.",
            parent=business,
        )
        appointment_systems = Category.objects.create(
            name="Appointment Systems",
            slug="appointment-systems",
            description="Системы записи и управления расписанием.",
            parent=business,
        )
        business_networking = Category.objects.create(
            name="Business Networking",
            slug="business-networking",
            description="Сетевые решения для бизнеса и распределённых точек.",
            parent=business,
        )
        self.stdout.write("  Создано категорий: 28")
        return {
            "electronics": electronics,
            "smartphones": smartphones,
            "laptops": laptops,
            "tablets": tablets,
            "audio": audio,
            "wearables": wearables,
            "networking": networking,
            "tv": tv,
            "business": business,
            "horeca": horeca,
            "beauty": beauty,
            "warehouse_ops": warehouse_ops,
            "retail_ops": retail_ops,
            "office": office,
            "franchise": franchise,
            "smart_retail": smart_retail,
            "kitchen_infra": kitchen_infra,
            "procurement_tools": procurement_tools,
            "logistics_systems": logistics_systems,
            "retail_security": retail_security,
            "payment_systems": payment_systems,
            "customer_display": customer_display,
            "refrigeration": refrigeration,
            "packaging_supplies": packaging_supplies,
            "cleaning_systems": cleaning_systems,
            "queue_management": queue_management,
            "appointment_systems": appointment_systems,
            "business_networking": business_networking,
        }

    def _create_network_nodes(self) -> dict[str, NetworkNode]:
        """Создаёт узлы сети: заводы, розничные сети, ИП."""
        factory_1 = NetworkNode(
            name="ЭлектроТех Завод",
            node_type=NetworkNode.NodeType.FACTORY,
            email="factory1@electrotech.ru",
            country="Россия",
            city="Москва",
            street="Промышленная",
            house_number="15",
            debt=Decimal("0.00"),
        )
        factory_1.save()

        factory_2 = NetworkNode(
            name="ТехноПром",
            node_type=NetworkNode.NodeType.FACTORY,
            email="info@technoprom.ru",
            country="Россия",
            city="Санкт-Петербург",
            street="Заводская",
            house_number="42",
            debt=Decimal("0.00"),
        )
        factory_2.save()

        factory_3 = NetworkNode(
            name="Digital Factory",
            node_type=NetworkNode.NodeType.FACTORY,
            email="contact@digitalfactory.kz",
            country="Казахстан",
            city="Алматы",
            street="Индустриальная",
            house_number="7",
            debt=Decimal("0.00"),
        )
        factory_3.save()

        retail_1 = NetworkNode(
            name="ЭлектроМаркет",
            node_type=NetworkNode.NodeType.RETAIL_NETWORK,
            supplier=factory_1,
            email="sales@electromarket.ru",
            country="Россия",
            city="Москва",
            street="Тверская",
            house_number="10",
            debt=Decimal("150000.50"),
        )
        retail_1.save()

        retail_2 = NetworkNode(
            name="ТехноСити",
            node_type=NetworkNode.NodeType.RETAIL_NETWORK,
            supplier=factory_2,
            email="info@technocity.ru",
            country="Россия",
            city="Новосибирск",
            street="Красный проспект",
            house_number="25",
            debt=Decimal("250000.00"),
        )
        retail_2.save()

        retail_3 = NetworkNode(
            name="Цифровой Мир",
            node_type=NetworkNode.NodeType.RETAIL_NETWORK,
            supplier=factory_1,
            email="shop@digitalworld.ru",
            country="Россия",
            city="Екатеринбург",
            street="Ленина",
            house_number="33",
            debt=Decimal("75000.25"),
        )
        retail_3.save()

        retail_4 = NetworkNode(
            name="МегаЭлектро",
            node_type=NetworkNode.NodeType.RETAIL_NETWORK,
            supplier=retail_1,
            email="mega@electromarket.ru",
            country="Россия",
            city="Казань",
            street="Баумана",
            house_number="5",
            debt=Decimal("50000.00"),
        )
        retail_4.save()

        ie_1 = NetworkNode(
            name="ИП Иванов А.С.",
            node_type=NetworkNode.NodeType.INDIVIDUAL_ENTREPRENEUR,
            supplier=factory_3,
            email="ivanov@mail.ru",
            country="Казахстан",
            city="Нур-Султан",
            street="Кабанбай батыра",
            house_number="12",
            debt=Decimal("30000.00"),
        )
        ie_1.save()

        ie_2 = NetworkNode(
            name="ИП Петров Б.В.",
            node_type=NetworkNode.NodeType.INDIVIDUAL_ENTREPRENEUR,
            supplier=retail_2,
            email="petrov@mail.ru",
            country="Россия",
            city="Омск",
            street="Ленина",
            house_number="8",
            debt=Decimal("12500.75"),
        )
        ie_2.save()

        ie_3 = NetworkNode(
            name="ИП Сидорова К.М.",
            node_type=NetworkNode.NodeType.INDIVIDUAL_ENTREPRENEUR,
            supplier=retail_4,
            email="sidorova@mail.ru",
            country="Россия",
            city="Москва",
            street="Арбат",
            house_number="20",
            debt=Decimal("8000.00"),
        )
        ie_3.save()

        self.stdout.write("  Создано заводов: 3, розничных сетей: 4, ИП: 3")
        return {
            "factory_1": factory_1,
            "factory_2": factory_2,
            "factory_3": factory_3,
            "retail_1": retail_1,
            "retail_2": retail_2,
            "retail_3": retail_3,
            "retail_4": retail_4,
            "ie_1": ie_1,
            "ie_2": ie_2,
            "ie_3": ie_3,
        }

    def _create_products(
        self,
        nodes: dict[str, NetworkNode],
        cats: dict[str, Category],
    ) -> list[Product]:
        """Создаёт продукты с полным набором полей."""
        def tagged_description(base: str, *tags: str) -> str:
            return f"{base} | business_tags: {', '.join(tags)}"

        products_data: list[dict[str, Any]] = [
            {
                "name": "Смартфон Galaxy Pro",
                "model": "GP-2024",
                "sku": "SKU-SP-001",
                "brand": "Samsung",
                "category": cats["smartphones"],
                "description": 'Флагманский смартфон с AMOLED-дисплеем 6.7", камерой 108 Мп и аккумулятором 5000 мАч.',
                "price": Decimal("79990.00"),
                "currency": Product.Currency.RUB,
                "stock": 45,
                "release_date": date(2024, 3, 15),
                "network_node": nodes["factory_1"],
                "image_url": "",
            },
            {
                "name": "Ноутбук UltraBook",
                "model": "UB-500",
                "sku": "SKU-NB-001",
                "brand": "Lenovo",
                "category": cats["laptops"],
                "description": 'Тонкий ноутбук для работы и учёбы. Intel Core i5, 16 ГБ RAM, SSD 512 ГБ, 14" IPS.',
                "price": Decimal("59990.00"),
                "currency": Product.Currency.RUB,
                "stock": 20,
                "release_date": date(2024, 1, 10),
                "network_node": nodes["factory_1"],
                "image_url": "",
            },
            {
                "name": "Планшет TabMax",
                "model": "TM-10",
                "sku": "SKU-TB-001",
                "brand": "Xiaomi",
                "category": cats["tablets"],
                "description": 'Планшет 10.1" с процессором Snapdragon 870, 6 ГБ RAM, 128 ГБ памяти.',
                "price": Decimal("29990.00"),
                "currency": Product.Currency.RUB,
                "stock": 35,
                "release_date": date(2023, 11, 20),
                "network_node": nodes["factory_2"],
                "image_url": "",
            },
            {
                "name": "Наушники SoundPro",
                "model": "SP-300",
                "sku": "SKU-AU-001",
                "brand": "Sony",
                "category": cats["audio"],
                "description": "Беспроводные наушники с активным шумоподавлением, 30 ч работы от батареи.",
                "price": Decimal("14990.00"),
                "currency": Product.Currency.RUB,
                "stock": 80,
                "release_date": date(2024, 5, 1),
                "network_node": nodes["factory_2"],
                "image_url": "",
            },
            {
                "name": "Умные часы WatchX",
                "model": "WX-2",
                "sku": "SKU-WR-001",
                "brand": "Garmin",
                "category": cats["wearables"],
                "description": "Спортивные умные часы с GPS, пульсометром, мониторингом сна. Водозащита IP68.",
                "price": Decimal("24990.00"),
                "currency": Product.Currency.RUB,
                "stock": 25,
                "release_date": date(2024, 2, 28),
                "network_node": nodes["factory_3"],
                "image_url": "",
            },
            {
                "name": "Телевизор ViewMax",
                "model": "VM-55",
                "sku": "SKU-TV-001",
                "brand": "LG",
                "category": cats["tv"],
                "description": 'OLED-телевизор 55", 4K, Smart TV, HDR10+, частота 120 Гц.',
                "price": Decimal("89990.00"),
                "currency": Product.Currency.RUB,
                "stock": 10,
                "release_date": date(2023, 8, 15),
                "network_node": nodes["retail_1"],
                "image_url": "",
            },
            {
                "name": "Колонка BassBox",
                "model": "BB-100",
                "sku": "SKU-AU-002",
                "brand": "JBL",
                "category": cats["audio"],
                "description": "Портативная Bluetooth-колонка, 40 Вт, IPX7, до 24 ч работы.",
                "price": Decimal("9990.00"),
                "currency": Product.Currency.RUB,
                "stock": 60,
                "release_date": date(2024, 4, 10),
                "network_node": nodes["retail_2"],
                "image_url": "",
            },
            {
                "name": "Фитнес-браслет FitBand",
                "model": "FB-5",
                "sku": "SKU-WR-002",
                "brand": "Xiaomi",
                "category": cats["wearables"],
                "description": "Фитнес-браслет с мониторингом пульса, шагомером, уведомлениями. 14 дней работы.",
                "price": Decimal("3990.00"),
                "currency": Product.Currency.RUB,
                "stock": 120,
                "release_date": date(2024, 6, 1),
                "network_node": nodes["ie_1"],
                "image_url": "",
            },
            {
                "name": "Роутер NetSpeed",
                "model": "NS-1000",
                "sku": "SKU-NW-001",
                "brand": "TP-Link",
                "category": cats["networking"],
                "description": "Wi-Fi 6 роутер, до 3000 Мбит/с, 4 антенны, охват до 200 м².",
                "price": Decimal("7990.00"),
                "currency": Product.Currency.RUB,
                "stock": 40,
                "release_date": date(2023, 9, 25),
                "network_node": nodes["retail_3"],
                "image_url": "",
            },
            {
                "name": "Веб-камера CamHD",
                "model": "CH-720",
                "sku": "SKU-PC-001",
                "brand": "Logitech",
                "category": cats["electronics"],
                "description": "Full HD веб-камера 1080p, автофокус, встроенный микрофон, USB.",
                "price": Decimal("4990.00"),
                "currency": Product.Currency.RUB,
                "stock": 55,
                "release_date": date(2024, 1, 5),
                "network_node": nodes["ie_2"],
                "image_url": "",
            },
        ]

        products_data.extend(
            [
                # Coffee Shop / Cafe
                {
                    "name": "POS-терминал CoffeePOS",
                    "model": "POS-CF-01",
                    "sku": "SKU-KIT-COF-POS",
                    "brand": "RetailOS",
                    "category": cats["retail_ops"],
                    "description": tagged_description(
                        "Сенсорный POS-терминал для кофейни с фискальным модулем.",
                        "coffee-shop",
                        "payments",
                        "inventory",
                        "starter-kit",
                    ),
                    "price": Decimal("45990.00"),
                    "currency": Product.Currency.RUB,
                    "stock": 24,
                    "release_date": date(2024, 7, 5),
                    "network_node": nodes["factory_1"],
                    "image_url": "",
                },
                {
                    "name": "Кофемашина Barista Pro",
                    "model": "ESP-2G",
                    "sku": "SKU-KIT-COF-ESP",
                    "brand": "BaristaTech",
                    "category": cats["horeca"],
                    "description": tagged_description(
                        "Двухгруппная эспрессо-машина для кофеен и ресторанов.",
                        "coffee-shop",
                        "horeca",
                        "operations",
                    ),
                    "price": Decimal("189000.00"),
                    "currency": Product.Currency.RUB,
                    "stock": 9,
                    "release_date": date(2024, 5, 20),
                    "network_node": nodes["factory_2"],
                    "image_url": "",
                },
                {
                    "name": "Гриндер Precision Mill",
                    "model": "GR-90",
                    "sku": "SKU-KIT-COF-GRD",
                    "brand": "BaristaTech",
                    "category": cats["horeca"],
                    "description": tagged_description(
                        "Профессиональная кофемолка с настройкой помола под эспрессо.",
                        "coffee-shop",
                        "horeca",
                        "starter-kit",
                    ),
                    "price": Decimal("52990.00"),
                    "currency": Product.Currency.RUB,
                    "stock": 18,
                    "release_date": date(2024, 4, 12),
                    "network_node": nodes["factory_2"],
                    "image_url": "",
                },
                # Beauty Salon
                {
                    "name": "Комплект кресел Salon Chair Pro",
                    "model": "BEA-CH-4",
                    "sku": "SKU-KIT-BEA-CHR",
                    "brand": "BeautyLine",
                    "category": cats["beauty"],
                    "description": tagged_description(
                        "Набор из 4 рабочих кресел для салона красоты.",
                        "beauty",
                        "operations",
                        "starter-kit",
                    ),
                    "price": Decimal("79900.00"),
                    "currency": Product.Currency.RUB,
                    "stock": 11,
                    "release_date": date(2024, 3, 30),
                    "network_node": nodes["factory_3"],
                    "image_url": "",
                },
                {
                    "name": "Стерилизационный блок SteriSafe",
                    "model": "ST-220",
                    "sku": "SKU-KIT-BEA-STR",
                    "brand": "BeautyLine",
                    "category": cats["beauty"],
                    "description": tagged_description(
                        "Стерилизационное оборудование для инструментов салона.",
                        "beauty",
                        "compliance",
                        "operations",
                    ),
                    "price": Decimal("38900.00"),
                    "currency": Product.Currency.RUB,
                    "stock": 16,
                    "release_date": date(2024, 6, 18),
                    "network_node": nodes["retail_1"],
                    "image_url": "",
                },
                # Warehouse / Logistics
                {
                    "name": "RFID-сканер Warehouse Scan",
                    "model": "RF-510",
                    "sku": "SKU-KIT-WHS-RFID",
                    "brand": "LogiCore",
                    "category": cats["warehouse_ops"],
                    "description": tagged_description(
                        "Ручной RFID-сканер для складской инвентаризации.",
                        "warehouse",
                        "rfid",
                        "inventory",
                        "logistics",
                    ),
                    "price": Decimal("26990.00"),
                    "currency": Product.Currency.RUB,
                    "stock": 43,
                    "release_date": date(2024, 2, 25),
                    "network_node": nodes["factory_1"],
                    "image_url": "",
                },
                {
                    "name": "Паллетный трекер FleetTag",
                    "model": "FLT-10",
                    "sku": "SKU-KIT-WHS-PLT",
                    "brand": "LogiCore",
                    "category": cats["warehouse_ops"],
                    "description": tagged_description(
                        "Трекер паллет и отгрузок для распределительных центров.",
                        "warehouse",
                        "logistics",
                        "operations",
                    ),
                    "price": Decimal("17990.00"),
                    "currency": Product.Currency.RUB,
                    "stock": 67,
                    "release_date": date(2024, 1, 18),
                    "network_node": nodes["retail_2"],
                    "image_url": "",
                },
                # Retail / Office / Franchise
                {
                    "name": "Набор кассовой инфраструктуры RetailKit",
                    "model": "RTL-KIT-1",
                    "sku": "SKU-KIT-RTL-POS",
                    "brand": "RetailOS",
                    "category": cats["retail_ops"],
                    "description": tagged_description(
                        "POS-терминал, сканер, чековый принтер и платёжный модуль в одном комплекте.",
                        "retail",
                        "payments",
                        "inventory",
                        "starter-kit",
                    ),
                    "price": Decimal("99990.00"),
                    "currency": Product.Currency.RUB,
                    "stock": 22,
                    "release_date": date(2024, 7, 12),
                    "network_node": nodes["retail_4"],
                    "image_url": "",
                },
                {
                    "name": "Офисный комплект Startup Desk",
                    "model": "OFF-ST-5",
                    "sku": "SKU-KIT-OFF-SET",
                    "brand": "WorkGrid",
                    "category": cats["office"],
                    "description": tagged_description(
                        "Комплект для небольшой команды: роутер, мониторы, видеосвязь и периферия.",
                        "office",
                        "startup",
                        "operations",
                    ),
                    "price": Decimal("129000.00"),
                    "currency": Product.Currency.RUB,
                    "stock": 14,
                    "release_date": date(2024, 8, 1),
                    "network_node": nodes["retail_3"],
                    "image_url": "",
                },
                {
                    "name": "Панель франшизы ControlBoard",
                    "model": "FR-CTRL",
                    "sku": "SKU-KIT-FRA-CTRL",
                    "brand": "RetailOS",
                    "category": cats["franchise"],
                    "description": tagged_description(
                        "Инфраструктурный комплект для контроля KPI, камер и остатков по сети точек.",
                        "franchise",
                        "operations",
                        "control-center",
                    ),
                    "price": Decimal("149900.00"),
                    "currency": Product.Currency.RUB,
                    "stock": 8,
                    "release_date": date(2024, 8, 20),
                    "network_node": nodes["factory_3"],
                    "image_url": "",
                },
            ]
        )

        vertical_templates: list[dict[str, Any]] = [
            {
                "vertical": "coffee_shop",
                "prefix": "COF",
                "category": cats["horeca"],
                "base_name": "Кофейная инфраструктура",
                "tags": ("coffee-shop", "horeca", "payments", "inventory"),
                "base_price": Decimal("18000.00"),
                "node": nodes["factory_2"],
            },
            {
                "vertical": "dark_kitchen",
                "prefix": "DK",
                "category": cats["kitchen_infra"],
                "base_name": "Dark Kitchen модуль",
                "tags": ("dark-kitchen", "delivery", "packaging", "operations"),
                "base_price": Decimal("22000.00"),
                "node": nodes["factory_1"],
            },
            {
                "vertical": "restaurant",
                "prefix": "RST",
                "category": cats["kitchen_infra"],
                "base_name": "Ресторанный контур",
                "tags": ("restaurant", "horeca", "inventory", "operations"),
                "base_price": Decimal("26000.00"),
                "node": nodes["retail_1"],
            },
            {
                "vertical": "beauty_salon",
                "prefix": "BEA",
                "category": cats["appointment_systems"],
                "base_name": "Beauty система",
                "tags": ("beauty", "appointments", "operations", "payments"),
                "base_price": Decimal("15000.00"),
                "node": nodes["factory_3"],
            },
            {
                "vertical": "retail_store",
                "prefix": "RTL",
                "category": cats["smart_retail"],
                "base_name": "Smart Retail устройство",
                "tags": ("retail", "pos", "inventory", "security"),
                "base_price": Decimal("21000.00"),
                "node": nodes["retail_4"],
            },
            {
                "vertical": "warehouse",
                "prefix": "WHS",
                "category": cats["warehouse_ops"],
                "base_name": "Warehouse automation",
                "tags": ("warehouse", "rfid", "logistics", "inventory"),
                "base_price": Decimal("24000.00"),
                "node": nodes["factory_1"],
            },
            {
                "vertical": "grocery",
                "prefix": "GRC",
                "category": cats["refrigeration"],
                "base_name": "Grocery контур",
                "tags": ("grocery", "refrigeration", "payments", "inventory"),
                "base_price": Decimal("17000.00"),
                "node": nodes["retail_2"],
            },
            {
                "vertical": "fashion_retail",
                "prefix": "FSH",
                "category": cats["customer_display"],
                "base_name": "Fashion retail модуль",
                "tags": ("fashion", "retail", "display", "operations"),
                "base_price": Decimal("16500.00"),
                "node": nodes["retail_3"],
            },
            {
                "vertical": "electronics_retail",
                "prefix": "ELR",
                "category": cats["retail_security"],
                "base_name": "Electronics retail контур",
                "tags": ("electronics", "retail", "security", "inventory"),
                "base_price": Decimal("23000.00"),
                "node": nodes["factory_2"],
            },
            {
                "vertical": "small_office",
                "prefix": "OFF",
                "category": cats["office"],
                "base_name": "Office infrastructure",
                "tags": ("office", "startup", "networking", "operations"),
                "base_price": Decimal("14000.00"),
                "node": nodes["ie_2"],
            },
            {
                "vertical": "logistics_delivery",
                "prefix": "LOG",
                "category": cats["logistics_systems"],
                "base_name": "Logistics system",
                "tags": ("logistics", "delivery", "tracking", "operations"),
                "base_price": Decimal("20500.00"),
                "node": nodes["factory_3"],
            },
            {
                "vertical": "franchise_ops",
                "prefix": "FRA",
                "category": cats["franchise"],
                "base_name": "Franchise control",
                "tags": ("franchise", "operations", "analytics", "procurement"),
                "base_price": Decimal("27500.00"),
                "node": nodes["retail_1"],
            },
            # --- 16 новых вертикалей (итого 300 товаров) ---
            {
                "vertical": "medical_clinic",
                "prefix": "MED",
                "category": cats["procurement_tools"],
                "base_name": "Медицинский контур",
                "tags": ("medical", "compliance", "inventory", "procurement"),
                "base_price": Decimal("32000.00"),
                "node": nodes["factory_1"],
            },
            {
                "vertical": "auto_service",
                "prefix": "AUT",
                "category": cats["warehouse_ops"],
                "base_name": "Автосервис инфраструктура",
                "tags": ("auto-service", "warehouse", "operations", "payments"),
                "base_price": Decimal("28500.00"),
                "node": nodes["factory_2"],
            },
            {
                "vertical": "sport_gym",
                "prefix": "GYM",
                "category": cats["queue_management"],
                "base_name": "Фитнес-клуб система",
                "tags": ("sport", "gym", "appointments", "payments"),
                "base_price": Decimal("19000.00"),
                "node": nodes["retail_3"],
            },
            {
                "vertical": "pet_shop",
                "prefix": "PET",
                "category": cats["retail_ops"],
                "base_name": "Зоомагазин контур",
                "tags": ("pet-shop", "retail", "inventory", "payments"),
                "base_price": Decimal("16500.00"),
                "node": nodes["retail_2"],
            },
            {
                "vertical": "pharmacy",
                "prefix": "PHR",
                "category": cats["payment_systems"],
                "base_name": "Аптека инфраструктура",
                "tags": ("pharmacy", "compliance", "payments", "inventory"),
                "base_price": Decimal("24000.00"),
                "node": nodes["factory_3"],
            },
            {
                "vertical": "laundry",
                "prefix": "LND",
                "category": cats["cleaning_systems"],
                "base_name": "Прачечная система",
                "tags": ("laundry", "cleaning", "operations", "payments"),
                "base_price": Decimal("18500.00"),
                "node": nodes["ie_1"],
            },
            {
                "vertical": "car_wash",
                "prefix": "CWS",
                "category": cats["retail_security"],
                "base_name": "Автомойка контур",
                "tags": ("car-wash", "security", "payments", "operations"),
                "base_price": Decimal("21500.00"),
                "node": nodes["retail_4"],
            },
            {
                "vertical": "co_working",
                "prefix": "CWK",
                "category": cats["business_networking"],
                "base_name": "Коворкинг инфраструктура",
                "tags": ("co-working", "networking", "office", "startup"),
                "base_price": Decimal("17500.00"),
                "node": nodes["ie_2"],
            },
            {
                "vertical": "childcare",
                "prefix": "CHD",
                "category": cats["appointment_systems"],
                "base_name": "Детский центр система",
                "tags": ("childcare", "appointments", "payments", "operations"),
                "base_price": Decimal("15500.00"),
                "node": nodes["factory_3"],
            },
            {
                "vertical": "hotel",
                "prefix": "HTL",
                "category": cats["customer_display"],
                "base_name": "Гостиница контур",
                "tags": ("hotel", "hospitality", "payments", "display"),
                "base_price": Decimal("29000.00"),
                "node": nodes["retail_1"],
            },
            {
                "vertical": "bar_pub",
                "prefix": "BAR",
                "category": cats["horeca"],
                "base_name": "Бар/паб система",
                "tags": ("bar", "horeca", "payments", "inventory"),
                "base_price": Decimal("20000.00"),
                "node": nodes["factory_2"],
            },
            {
                "vertical": "bakery",
                "prefix": "BKR",
                "category": cats["kitchen_infra"],
                "base_name": "Пекарня инфраструктура",
                "tags": ("bakery", "kitchen", "packaging", "operations"),
                "base_price": Decimal("22500.00"),
                "node": nodes["factory_1"],
            },
            {
                "vertical": "flower_shop",
                "prefix": "FLW",
                "category": cats["retail_ops"],
                "base_name": "Цветочный магазин контур",
                "tags": ("flower-shop", "retail", "refrigeration", "payments"),
                "base_price": Decimal("14500.00"),
                "node": nodes["ie_3"],
            },
            {
                "vertical": "print_shop",
                "prefix": "PRT",
                "category": cats["office"],
                "base_name": "Типография система",
                "tags": ("print", "office", "operations", "procurement"),
                "base_price": Decimal("26000.00"),
                "node": nodes["retail_3"],
            },
            {
                "vertical": "vet_clinic",
                "prefix": "VET",
                "category": cats["appointment_systems"],
                "base_name": "Ветклиника контур",
                "tags": ("vet", "medical", "appointments", "compliance"),
                "base_price": Decimal("23500.00"),
                "node": nodes["factory_2"],
            },
            {
                "vertical": "photo_studio",
                "prefix": "PHT",
                "category": cats["smart_retail"],
                "base_name": "Фотостудия система",
                "tags": ("photo-studio", "creative", "payments", "operations"),
                "base_price": Decimal("18000.00"),
                "node": nodes["ie_1"],
            },
        ]

        for template in vertical_templates:
            for i in range(1, 11):
                suffix = f"{i:02d}"
                sku = f"SKU-{template['prefix']}-{suffix}"
                tier = "budget" if i <= 2 else "standard" if i <= 4 else "premium"
                products_data.append(
                    {
                        "name": f"{template['base_name']} {suffix}",
                        "model": f"{template['prefix']}-M{suffix}",
                        "sku": sku,
                        "brand": "EN Business Systems",
                        "category": template["category"],
                        "description": tagged_description(
                            f"{template['base_name']} для сценария {template['vertical']} (tier={tier}).",
                            *template["tags"],
                            f"tier-{tier}",
                            "starter-kit",
                            "procurement",
                        ),
                        "price": template["base_price"] + Decimal(i * 1500),
                        "currency": Product.Currency.RUB,
                        "stock": 10 + i * 4,
                        "release_date": date(2024, min(12, i + 1), min(28, 3 + i)),
                        "network_node": template["node"],
                        "image_url": "",
                    }
                )

        products = []
        for p_data in products_data:
            products.append(Product.objects.create(**p_data))

        self.stdout.write(f"  Создано продуктов: {len(products)}")
        return products

    def _create_inventory(
        self,
        nodes: dict[str, NetworkNode],
        products: list[Product],
    ) -> None:
        """Создаёт записи остатков на нескольких складах."""
        # Флагманский смартфон есть на двух складах
        inv1 = Inventory.objects.create(
            node=nodes["retail_1"],
            product=products[0],
            quantity=15,
            min_stock_level=5,
        )
        StockMovement.objects.create(
            inventory=inv1,
            movement_type=StockMovement.MovementType.IN,
            quantity=15,
            note="Начальный завоз",
        )

        inv2 = Inventory.objects.create(
            node=nodes["retail_2"],
            product=products[0],
            quantity=3,
            min_stock_level=5,
        )
        StockMovement.objects.create(
            inventory=inv2,
            movement_type=StockMovement.MovementType.IN,
            quantity=10,
            note="Начальный завоз",
        )
        StockMovement.objects.create(
            inventory=inv2,
            movement_type=StockMovement.MovementType.OUT,
            quantity=-7,
            note="Продажи за неделю",
        )

        # Наушники — низкий остаток
        inv3 = Inventory.objects.create(
            node=nodes["retail_3"],
            product=products[3],
            quantity=2,
            min_stock_level=10,
        )
        StockMovement.objects.create(
            inventory=inv3,
            movement_type=StockMovement.MovementType.IN,
            quantity=20,
            note="Начальный завоз",
        )
        StockMovement.objects.create(
            inventory=inv3,
            movement_type=StockMovement.MovementType.OUT,
            quantity=-18,
            note="Продажи",
        )

        # Роутеры
        inv4 = Inventory.objects.create(
            node=nodes["retail_3"],
            product=products[8],
            quantity=12,
            min_stock_level=5,
        )
        StockMovement.objects.create(
            inventory=inv4,
            movement_type=StockMovement.MovementType.IN,
            quantity=12,
            note="Начальный завоз",
        )

        self.stdout.write("  Создано записей остатков: 4, движений: 6")

    def _create_orders(
        self,
        nodes: dict[str, NetworkNode],
        products: list[Product],
    ) -> None:
        """Создаёт демо-заказы разных статусов."""
        order1 = Order.objects.create(
            seller_node=nodes["retail_1"],
            status=Order.Status.DELIVERED,
            total_amount=Decimal("79990.00"),
            currency=Order.Currency.RUB,
            note="Доставка по Москве",
        )
        OrderItem.objects.create(
            order=order1,
            product=products[0],
            quantity=1,
            unit_price=Decimal("79990.00"),
        )

        order2 = Order.objects.create(
            seller_node=nodes["retail_2"],
            status=Order.Status.CONFIRMED,
            total_amount=Decimal("44980.00"),
            currency=Order.Currency.RUB,
        )
        OrderItem.objects.create(
            order=order2,
            product=products[2],
            quantity=1,
            unit_price=Decimal("29990.00"),
        )
        OrderItem.objects.create(
            order=order2,
            product=products[3],
            quantity=1,
            unit_price=Decimal("14990.00"),
        )

        order3 = Order.objects.create(
            seller_node=nodes["retail_3"],
            status=Order.Status.DELIVERED,
            total_amount=Decimal("33960.00"),
            currency=Order.Currency.RUB,
            note="Самовывоз из СПб",
        )
        OrderItem.objects.create(
            order=order3,
            product=products[8],
            quantity=1,
            unit_price=Decimal("7990.00"),
        )
        OrderItem.objects.create(
            order=order3,
            product=products[6],
            quantity=2,
            unit_price=Decimal("9990.00"),
        )
        OrderItem.objects.create(
            order=order3,
            product=products[4],
            quantity=1,
            unit_price=Decimal("24990.00") - Decimal("19000.00"),  # промо
        )

        # Дополнительные заказы по остальным узлам — чтобы график «Выручка по
        # узлам (топ-8)» имел осмысленные данные на демо.
        extra_orders = [
            # (seller_node, status, items: [(product_idx, qty, unit_price)])
            (
                "factory_1",
                Order.Status.DELIVERED,
                "Оптовая поставка ноутбуков",
                [(1, 5, Decimal("55000.00"))],
            ),
            (
                "factory_2",
                Order.Status.CONFIRMED,
                "Партия планшетов в розничную сеть",
                [(2, 8, Decimal("27500.00")), (3, 10, Decimal("13500.00"))],
            ),
            (
                "factory_3",
                Order.Status.DELIVERED,
                "Часы для корпоративного клиента",
                [(4, 4, Decimal("23000.00"))],
            ),
            (
                "retail_4",
                Order.Status.CONFIRMED,
                "Заказ для дилера",
                [(5, 1, Decimal("84990.00")), (7, 3, Decimal("3700.00"))],
            ),
            (
                "ie_1",
                Order.Status.DELIVERED,
                "ИП Иванов: розничный заказ",
                [(7, 2, Decimal("3990.00")), (4, 1, Decimal("24990.00"))],
            ),
            (
                "ie_2",
                Order.Status.CONFIRMED,
                "ИП Петров: веб-камеры для офиса",
                [(9, 6, Decimal("4500.00"))],
            ),
            (
                "ie_3",
                Order.Status.DELIVERED,
                "ИП Сидорова: смартфон + наушники",
                [(0, 1, Decimal("75000.00")), (3, 1, Decimal("14990.00"))],
            ),
        ]

        extra_count = 0
        item_count = 4  # уже создано в order1..order3
        for node_key, status_value, note, items in extra_orders:
            total = sum(qty * price for _, qty, price in items)
            order = Order.objects.create(
                seller_node=nodes[node_key],
                status=status_value,
                total_amount=total,
                currency=Order.Currency.RUB,
                note=note,
            )
            for product_idx, qty, price in items:
                OrderItem.objects.create(
                    order=order,
                    product=products[product_idx],
                    quantity=qty,
                    unit_price=price,
                )
                item_count += 1
            extra_count += 1

        self.stdout.write(
            f"  Создано заказов: {3 + extra_count}, позиций: {item_count}"
        )

    def _create_return_requests(
        self,
        nodes: dict[str, NetworkNode],
        products: list[Product],
    ) -> None:
        """Создаёт демо-заявки на возврат."""
        ReturnRequest.objects.create(
            product=products[0],
            node=nodes["retail_1"],
            reason=ReturnRequest.Reason.DEFECT,
            status=ReturnRequest.Status.PENDING,
            description="Телефон не включается после распаковки. Экран не реагирует на прикосновения.",
        )
        ReturnRequest.objects.create(
            product=products[3],
            node=nodes["retail_2"],
            reason=ReturnRequest.Reason.NOT_AS_DESCRIBED,
            status=ReturnRequest.Status.APPROVED,
            description="Заявленное время работы 30 часов — реально держит 15 часов.",
            resolution_note="Проверка подтверждена. Одобрен возврат или обмен.",
        )
        ReturnRequest.objects.create(
            product=products[2],
            node=nodes["retail_3"],
            reason=ReturnRequest.Reason.CHANGED_MIND,
            status=ReturnRequest.Status.REJECTED,
            description="Не подошёл размер экрана, хочу меньше.",
            resolution_note="Возврат отклонён: товар в исправном состоянии, прошло 14 дней.",
        )

        self.stdout.write("  Создано заявок на возврат: 3")

    def _create_organizations(self) -> dict[str, Organization]:
        """Создаёт демо-организации с реалистичными ИНН/КПП и адресами."""
        org_alfa = Organization.objects.create(
            name='ООО "Альфа-Электроникс"',
            inn=DEMO_ORGANIZATION_INNS[0],
            kpp="770701001",
            legal_address="123022, г. Москва, ул. Красная Пресня, д. 24, оф. 501",
            contact_person="Смирнов Алексей Викторович",
            contact_email="procurement@alfa-electronics.demo",
            contact_phone="+7 (495) 123-45-67",
        )
        org_beta = Organization.objects.create(
            name='АО "БетаТрейд"',
            inn=DEMO_ORGANIZATION_INNS[1],
            kpp="772801001",
            legal_address="190000, г. Санкт-Петербург, Невский пр-т, д. 88, лит. А, пом. 12Н",
            contact_person="Фёдорова Мария Сергеевна",
            contact_email="b2b@betatrade.demo",
            contact_phone="+7 (812) 987-65-43",
        )
        org_gamma = Organization.objects.create(
            name='ООО "Гамма-Снаб"',
            inn=DEMO_ORGANIZATION_INNS[2],
            kpp="782501001",
            legal_address="620014, г. Екатеринбург, ул. Малышева, д. 51, оф. 1207",
            contact_person="Кузнецов Дмитрий Олегович",
            contact_email="orders@gamma-snab.demo",
            contact_phone="+7 (343) 222-11-00",
        )

        self.stdout.write("  Создано организаций: 3")
        return {
            "alfa": org_alfa,
            "beta": org_beta,
            "gamma": org_gamma,
        }

    def _create_demo_users(
        self,
        organizations: dict[str, Organization],
        nodes: dict[str, NetworkNode],
    ) -> dict[str, Any]:
        """Создаёт демо-пользователей B2B, CUSTOMER, EMPLOYEE и ADMIN."""
        b2b_user_alfa = User.objects.create_user(
            username=DEMO_USERNAMES[0],
            email="alexey.smirnov@alfa-electronics.demo",
            password="demo-password-123",
            first_name="Алексей",
            last_name="Смирнов",
        )
        # post_save сигнал уже создал UserProfile со значениями по умолчанию;
        # обновляем тип аккаунта и привязку к организации.
        UserProfile.objects.filter(user=b2b_user_alfa).update(
            account_type=UserProfile.AccountType.B2B,
            organization=organizations["alfa"],
            phone="+7 (495) 123-45-67",
        )

        b2b_user_beta = User.objects.create_user(
            username=DEMO_USERNAMES[1],
            email="maria.fedorova@betatrade.demo",
            password="demo-password-123",
            first_name="Мария",
            last_name="Фёдорова",
        )
        UserProfile.objects.filter(user=b2b_user_beta).update(
            account_type=UserProfile.AccountType.B2B,
            organization=organizations["beta"],
            phone="+7 (812) 987-65-43",
        )

        # Розничный покупатель — AccountType.CUSTOMER (физлицо, без организации).
        customer_user = User.objects.create_user(
            username=DEMO_USERNAMES[2],
            email="ivan.petrov@example.demo",
            password="demo-password-123",
            first_name="Иван",
            last_name="Петров",
        )
        UserProfile.objects.filter(user=customer_user).update(
            account_type=UserProfile.AccountType.CUSTOMER,
            phone="+7 (916) 333-22-11",
        )

        # Сотрудник узла сети — AccountType.EMPLOYEE, привязан к орг. "Гамма-Снаб"
        # и узлу сети "ЭлектроМаркет" (retail_1).
        employee_user = User.objects.create_user(
            username=DEMO_USERNAMES[3],
            email="dmitry.kuznetsov@gamma-snab.demo",
            password="demo-password-123",
            first_name="Дмитрий",
            last_name="Кузнецов",
            is_staff=True,
        )
        UserProfile.objects.filter(user=employee_user).update(
            account_type=UserProfile.AccountType.EMPLOYEE,
            organization=organizations["gamma"],
            node=nodes["retail_1"],
            phone="+7 (343) 222-11-00",
        )

        # Администратор платформы — AccountType.ADMIN.
        # Сигнал post_save автоматически устанавливает account_type=ADMIN при is_staff=True,
        # поэтому отдельный update() нужен только для дополнительных полей профиля.
        admin_user = User.objects.create_user(
            username=DEMO_USERNAMES[4],
            email="admin@electrotech.demo",
            password="demo-password-123",
            first_name="Платформ",
            last_name="Администратор",
            is_staff=True,
        )
        UserProfile.objects.filter(user=admin_user).update(
            account_type=UserProfile.AccountType.ADMIN,
            phone="+7 (495) 000-00-00",
        )

        # Pre-enable 2FA для B2B и EMPLOYEE: эти роли блокируются Requires2FA
        # permission на /api/v1/me/ и связанных эндпоинтах. Чтобы демо-стенд
        # работал «из коробки» без ручной настройки TOTP-приложения, создаём
        # подтверждённое TOTPDevice и взводим флаг two_factor_enabled.
        # otpauth-URL пишется в stdout — пользователь может импортировать его
        # в Google Authenticator / Яндекс.Ключ для реального входа через 2FA.
        self.stdout.write("\n  Pre-enabling 2FA для B2B/EMPLOYEE демо-юзеров:")
        for user in (b2b_user_alfa, b2b_user_beta, employee_user):
            device = TOTPDevice.objects.create(
                user=user,
                name="demo-2fa",
                confirmed=True,
            )
            UserProfile.objects.filter(user=user).update(two_factor_enabled=True)
            self.stdout.write(f"    {user.username}: {device.config_url}")

        self.stdout.write(
            "  Создано пользователей: 5 (2 B2B, 1 CUSTOMER, 1 EMPLOYEE, 1 ADMIN)"
        )
        return {
            "b2b_alfa": b2b_user_alfa,
            "b2b_beta": b2b_user_beta,
            "customer": customer_user,
            "employee": employee_user,
            "admin": admin_user,
        }

    def _create_rfqs(
        self,
        nodes: dict[str, NetworkNode],
        products: list[Product],
        organizations: dict[str, Organization],
        users: dict[str, Any],
    ) -> None:
        """Создаёт демо-заявки на закупку (RFQ) в разных статусах."""
        # products indices (from _create_products):
        # 0 - Смартфон Galaxy Pro (factory_1, stock=45)
        # 1 - Ноутбук UltraBook   (factory_1, stock=20)
        # 2 - Планшет TabMax      (factory_2, stock=35)
        # 3 - Наушники SoundPro   (factory_2, stock=80)
        # 4 - Умные часы WatchX   (factory_3, stock=25)
        # 5 - Телевизор ViewMax   (retail_1,  stock=10)
        # 6 - Колонка BassBox     (retail_2,  stock=60)
        # 7 - Фитнес-браслет      (ie_1,      stock=120)
        # 8 - Роутер NetSpeed     (retail_3,  stock=40)
        # 9 - Веб-камера CamHD    (ie_2,      stock=55)

        sku_to_product = {p.sku: p for p in products if p.sku}

        # RFQ 1: DRAFT — «Альфа-Электроникс» хочет купить смартфоны и ноутбуки у «ЭлектроТех Завод»
        rfq_draft = RFQ.objects.create(
            supplier_node=nodes["factory_1"],
            buyer_org=organizations["alfa"],
            buyer_user=users["b2b_alfa"],
            status=RFQ.Status.DRAFT,
            note="Просим предоставить коммерческое предложение на партию смартфонов и ноутбуков для корпоративного парка.",
        )
        RFQItem.objects.create(
            rfq=rfq_draft,
            product=products[0],
            quantity=10,
            unit_price=Decimal("72000.00"),
            note="Корпоративная скидка от 10 единиц",
        )
        RFQItem.objects.create(
            rfq=rfq_draft,
            product=products[1],
            quantity=5,
            unit_price=Decimal("54000.00"),
            note="Intel Core i5, 16 ГБ RAM, SSD 512 ГБ",
        )

        # RFQ 2: SUBMITTED — «БетаТрейд» отправила заявку на планшеты и наушники в «ТехноПром»
        rfq_submitted = RFQ.objects.create(
            supplier_node=nodes["factory_2"],
            buyer_org=organizations["beta"],
            buyer_user=users["b2b_beta"],
            status=RFQ.Status.SUBMITTED,
            note="Плановая закупка к началу учебного сезона. Срок поставки — до 1 августа.",
        )
        RFQItem.objects.create(
            rfq=rfq_submitted,
            product=products[2],
            quantity=20,
            unit_price=Decimal("26500.00"),
            note="Ожидаем оптовую цену при объёме от 20 шт.",
        )
        RFQItem.objects.create(
            rfq=rfq_submitted,
            product=products[3],
            quantity=30,
            unit_price=Decimal("13000.00"),
            note="Для корпоративного использования в call-центре",
        )

        # RFQ 3: ACCEPTED — «БетаТрейд» получила подтверждение на умные часы и колонки от «Digital Factory»
        rfq_accepted = RFQ.objects.create(
            supplier_node=nodes["factory_3"],
            buyer_org=organizations["beta"],
            buyer_user=users["b2b_beta"],
            status=RFQ.Status.ACCEPTED,
            note="Партия умных часов для корпоративного подарочного фонда.",
            supplier_note="Подтверждаем наличие и готовность к отгрузке в течение 5 рабочих дней. "
            "Счёт будет выставлен отдельно.",
        )
        RFQItem.objects.create(
            rfq=rfq_accepted,
            product=products[4],
            quantity=15,
            unit_price=Decimal("22000.00"),
            note="Гравировка логотипа за отдельную плату",
        )
        RFQItem.objects.create(
            rfq=rfq_accepted,
            product=products[6],
            quantity=10,
            unit_price=Decimal("8900.00"),
            note="Колонки для переговорных комнат",
        )

        # RFQ 4: SUBMITTED — набор для запуска кофейни
        rfq_coffee = RFQ.objects.create(
            supplier_node=nodes["factory_2"],
            buyer_org=organizations["alfa"],
            buyer_user=users["b2b_alfa"],
            status=RFQ.Status.SUBMITTED,
            note="Запуск новой кофейни: нужен комплект POS + кофемашина + гриндер.",
        )
        for sku, qty, unit_price, note in (
            ("SKU-KIT-COF-POS", 2, Decimal("43990.00"), "POS инфраструктура и чековый контур"),
            ("SKU-KIT-COF-ESP", 1, Decimal("179000.00"), "Эспрессо-машина в барный контур"),
            ("SKU-KIT-COF-GRD", 2, Decimal("49990.00"), "Гриндеры под две рабочие станции"),
        ):
            product = sku_to_product.get(sku)
            if product is None:
                continue
            RFQItem.objects.create(
                rfq=rfq_coffee,
                product=product,
                quantity=qty,
                unit_price=unit_price,
                note=note,
            )

        self.stdout.write(
            "  Создано RFQ: 4 (DRAFT / SUBMITTED / ACCEPTED), позиций RFQ: 9"
        )

    def _print_credentials_summary(self) -> None:
        """Печатает сводку учётных данных демо-пользователей."""
        demo_password = "demo-password-123"
        separator = "=" * 60
        self.stdout.write(self.style.SUCCESS(separator))
        self.stdout.write(self.style.SUCCESS("  ДЕМО-УЧЁТНЫЕ ДАННЫЕ"))
        self.stdout.write(self.style.SUCCESS(separator))

        rows = [
            ("demo_b2b_alfa",   "B2B",      'ООО "Альфа-Электроникс"'),
            ("demo_b2b_beta",   "B2B",      'АО "БетаТрейд"'),
            ("demo_customer",   "CUSTOMER", "—"),
            ("demo_employee",   "EMPLOYEE", 'ООО "Гамма-Снаб" / ЭлектроМаркет'),
            ("demo_admin",      "ADMIN",    "—"),
        ]

        for username, role, org in rows:
            self.stdout.write(
                f"  {username:<20} | {role:<10} | {org}"
            )

        self.stdout.write(self.style.SUCCESS(separator))
        self.stdout.write(f"  Пароль для всех: {demo_password}")
        self.stdout.write(
            self.style.WARNING(
                "  ⚠ Эти учётные данные предназначены только для демонстрации.\n"
                "    Никогда не используйте их в production-окружении!"
            )
        )
        self.stdout.write(self.style.SUCCESS(separator))
