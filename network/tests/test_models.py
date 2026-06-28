"""
Тесты моделей приложения network.

Проверяют создание, валидацию, расчёт иерархии
и защиту от циклических зависимостей.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError

from django.contrib.auth.models import User
from django.utils import timezone

from network.models import (
    Category,
    Inventory,
    LoginAudit,
    NetworkNode,
    Order,
    OrderItem,
    Product,
    ReturnRequest,
    StockMovement,
    UserProfile,
)
from django.db.models.signals import post_save

from network.tests.factories import (
    FactoryNodeFactory,
    IndividualEntrepreneurFactory,
    ProductFactory,
    RetailNetworkFactory,
    UserFactory,
)


@pytest.mark.django_db
class TestNetworkNodeModel:
    """Тесты модели NetworkNode."""

    def test_create_factory(self) -> None:
        """Тест создания завода."""
        factory_node = FactoryNodeFactory()
        assert factory_node.node_type == NetworkNode.NodeType.FACTORY  # type: ignore[attr-defined]
        assert factory_node.hierarchy_level == 0  # type: ignore[attr-defined]
        assert factory_node.supplier is None  # type: ignore[attr-defined]

    def test_create_retail_network(self) -> None:
        """Тест создания розничной сети."""
        retail = RetailNetworkFactory()
        assert retail.node_type == NetworkNode.NodeType.RETAIL_NETWORK  # type: ignore[attr-defined]
        assert retail.hierarchy_level == 1  # type: ignore[attr-defined]
        assert retail.supplier is not None  # type: ignore[attr-defined]

    def test_create_individual_entrepreneur(self) -> None:
        """Тест создания ИП."""
        ie = IndividualEntrepreneurFactory()
        assert ie.node_type == NetworkNode.NodeType.INDIVIDUAL_ENTREPRENEUR  # type: ignore[attr-defined]
        assert ie.hierarchy_level == 1  # type: ignore[attr-defined]
        assert ie.supplier is not None  # type: ignore[attr-defined]

    def test_hierarchy_level_calculation(self) -> None:
        """Тест автоматического расчёта уровня иерархии."""
        factory_node = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory_node)
        ie = IndividualEntrepreneurFactory(supplier=retail)

        assert factory_node.hierarchy_level == 0  # type: ignore[attr-defined]
        assert retail.hierarchy_level == 1  # type: ignore[attr-defined]
        assert ie.hierarchy_level == 2  # type: ignore[attr-defined]

    def test_factory_cannot_have_supplier(self) -> None:
        """Тест: завод не может иметь поставщика."""
        other_factory = FactoryNodeFactory()
        with pytest.raises(ValidationError, match="Завод не может иметь поставщика"):
            FactoryNodeFactory(supplier=other_factory)

    def test_retail_must_have_supplier(self) -> None:
        """Тест: розничная сеть должна иметь поставщика."""
        with pytest.raises(ValidationError, match="должны иметь поставщика"):
            RetailNetworkFactory(supplier=None)

    def test_ie_must_have_supplier(self) -> None:
        """Тест: ИП должен иметь поставщика."""
        with pytest.raises(ValidationError, match="должны иметь поставщика"):
            IndividualEntrepreneurFactory(supplier=None)

    def test_circular_dependency_protection(self) -> None:
        """Тест защиты от циклических зависимостей."""
        factory_node = FactoryNodeFactory()
        retail_1 = RetailNetworkFactory(supplier=factory_node)
        retail_2 = RetailNetworkFactory(supplier=retail_1)

        with pytest.raises(ValidationError, match="циклическая зависимость"):
            retail_1.supplier = retail_2  # type: ignore[assignment]
            retail_1.save()  # type: ignore[attr-defined]

    def test_self_reference_protection(self) -> None:
        """Тест защиты от ссылки на самого себя."""
        factory_node = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory_node)

        with pytest.raises(ValidationError, match="циклическая зависимость"):
            retail.supplier = retail  # type: ignore[assignment]
            retail.save()  # type: ignore[attr-defined]

    def test_str_representation(self) -> None:
        """Тест строкового представления модели."""
        factory_node = FactoryNodeFactory(name="Тестовый завод")
        assert "Тестовый завод" in str(factory_node)
        assert "Завод" in str(factory_node)

    def test_debt_default_value(self) -> None:
        """Тест значения задолженности по умолчанию."""
        factory_node = FactoryNodeFactory()
        assert factory_node.debt == Decimal("0.00")  # type: ignore[attr-defined]

    def test_debt_with_value(self) -> None:
        """Тест задолженности с указанным значением."""
        retail = RetailNetworkFactory(debt=Decimal("15000.50"))
        assert retail.debt == Decimal("15000.50")  # type: ignore[attr-defined]

    def test_ordering(self) -> None:
        """Тест сортировки по уровню иерархии и названию."""
        factory_node = FactoryNodeFactory(name="ААА Завод")
        RetailNetworkFactory(name="БББ Сеть", supplier=factory_node)

        nodes = list(NetworkNode.objects.all())
        assert nodes[0].hierarchy_level <= nodes[-1].hierarchy_level

    def test_deep_hierarchy(self) -> None:
        """Тест глубокой иерархии (3 уровня)."""
        factory_node = FactoryNodeFactory()
        retail_1 = RetailNetworkFactory(supplier=factory_node)
        retail_2 = RetailNetworkFactory(supplier=retail_1)
        ie = IndividualEntrepreneurFactory(supplier=retail_2)

        assert factory_node.hierarchy_level == 0  # type: ignore[attr-defined]
        assert retail_1.hierarchy_level == 1  # type: ignore[attr-defined]
        assert retail_2.hierarchy_level == 2  # type: ignore[attr-defined]
        assert ie.hierarchy_level == 3  # type: ignore[attr-defined]

    def test_hierarchy_level_circular_visited_protection(self) -> None:
        """Тест: calculate_hierarchy_level корректно обрабатывает циклическую ссылку через visited."""
        from unittest.mock import PropertyMock, patch

        from network.services.hierarchy import calculate_hierarchy_level

        factory_node = FactoryNodeFactory()
        retail = RetailNetworkFactory(supplier=factory_node)

        with patch.object(type(factory_node), "supplier", new_callable=PropertyMock) as mock_supplier:
            mock_supplier.return_value = retail
            level = calculate_hierarchy_level(retail)  # type: ignore[arg-type]
            assert level >= 1


@pytest.mark.django_db
class TestProductModel:
    """Тесты модели Product."""

    def test_create_product(self) -> None:
        """Тест создания продукта."""
        product = ProductFactory()
        assert product.pk is not None  # type: ignore[attr-defined]
        assert product.name is not None  # type: ignore[attr-defined]
        assert product.network_node is not None  # type: ignore[attr-defined]

    def test_str_representation(self) -> None:
        """Тест строкового представления продукта."""
        product = ProductFactory(name="Смартфон", model="SM-100")
        assert str(product) == "Смартфон (SM-100)"

    def test_product_belongs_to_node(self) -> None:
        """Тест связи продукта с узлом сети."""
        factory_node = FactoryNodeFactory()
        product = ProductFactory(network_node=factory_node)
        assert product.network_node == factory_node
        assert product in factory_node.products.all()  # type: ignore[attr-defined]

    def test_product_cascade_delete(self) -> None:
        """Тест каскадного удаления продуктов при удалении узла."""
        factory_node = FactoryNodeFactory()
        ProductFactory(network_node=factory_node)
        ProductFactory(network_node=factory_node)

        node_pk = factory_node.pk  # type: ignore[attr-defined]
        assert Product.objects.filter(network_node_id=node_pk).count() == 2
        factory_node.delete()  # type: ignore[attr-defined]
        assert Product.objects.filter(network_node_id=node_pk).count() == 0


@pytest.mark.django_db
class TestCategoryStrMethods:
    """Тесты __str__ и full_path категорий."""

    def test_str(self) -> None:
        cat = Category.objects.create(name="Электроника", slug="elektronika")
        assert str(cat) == "Электроника"

    def test_full_path_no_parent(self) -> None:
        cat = Category.objects.create(name="Электроника", slug="elektronika")
        assert cat.full_path == "Электроника"

    def test_full_path_with_parent(self) -> None:
        parent = Category.objects.create(name="Электроника", slug="elektronika")
        child = Category.objects.create(name="Смартфоны", slug="smartfony", parent=parent)
        assert child.full_path == "Электроника > Смартфоны"

    def test_full_path_three_levels(self) -> None:
        root = Category.objects.create(name="Техника", slug="tehnika")
        mid = Category.objects.create(name="Электроника", slug="el", parent=root)
        leaf = Category.objects.create(name="Смартфоны", slug="sp", parent=mid)
        assert leaf.full_path == "Техника > Электроника > Смартфоны"


@pytest.mark.django_db
class TestOrderStrMethod:
    """Тест __str__ заказа."""

    def test_str(self) -> None:
        node = FactoryNodeFactory(name="Завод А")
        order = Order.objects.create(seller_node=node, status=Order.Status.PENDING)
        expected = f"Заказ #{order.pk} — Завод А (PENDING)"
        assert str(order) == expected


@pytest.mark.django_db
class TestOrderItemStrMethods:
    """Тесты __str__ и line_total позиции заказа."""

    def test_str(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(name="Ноутбук", network_node=node)
        order = Order.objects.create(seller_node=node)
        item = OrderItem.objects.create(order=order, product=product, quantity=3, unit_price=Decimal("1000.00"))
        assert str(item) == "Ноутбук × 3"

    def test_line_total(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(network_node=node)
        order = Order.objects.create(seller_node=node)
        item = OrderItem.objects.create(order=order, product=product, quantity=2, unit_price=Decimal("500.00"))
        assert item.line_total == Decimal("1000.00")


@pytest.mark.django_db
class TestInventoryStrMethod:
    """Тест __str__ остатка на складе."""

    def test_str(self) -> None:
        node = FactoryNodeFactory(name="Склад X")
        product = ProductFactory(name="Планшет", network_node=node)
        inv = Inventory.objects.create(node=node, product=product, quantity=42)
        assert str(inv) == "Склад X / Планшет: 42 шт."


@pytest.mark.django_db
class TestStockMovementStrMethod:
    """Тест __str__ движения товара."""

    def test_str(self) -> None:
        node = FactoryNodeFactory(name="Склад Y")
        product = ProductFactory(name="Монитор", network_node=node)
        inv = Inventory.objects.create(node=node, product=product, quantity=10)
        movement = StockMovement.objects.create(
            inventory=inv,
            movement_type=StockMovement.MovementType.IN,
            quantity=5,
        )
        result = str(movement)
        assert "Поступление" in result
        assert "5" in result


@pytest.mark.django_db
class TestReturnRequestStrMethod:
    """Тест __str__ заявки на возврат."""

    def test_str(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(name="Мышь", network_node=node)
        rr = ReturnRequest.objects.create(
            product=product,
            node=node,
            reason=ReturnRequest.Reason.DEFECT,
            description="Брак",
        )
        result = str(rr)
        assert f"Возврат #{rr.pk}" in result
        assert "Мышь" in result


@pytest.mark.django_db
class TestUserProfileStrMethod:
    """Тест __str__ профиля пользователя."""

    def test_str(self) -> None:
        user = UserFactory(username="testuser_str")
        profile = user.profile  # type: ignore[attr-defined]
        result = str(profile)
        assert "testuser_str" in result


@pytest.mark.django_db
class TestLoginAuditStrMethod:
    """Тесты __str__ журнала аудита входов."""

    def test_str_success_with_user(self) -> None:
        user = UserFactory()
        audit = LoginAudit.objects.create(
            user=user,
            ip_address="127.0.0.1",
            success=True,
            timestamp=timezone.now(),
        )
        result = str(audit)
        assert "[OK]" in result
        assert "127.0.0.1" in result

    def test_str_fail_anonymous(self) -> None:
        audit = LoginAudit.objects.create(
            user=None,
            ip_address="10.0.0.1",
            success=False,
            failure_reason="bad_password",
            timestamp=timezone.now(),
        )
        result = str(audit)
        assert "[FAIL]" in result
        assert "anonymous" in result
        assert "10.0.0.1" in result


@pytest.mark.django_db
class TestUserProfileSignal:
    """Тесты сигнала create_user_profile в network/signals.py."""

    def test_no_duplicate_profile_when_profile_already_exists(self) -> None:
        """Повторная отправка post_save с created=True не создаёт второй профиль."""
        user = UserFactory()
        assert UserProfile.objects.filter(user=user).count() == 1

        post_save.send(sender=User, instance=user, created=True)

        assert UserProfile.objects.filter(user=user).count() == 1
