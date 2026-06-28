"""
Тесты админ-панели приложения network.

Проверяют кастомные admin actions, фильтры и отображение.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from django.contrib.admin.sites import AdminSite
from django.http import HttpRequest
from django.test import RequestFactory

from network.admin import (
    CategoryAdmin,
    CategoryParentFilter,
    InventoryAdmin,
    LoginAuditAdmin,
    NetworkNodeAdmin,
    ProductAdmin,
    ProductCategoryFilter,
    UserWithProfileAdmin,
)
from network.models import (
    Category,
    Inventory,
    LoginAudit,
    NetworkNode,
    Product,
    UserProfile,
)
from network.tests.factories import (
    FactoryNodeFactory,
    ProductFactory,
    RetailNetworkFactory,
    UserFactory,
)


@pytest.mark.django_db
class TestNetworkNodeAdmin:
    """Тесты настроек админ-панели NetworkNode."""

    def setup_method(self) -> None:
        """Инициализация объектов для тестов."""
        self.site = AdminSite()
        self.admin = NetworkNodeAdmin(NetworkNode, self.site)
        self.factory = RequestFactory()

    def test_clear_debt_action(self) -> None:
        """Тест admin action: очистка задолженности."""
        retail_1 = RetailNetworkFactory(debt=Decimal("10000.00"))
        retail_2 = RetailNetworkFactory(debt=Decimal("20000.00"))

        queryset = NetworkNode.objects.filter(
            pk__in=[retail_1.pk, retail_2.pk]  # type: ignore[attr-defined]
        )

        from django.contrib.messages.storage.fallback import FallbackStorage

        user = UserFactory(is_staff=True, is_active=True)
        request = self.factory.post("/admin/")
        request.user = user  # type: ignore[assignment]
        request.session = "session"  # type: ignore[assignment]
        messages = FallbackStorage(request)
        request._messages = messages  # type: ignore[attr-defined]

        self.admin.clear_debt(request, queryset)

        retail_1.refresh_from_db()  # type: ignore[attr-defined]
        retail_2.refresh_from_db()  # type: ignore[attr-defined]
        assert retail_1.debt == Decimal("0.00")  # type: ignore[attr-defined]
        assert retail_2.debt == Decimal("0.00")  # type: ignore[attr-defined]

    def test_link_to_supplier_with_supplier(self) -> None:
        """Тест ссылки на поставщика (есть поставщик)."""
        factory_node = FactoryNodeFactory(name="Поставщик")
        retail = RetailNetworkFactory(supplier=factory_node)

        link = self.admin.link_to_supplier(retail)  # type: ignore[arg-type]
        assert "Поставщик" in link
        assert f"/admin/network/networknode/{factory_node.pk}/change/" in link  # type: ignore[attr-defined]

    def test_link_to_supplier_without_supplier(self) -> None:
        """Тест ссылки на поставщика (нет поставщика): возвращает прочерк."""
        factory_node = FactoryNodeFactory()
        link = self.admin.link_to_supplier(factory_node)  # type: ignore[arg-type]
        assert link in ("-", "—", "&mdash;"), f"Ожидался прочерк, получено: {link!r}"

    def test_list_display_fields(self) -> None:
        """Тест наличия полей в list_display."""
        expected_fields = [
            "name",
            "node_type",
            "hierarchy_level",
            "link_to_supplier",
            "debt",
            "city",
        ]
        for field in expected_fields:
            assert field in self.admin.list_display

    def test_list_filter_includes_city(self) -> None:
        """Тест: фильтр по городу включён в list_filter."""
        assert "city" in self.admin.list_filter

    def test_clear_debt_action_registered(self) -> None:
        """Тест: admin action очистки задолженности зарегистрирован."""
        assert "clear_debt" in self.admin.actions


@pytest.mark.django_db
class TestProductCategoryFilter:
    """Тесты ProductCategoryFilter — lookups и queryset."""

    def setup_method(self) -> None:
        self.site = AdminSite()
        self.admin_obj = ProductAdmin(Product, self.site)
        self.factory = RequestFactory()

    def _make_request(self) -> HttpRequest:
        user = UserFactory(is_staff=True)
        req = self.factory.get("/admin/")
        req.user = user  # type: ignore[assignment]
        return req  # type: ignore[return-value]

    def test_lookups_includes_none_option_when_product_without_category(self) -> None:
        """lookups добавляет '⚠ Без категории' когда есть товары без категории."""
        ProductFactory(category=None)
        f = ProductCategoryFilter(
            request=self._make_request(),
            params={},
            model=Product,
            model_admin=self.admin_obj,
        )
        keys = [k for k, _ in f.lookups(self._make_request(), self.admin_obj)]
        assert "__none__" in keys

    def test_lookups_no_none_when_all_products_have_category(self) -> None:
        """lookups не добавляет '__none__' если у всех товаров есть категория."""
        cat = Category.objects.create(name="Эл-ка", slug="elk")
        ProductFactory(category=cat)
        f = ProductCategoryFilter(
            request=self._make_request(),
            params={},
            model=Product,
            model_admin=self.admin_obj,
        )
        keys = [k for k, _ in f.lookups(self._make_request(), self.admin_obj)]
        assert "__none__" not in keys

    def test_queryset_filter_none(self) -> None:
        """queryset('__none__') возвращает только товары без категории."""
        ProductFactory(category=None)
        cat = Category.objects.create(name="Техника", slug="tech")
        ProductFactory(category=cat)
        f = ProductCategoryFilter(
            request=self._make_request(),
            params={"category": ["__none__"]},  # type: ignore[dict-item]
            model=Product,
            model_admin=self.admin_obj,
        )
        qs = f.queryset(self._make_request(), Product.objects.all())
        assert all(p.category is None for p in qs)

    def test_queryset_filter_by_category_pk(self) -> None:
        """queryset(pk) возвращает только товары с указанной категорией."""
        cat = Category.objects.create(name="Ноутбуки", slug="laptops")
        p1 = ProductFactory(category=cat)
        ProductFactory(category=None)
        f = ProductCategoryFilter(
            request=self._make_request(),
            params={"category": [str(cat.pk)]},  # type: ignore[dict-item]
            model=Product,
            model_admin=self.admin_obj,
        )
        qs = f.queryset(self._make_request(), Product.objects.all())
        pks = list(qs.values_list("pk", flat=True))
        assert p1.pk in pks  # type: ignore[attr-defined]
        assert len(pks) == 1

    def test_queryset_no_filter_returns_all(self) -> None:
        """queryset() без параметра возвращает весь queryset без изменений."""
        cat = Category.objects.create(name="Все товары", slug="all-goods")
        ProductFactory(category=cat)
        ProductFactory(category=None)
        f = ProductCategoryFilter(
            request=self._make_request(),
            params={},
            model=Product,
            model_admin=self.admin_obj,
        )
        full_qs = Product.objects.all()
        result_qs = f.queryset(self._make_request(), full_qs)
        assert list(result_qs.values_list("pk", flat=True)) == list(full_qs.values_list("pk", flat=True))


@pytest.mark.django_db
class TestCategoryParentFilter:
    """Тесты CategoryParentFilter — lookups и queryset."""

    def setup_method(self) -> None:
        self.site = AdminSite()
        self.admin_obj = CategoryAdmin(Category, self.site)
        self.factory = RequestFactory()

    def _make_request(self) -> HttpRequest:
        user = UserFactory(is_staff=True)
        req = self.factory.get("/admin/")
        req.user = user  # type: ignore[assignment]
        return req  # type: ignore[return-value]

    def test_lookups_includes_none_option(self) -> None:
        """lookups содержит 'Без родителя' когда есть корневые категории."""
        Category.objects.create(name="Корень", slug="root")
        f = CategoryParentFilter(
            request=self._make_request(),
            params={},
            model=Category,
            model_admin=self.admin_obj,
        )
        keys = [k for k, _ in f.lookups(self._make_request(), self.admin_obj)]
        assert "__none__" in keys

    def test_lookups_includes_parent_categories(self) -> None:
        """lookups перечисляет категории с подкатегориями."""
        parent = Category.objects.create(name="Электроника", slug="el2")
        Category.objects.create(name="Смартфоны", slug="sp2", parent=parent)
        f = CategoryParentFilter(
            request=self._make_request(),
            params={},
            model=Category,
            model_admin=self.admin_obj,
        )
        keys = [k for k, _ in f.lookups(self._make_request(), self.admin_obj)]
        assert str(parent.pk) in keys  # type: ignore[attr-defined]

    def test_queryset_filter_none(self) -> None:
        """queryset('__none__') возвращает только категории без родителя."""
        root = Category.objects.create(name="Корень2", slug="root2")
        child = Category.objects.create(name="Дочь", slug="child2", parent=root)
        f = CategoryParentFilter(
            request=self._make_request(),
            params={"parent": ["__none__"]},  # type: ignore[dict-item]
            model=Category,
            model_admin=self.admin_obj,
        )
        qs = f.queryset(self._make_request(), Category.objects.all())
        pks = list(qs.values_list("pk", flat=True))
        assert root.pk in pks  # type: ignore[attr-defined]
        assert child.pk not in pks  # type: ignore[attr-defined]

    def test_queryset_filter_by_parent_pk(self) -> None:
        """queryset(pk) возвращает только дочерние категории указанного родителя."""
        parent = Category.objects.create(name="Техника2", slug="tech2")
        child = Category.objects.create(name="Ноутбуки2", slug="laptops2", parent=parent)
        Category.objects.create(name="Другое2", slug="other2")
        f = CategoryParentFilter(
            request=self._make_request(),
            params={"parent": [str(parent.pk)]},  # type: ignore[dict-item]
            model=Category,
            model_admin=self.admin_obj,
        )
        qs = f.queryset(self._make_request(), Category.objects.all())
        pks = list(qs.values_list("pk", flat=True))
        assert child.pk in pks  # type: ignore[attr-defined]
        assert len(pks) == 1

    def test_queryset_no_filter_returns_all(self) -> None:
        """queryset() без параметра возвращает весь queryset без изменений."""
        Category.objects.create(name="Корень", slug="root-nf")
        Category.objects.create(name="Дочерняя", slug="child-nf")
        f = CategoryParentFilter(
            request=self._make_request(),
            params={},
            model=Category,
            model_admin=self.admin_obj,
        )
        full_qs = Category.objects.all()
        result_qs = f.queryset(self._make_request(), full_qs)
        assert list(result_qs.values_list("pk", flat=True)) == list(full_qs.values_list("pk", flat=True))


@pytest.mark.django_db
class TestCategoryAdminDisplayMethods:
    """Тесты display-методов CategoryAdmin."""

    def setup_method(self) -> None:
        self.site = AdminSite()
        self.admin_obj = CategoryAdmin(Category, self.site)

    def test_description_display_no_description(self) -> None:
        cat = Category.objects.create(name="Без описания", slug="no-desc")
        assert self.admin_obj.description_display(cat) == "—"  # type: ignore[arg-type]

    def test_description_display_short(self) -> None:
        cat = Category.objects.create(name="Кратко", slug="short", description="Короткое описание")
        result = self.admin_obj.description_display(cat)  # type: ignore[arg-type]
        assert "Короткое описание" in result

    def test_description_display_long(self) -> None:
        long_desc = "А" * 100
        cat = Category.objects.create(name="Длинное", slug="long-desc", description=long_desc)
        result = str(self.admin_obj.description_display(cat))  # type: ignore[arg-type]
        assert "<details>" in result

    def test_products_count(self) -> None:
        cat = Category.objects.create(name="С товарами", slug="with-products")
        node = FactoryNodeFactory()
        ProductFactory(category=cat, network_node=node)
        ProductFactory(category=cat, network_node=node)
        assert self.admin_obj.products_count(cat) == 2  # type: ignore[arg-type]


@pytest.mark.django_db
class TestProductAdminDisplayMethods:
    """Тесты display-методов ProductAdmin."""

    def setup_method(self) -> None:
        self.site = AdminSite()
        self.admin_obj = ProductAdmin(Product, self.site)
        self.factory = RequestFactory()

    def _make_request(self) -> object:
        user = UserFactory(is_staff=True)
        req = self.factory.get("/admin/")
        req.user = user  # type: ignore[assignment]
        return req

    def test_category_display_no_category(self) -> None:
        product = ProductFactory(category=None)
        result = str(self.admin_obj.category_display(product))  # type: ignore[arg-type]
        assert "Нет категории" in result or "⚠" in result

    def test_category_display_with_category(self) -> None:
        cat = Category.objects.create(name="Планшеты", slug="tablets")
        product = ProductFactory(category=cat)
        result = self.admin_obj.category_display(product)  # type: ignore[arg-type]
        assert result == "Планшеты"

    def test_description_display_no_description(self) -> None:
        product = ProductFactory(description="")
        assert self.admin_obj.description_display(product) == "—"  # type: ignore[arg-type]

    def test_description_display_short(self) -> None:
        product = ProductFactory(description="Краткое описание товара")
        result = self.admin_obj.description_display(product)  # type: ignore[arg-type]
        assert "Краткое описание товара" in str(result)

    def test_description_display_long(self) -> None:
        long_desc = "Б" * 100
        product = ProductFactory(description=long_desc)
        result = str(self.admin_obj.description_display(product))  # type: ignore[arg-type]
        assert "<details>" in result

    def test_get_form_category_no_delete(self) -> None:
        """get_form устанавливает can_delete_related=False для поля category."""
        request = self._make_request()
        form = self.admin_obj.get_form(request, obj=None)  # type: ignore[arg-type]
        if "category" in form.base_fields:
            assert form.base_fields["category"].widget.can_delete_related is False


@pytest.mark.django_db
class TestInventoryAdminDisplayMethods:
    """Тесты display-методов InventoryAdmin."""

    def setup_method(self) -> None:
        self.site = AdminSite()
        self.admin_obj = InventoryAdmin(Inventory, self.site)

    def test_is_low_stock_display_true(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(network_node=node)
        inv = Inventory.objects.create(node=node, product=product, quantity=2, min_stock_level=5)
        assert self.admin_obj.is_low_stock_display(inv) is True  # type: ignore[arg-type]

    def test_is_low_stock_display_false(self) -> None:
        node = FactoryNodeFactory()
        product = ProductFactory(network_node=node)
        inv = Inventory.objects.create(node=node, product=product, quantity=100, min_stock_level=5)
        assert self.admin_obj.is_low_stock_display(inv) is False  # type: ignore[arg-type]


@pytest.mark.django_db
class TestLoginAuditAdminPermissions:
    """LoginAuditAdmin: has_add/change/delete_permission всегда False."""

    def setup_method(self) -> None:
        self.site = AdminSite()
        self.admin_obj = LoginAuditAdmin(LoginAudit, self.site)
        self.factory = RequestFactory()

    def _req(self) -> object:
        user = UserFactory(is_staff=True)
        req = self.factory.get("/admin/")
        req.user = user  # type: ignore[assignment]
        return req

    def test_has_add_permission_false(self) -> None:
        assert self.admin_obj.has_add_permission(self._req()) is False  # type: ignore[arg-type]

    def test_has_change_permission_false(self) -> None:
        assert self.admin_obj.has_change_permission(self._req()) is False  # type: ignore[arg-type]

    def test_has_delete_permission_false(self) -> None:
        assert self.admin_obj.has_delete_permission(self._req()) is False  # type: ignore[arg-type]


@pytest.mark.django_db
class TestUserWithProfileAdminExceptionBranches:
    """Покрывает except (AttributeError, UserProfile.DoesNotExist) ветки в UserWithProfileAdmin."""

    def setup_method(self) -> None:
        from django.contrib.auth.models import User

        self.site = AdminSite()
        self.admin_obj = UserWithProfileAdmin(User, self.site)

    def _user_no_profile(self) -> object:
        from django.contrib.auth.models import User as DjangoUser

        user = UserFactory(is_active=True, is_staff=False)
        UserProfile.objects.filter(user=user).delete()
        return DjangoUser.objects.get(pk=user.pk)

    def test_get_account_type_no_profile(self) -> None:
        user = self._user_no_profile()
        assert self.admin_obj.get_account_type(user) == "—"

    def test_get_node_no_profile(self) -> None:
        user = self._user_no_profile()
        assert self.admin_obj.get_node(user) == "—"

    def test_get_organization_no_profile(self) -> None:
        user = self._user_no_profile()
        assert self.admin_obj.get_organization(user) == "—"

    def test_get_two_factor_enabled_no_profile(self) -> None:
        user = self._user_no_profile()
        assert self.admin_obj.get_two_factor_enabled(user) is False

    def test_get_loyalty_points_no_profile(self) -> None:
        user = self._user_no_profile()
        assert self.admin_obj.get_loyalty_points(user) == 0

    def test_get_data_deletion_requested_no_profile(self) -> None:
        user = self._user_no_profile()
        assert self.admin_obj.get_data_deletion_requested(user) is False

    def test_get_node_no_node_assigned(self) -> None:
        """Пользователь с профилем, но без узла сети → '—'."""
        user = UserFactory(is_active=True, is_staff=False)
        profile = user.profile  # type: ignore[attr-defined]
        profile.node = None
        profile.save()
        assert self.admin_obj.get_node(user) == "—"

    def test_get_organization_no_org(self) -> None:
        """Пользователь с профилем, но без организации → '—'."""
        user = UserFactory(is_active=True, is_staff=False)
        profile = user.profile  # type: ignore[attr-defined]
        profile.organization = None
        profile.save()
        assert self.admin_obj.get_organization(user) == "—"
