"""
Тесты ViewSet'ов для каталога: категории и продукты (network.views.catalog).

Покрывают: list, retrieve, create, update, partial_update, delete,
фильтрацию (CategoryFilter, ProductFilter)
и проверки прав доступа (неаутентифицированный → 401).

Используют APITestCase для совместимости с python manage.py test и pytest.

Оптимизация: дорогостоящие объекты (UserFactory, FactoryNodeFactory)
создаются в setUpTestData() один раз на весь класс, а не на каждый тест.
"""

from __future__ import annotations

from typing import cast

from django.contrib.auth.models import User
from rest_framework import status
from rest_framework.test import APITestCase

from network.models import Category, NetworkNode, Product
from network.tests.factories import FactoryNodeFactory, ProductFactory, UserFactory

API_V1 = "/api/v1"


# ---------------------------------------------------------------------------
# CategoryViewSet
# ---------------------------------------------------------------------------


class TestCategoryViewSetList(APITestCase):
    """Тесты операции list для CategoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_list_returns_200(self) -> None:
        response = self.client.get(f"{API_V1}/categories/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_returns_all_categories(self) -> None:
        Category.objects.create(name="Электроника")
        Category.objects.create(name="Бытовая техника")

        response = self.client.get(f"{API_V1}/categories/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 2)

    def test_list_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/categories/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_list_inactive_user_returns_403(self) -> None:
        inactive = UserFactory(is_active=False)
        self.client.force_authenticate(user=inactive)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/categories/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_response_contains_expected_fields(self) -> None:
        Category.objects.create(name="Смартфоны")
        response = self.client.get(f"{API_V1}/categories/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        cat = response.data[0]
        self.assertIn("id", cat)
        self.assertIn("name", cat)
        self.assertIn("slug", cat)


class TestCategoryViewSetRetrieve(APITestCase):
    """Тесты операции retrieve для CategoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_retrieve_returns_200(self) -> None:
        cat = Category.objects.create(name="Ноутбуки")
        response = self.client.get(f"{API_V1}/categories/{cat.pk}/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_retrieve_returns_correct_category(self) -> None:
        cat = Category.objects.create(name="Планшеты")
        response = self.client.get(f"{API_V1}/categories/{cat.pk}/")
        self.assertEqual(response.data["name"], "Планшеты")
        self.assertEqual(response.data["id"], cat.pk)

    def test_retrieve_nonexistent_returns_404(self) -> None:
        response = self.client.get(f"{API_V1}/categories/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_retrieve_unauthenticated_returns_401(self) -> None:
        cat = Category.objects.create(name="Аксессуары")
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/categories/{cat.pk}/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestCategoryViewSetCreate(APITestCase):
    """Тесты операции create для CategoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_create_returns_201(self) -> None:
        response = self.client.post(f"{API_V1}/categories/", {"name": "Новая категория"})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_persists_to_db(self) -> None:
        self.client.post(f"{API_V1}/categories/", {"name": "Хранимая категория"})
        self.assertTrue(Category.objects.filter(name="Хранимая категория").exists())

    def test_create_generates_slug(self) -> None:
        response = self.client.post(f"{API_V1}/categories/", {"name": "Тест слага"})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertNotEqual(response.data["slug"], "")

    def test_create_with_parent(self) -> None:
        parent = Category.objects.create(name="Родительская")
        response = self.client.post(
            f"{API_V1}/categories/",
            {"name": "Дочерняя", "parent": parent.pk},
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_missing_name_returns_400(self) -> None:
        response = self.client.post(f"{API_V1}/categories/", {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.post(f"{API_V1}/categories/", {"name": "X"})
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestCategoryViewSetUpdate(APITestCase):
    """Тесты операций update и partial_update для CategoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_full_update_returns_200(self) -> None:
        cat = Category.objects.create(name="Старое название")
        response = self.client.put(
            f"{API_V1}/categories/{cat.pk}/",
            {"name": "Новое название"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Новое название")

    def test_partial_update_returns_200(self) -> None:
        cat = Category.objects.create(name="Категория для патча")
        response = self.client.patch(
            f"{API_V1}/categories/{cat.pk}/",
            {"description": "Новое описание"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_update_unauthenticated_returns_401(self) -> None:
        cat = Category.objects.create(name="Защищённая категория")
        self.client.force_authenticate(user=None)
        response = self.client.patch(f"{API_V1}/categories/{cat.pk}/", {"name": "X"})
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestCategoryViewSetDelete(APITestCase):
    """Тесты операции destroy для CategoryViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_delete_returns_204(self) -> None:
        cat = Category.objects.create(name="Удаляемая категория")
        response = self.client.delete(f"{API_V1}/categories/{cat.pk}/")
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_removes_from_db(self) -> None:
        cat = Category.objects.create(name="Исчезающая категория")
        pk = cat.pk
        self.client.delete(f"{API_V1}/categories/{pk}/")
        self.assertFalse(Category.objects.filter(pk=pk).exists())

    def test_delete_unauthenticated_returns_401(self) -> None:
        cat = Category.objects.create(name="Защищённая удаляемая")
        self.client.force_authenticate(user=None)
        response = self.client.delete(f"{API_V1}/categories/{cat.pk}/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_delete_nonexistent_returns_404(self) -> None:
        response = self.client.delete(f"{API_V1}/categories/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# ProductViewSet
# ---------------------------------------------------------------------------


class TestProductViewSetList(APITestCase):
    """Тесты операции list для ProductViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_list_returns_200(self) -> None:
        response = self.client.get(f"{API_V1}/products/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_list_returns_all_products(self) -> None:
        ProductFactory()
        ProductFactory()

        response = self.client.get(f"{API_V1}/products/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertGreaterEqual(len(response.data), 2)

    def test_list_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/products/")
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_list_inactive_user_returns_403(self) -> None:
        inactive = UserFactory(is_active=False)
        self.client.force_authenticate(user=inactive)  # type: ignore[arg-type]
        response = self.client.get(f"{API_V1}/products/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_list_response_contains_expected_fields(self) -> None:
        ProductFactory()
        response = self.client.get(f"{API_V1}/products/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        product = response.data[0]
        self.assertIn("id", product)
        self.assertIn("name", product)
        self.assertIn("model", product)
        self.assertIn("release_date", product)


class TestProductViewSetRetrieve(APITestCase):
    """Тесты операции retrieve для ProductViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_retrieve_returns_200(self) -> None:
        product = ProductFactory(name="Тестовый телефон")
        response = self.client.get(f"{API_V1}/products/{product.pk}/")  # type: ignore[attr-defined]
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_retrieve_returns_correct_product(self) -> None:
        product = ProductFactory(name="Уникальный продукт")
        response = self.client.get(f"{API_V1}/products/{product.pk}/")  # type: ignore[attr-defined]
        self.assertEqual(response.data["name"], "Уникальный продукт")
        self.assertEqual(response.data["id"], product.pk)  # type: ignore[attr-defined]

    def test_retrieve_nonexistent_returns_404(self) -> None:
        response = self.client.get(f"{API_V1}/products/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_retrieve_unauthenticated_returns_401(self) -> None:
        product = ProductFactory()
        self.client.force_authenticate(user=None)
        response = self.client.get(f"{API_V1}/products/{product.pk}/")  # type: ignore[attr-defined]
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestProductViewSetCreate(APITestCase):
    """Тесты операции create для ProductViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node = cast(NetworkNode, FactoryNodeFactory())
        cls.category = Category.objects.create(name="Категория продукта")

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def _product_data(self, **overrides: object) -> dict:
        data: dict = {
            "name": "Новый продукт",
            "model": "NP-001",
            "release_date": "2024-01-01",
            "network_node": self.node.pk,  # type: ignore[attr-defined]
            "category": self.category.pk,
        }
        data.update(overrides)
        return data

    def test_create_returns_201(self) -> None:
        response = self.client.post(f"{API_V1}/products/", self._product_data())
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_create_persists_to_db(self) -> None:
        self.client.post(f"{API_V1}/products/", self._product_data(name="Сохранённый продукт"))
        self.assertTrue(Product.objects.filter(name="Сохранённый продукт").exists())

    def test_create_without_category_returns_400(self) -> None:
        data = self._product_data()
        del data["category"]
        response = self.client.post(f"{API_V1}/products/", data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_missing_required_returns_400(self) -> None:
        data = self._product_data()
        del data["name"]
        response = self.client.post(f"{API_V1}/products/", data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_create_unauthenticated_returns_401(self) -> None:
        self.client.force_authenticate(user=None)
        response = self.client.post(f"{API_V1}/products/", self._product_data())
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestProductViewSetUpdate(APITestCase):
    """Тесты операций update и partial_update для ProductViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_full_update_returns_200(self) -> None:
        product = ProductFactory(name="Старый продукт")
        node = product.network_node
        data = {
            "name": "Обновлённый продукт",
            "model": "UP-001",
            "release_date": "2024-06-01",
            "network_node": node.pk,  # type: ignore[attr-defined]
        }
        response = self.client.put(f"{API_V1}/products/{product.pk}/", data)  # type: ignore[attr-defined]
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Обновлённый продукт")

    def test_partial_update_returns_200(self) -> None:
        product = ProductFactory()
        response = self.client.patch(
            f"{API_V1}/products/{product.pk}/",  # type: ignore[attr-defined]
            {"name": "Частично обновлён"},
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["name"], "Частично обновлён")

    def test_update_unauthenticated_returns_401(self) -> None:
        product = ProductFactory()
        self.client.force_authenticate(user=None)
        response = self.client.patch(f"{API_V1}/products/{product.pk}/", {"name": "X"})  # type: ignore[attr-defined]
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )


class TestProductViewSetDelete(APITestCase):
    """Тесты операции destroy для ProductViewSet."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_delete_returns_204(self) -> None:
        product = ProductFactory()
        response = self.client.delete(f"{API_V1}/products/{product.pk}/")  # type: ignore[attr-defined]
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)

    def test_delete_removes_from_db(self) -> None:
        product = ProductFactory()
        pk = product.pk  # type: ignore[attr-defined]
        self.client.delete(f"{API_V1}/products/{pk}/")
        self.assertFalse(Product.objects.filter(pk=pk).exists())

    def test_delete_unauthenticated_returns_401(self) -> None:
        product = ProductFactory()
        self.client.force_authenticate(user=None)
        response = self.client.delete(f"{API_V1}/products/{product.pk}/")  # type: ignore[attr-defined]
        self.assertIn(
            response.status_code,
            (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN),
        )

    def test_delete_nonexistent_returns_404(self) -> None:
        response = self.client.delete(f"{API_V1}/products/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


# ---------------------------------------------------------------------------
# CategoryFilter
# ---------------------------------------------------------------------------


class TestCategoryFilter(APITestCase):
    """Тесты фильтрации для CategoryViewSet (CategoryFilter)."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)

    def test_filter_by_name_returns_matching_category(self) -> None:
        cat_match = Category.objects.create(name="Смартфоны")
        cat_other = Category.objects.create(name="Ноутбуки")

        response = self.client.get(f"{API_V1}/categories/", {"name": "Смарт"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(cat_match.pk, ids)
        self.assertNotIn(cat_other.pk, ids)

    def test_filter_by_name_is_case_insensitive(self) -> None:
        cat_match = Category.objects.create(name="Планшеты")
        cat_other = Category.objects.create(name="Аксессуары")

        response = self.client.get(f"{API_V1}/categories/", {"name": "планшет"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(cat_match.pk, ids)
        self.assertNotIn(cat_other.pk, ids)

    def test_filter_root_only_excludes_child_categories(self) -> None:
        parent = Category.objects.create(name="Электроника")
        child = Category.objects.create(name="Телефоны", parent=parent)

        response = self.client.get(f"{API_V1}/categories/", {"root_only": "true"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(parent.pk, ids)
        self.assertNotIn(child.pk, ids)

    def test_filter_by_parent_returns_only_children_of_given_parent(self) -> None:
        parent_a = Category.objects.create(name="Электроника")
        parent_b = Category.objects.create(name="Одежда")
        child_a = Category.objects.create(name="Телефоны", parent=parent_a)
        child_b = Category.objects.create(name="Футболки", parent=parent_b)

        response = self.client.get(f"{API_V1}/categories/", {"parent": parent_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(child_a.pk, ids)
        self.assertNotIn(child_b.pk, ids)


# ---------------------------------------------------------------------------
# ProductFilter
# ---------------------------------------------------------------------------


class TestProductFilter(APITestCase):
    """Тесты фильтрации для ProductViewSet (ProductFilter)."""

    @classmethod
    def setUpTestData(cls) -> None:
        cls.user = cast(User, UserFactory(is_active=True))
        cls.node_a = cast(NetworkNode, FactoryNodeFactory())
        cls.node_b = cast(NetworkNode, FactoryNodeFactory())

    def setUp(self) -> None:
        self.client.force_authenticate(user=self.user)
        self.node_a = cast(NetworkNode, FactoryNodeFactory())
        self.node_b = cast(NetworkNode, FactoryNodeFactory())

    def test_filter_by_network_node_returns_only_matching_products(self) -> None:
        prod_a = ProductFactory(name="Продукт узла A", network_node=self.node_a)
        prod_b = ProductFactory(name="Продукт узла B", network_node=self.node_b)

        response = self.client.get(f"{API_V1}/products/", {"network_node": self.node_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(prod_a.pk, ids)
        self.assertNotIn(prod_b.pk, ids)

    def test_filter_by_name_returns_matching_product(self) -> None:
        prod_laptop = ProductFactory(name="Ноутбук Pro", network_node=self.node_a)
        prod_phone = ProductFactory(name="Смартфон Lite", network_node=self.node_a)

        response = self.client.get(f"{API_V1}/products/", {"name": "Ноутбук"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(prod_laptop.pk, ids)
        self.assertNotIn(prod_phone.pk, ids)

    def test_filter_by_category_returns_only_matching_products(self) -> None:
        cat_a = Category.objects.create(name="Ноутбуки")
        cat_b = Category.objects.create(name="Телефоны")
        prod_a = ProductFactory(name="Ноутбук", network_node=self.node_a, category=cat_a)
        prod_b = ProductFactory(name="Телефон", network_node=self.node_a, category=cat_b)

        response = self.client.get(f"{API_V1}/products/", {"category": cat_a.pk})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(prod_a.pk, ids)
        self.assertNotIn(prod_b.pk, ids)

    def test_filter_in_stock_excludes_out_of_stock_products(self) -> None:
        prod_available = ProductFactory(name="В наличии", network_node=self.node_a, stock=5)
        prod_empty = ProductFactory(name="Нет в наличии", network_node=self.node_a, stock=0)

        response = self.client.get(f"{API_V1}/products/", {"in_stock": "true"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(prod_available.pk, ids)
        self.assertNotIn(prod_empty.pk, ids)

    def test_filter_in_stock_false_returns_all_products(self) -> None:
        prod_available = ProductFactory(name="Есть на складе", network_node=self.node_a, stock=3)
        prod_empty = ProductFactory(name="Склад пуст", network_node=self.node_a, stock=0)

        response = self.client.get(f"{API_V1}/products/", {"in_stock": "false"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(prod_available.pk, ids)
        self.assertIn(prod_empty.pk, ids)

    def test_filter_price_min_excludes_cheaper_products(self) -> None:
        prod_cheap = ProductFactory(name="Дешёвый товар", network_node=self.node_a, price="500.00")
        prod_mid = ProductFactory(name="Средний товар", network_node=self.node_a, price="1000.00")
        prod_expensive = ProductFactory(name="Дорогой товар", network_node=self.node_a, price="5000.00")

        response = self.client.get(f"{API_V1}/products/", {"price_min": "1000"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(prod_cheap.pk, ids)
        self.assertIn(prod_mid.pk, ids)
        self.assertIn(prod_expensive.pk, ids)

    def test_filter_price_max_excludes_more_expensive_products(self) -> None:
        prod_cheap = ProductFactory(name="Бюджетный товар", network_node=self.node_a, price="300.00")
        prod_mid = ProductFactory(name="Умеренный товар", network_node=self.node_a, price="2000.00")
        prod_expensive = ProductFactory(name="Люкс товар", network_node=self.node_a, price="9999.00")

        response = self.client.get(f"{API_V1}/products/", {"price_max": "2000"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(prod_cheap.pk, ids)
        self.assertIn(prod_mid.pk, ids)
        self.assertNotIn(prod_expensive.pk, ids)

    def test_filter_price_range_returns_only_products_within_range(self) -> None:
        prod_below = ProductFactory(name="Ниже диапазона", network_node=self.node_a, price="100.00")
        prod_in_range = ProductFactory(name="В диапазоне", network_node=self.node_a, price="750.00")
        prod_above = ProductFactory(name="Выше диапазона", network_node=self.node_a, price="3000.00")

        response = self.client.get(f"{API_V1}/products/", {"price_min": "500", "price_max": "1000"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertNotIn(prod_below.pk, ids)
        self.assertIn(prod_in_range.pk, ids)
        self.assertNotIn(prod_above.pk, ids)

    def test_filter_brand_returns_matching_products(self) -> None:
        prod_apple = ProductFactory(name="Apple устройство", network_node=self.node_a, brand="Apple")
        prod_samsung = ProductFactory(name="Samsung устройство", network_node=self.node_a, brand="Samsung")

        response = self.client.get(f"{API_V1}/products/", {"brand": "Apple"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(prod_apple.pk, ids)
        self.assertNotIn(prod_samsung.pk, ids)

    def test_filter_brand_is_case_insensitive(self) -> None:
        prod_samsung = ProductFactory(name="Samsung Galaxy", network_node=self.node_a, brand="Samsung")
        prod_xiaomi = ProductFactory(name="Xiaomi Note", network_node=self.node_a, brand="Xiaomi")

        response = self.client.get(f"{API_V1}/products/", {"brand": "samsung"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(prod_samsung.pk, ids)
        self.assertNotIn(prod_xiaomi.pk, ids)

    def test_filter_brand_partial_match_works(self) -> None:
        prod_huawei = ProductFactory(name="Huawei P60", network_node=self.node_a, brand="Huawei")
        prod_honor = ProductFactory(name="Honor 90", network_node=self.node_a, brand="Honor")
        prod_apple = ProductFactory(name="iPhone 15", network_node=self.node_a, brand="Apple")

        response = self.client.get(f"{API_V1}/products/", {"brand": "hua"})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item["id"] for item in response.data]
        self.assertIn(prod_huawei.pk, ids)
        self.assertNotIn(prod_honor.pk, ids)
        self.assertNotIn(prod_apple.pk, ids)
