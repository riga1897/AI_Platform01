"""Тесты контекстного AIChatView (`/api/v1/ai/chat/`)."""

from __future__ import annotations

import json
import urllib.error
from decimal import Decimal
from http.client import HTTPMessage
from unittest.mock import MagicMock, patch

import pytest
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.models import AIInteraction
from ai_assistant.providers.base import LLMResponse
from ai_assistant.providers.retry import RetryExhaustedError
from ai_assistant.views_shopping import (
    _build_chat_system_prompt,
    _get_franchise_context,
    _get_organization_context,
    _get_product_block,
    _get_shop_catalog_context,
    _parse_tool_call,
)
from network.models import (
    NetworkNode,
    Order,
    OrderItem,
    Organization,
    Product,
    UserProfile,
    Wishlist,
    WishlistItem,
)

pytestmark = pytest.mark.django_db


def _mock_provider(content: str = "ok") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(
        content=content,
        tokens_input=1,
        tokens_output=1,
    )
    return provider


def _make_user(django_user_model, username="chatuser"):
    return django_user_model.objects.create_user(
        username=username, email=f"{username}@example.com", password="pw"
    )


def _client(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


URL = reverse("ai-chat") if False else "/api/v1/ai/chat/"


# --- Сборщики контекста ----------------------------------------------------


class TestShopCatalogContext:
    def test_empty_catalog(self):
        assert _get_shop_catalog_context() == "Каталог AI Shop пока пуст."

    def test_with_products(self):
        node = NetworkNode.objects.create(
            name="ZF1", node_type="FACTORY", country="RU", city="Msk",
            email="z@e.ru", street="s", house_number="1"
        )
        from datetime import date
        Product.objects.create(
            name="Phone X", model="X", release_date=date(2024, 1, 1),
            network_node=node, price=Decimal("100"), currency="RUB", stock=5
        )
        out = _get_shop_catalog_context()
        assert "Phone X" in out
        assert "Каталог AI Shop" in out

    def test_handles_exception(self):
        with patch("network.models.Product.objects") as m:
            m.select_related.side_effect = RuntimeError("boom")
            assert _get_shop_catalog_context() == ""


class TestOrganizationContext:
    def test_no_profile(self, django_user_model):
        user = _make_user(django_user_model, "noprof")
        # delete auto-created profile (if any)
        UserProfile.objects.filter(user=user).delete()
        out = _get_organization_context(user)
        assert out == "Пользователь не привязан к B2B-организации."

    def test_no_organization(self, django_user_model):
        user = _make_user(django_user_model, "noorg")
        UserProfile.objects.filter(user=user).delete()
        UserProfile.objects.create(user=user, account_type="CUSTOMER")
        assert _get_organization_context(user) == "Пользователь не привязан к B2B-организации."

    def test_with_organization(self, django_user_model):
        user = _make_user(django_user_model, "orguser")
        org = Organization.objects.create(
            name="Acme", inn="1234567890", legal_address="addr",
            contact_person="John", contact_email="a@b.ru"
        )
        UserProfile.objects.filter(user=user).delete()
        UserProfile.objects.create(user=user, account_type="B2B", organization=org)
        out = _get_organization_context(user)
        assert "Acme" in out
        assert "1234567890" in out

    def test_handles_exception(self, django_user_model):
        user = _make_user(django_user_model, "errorg")
        with patch("network.models.UserProfile.objects") as m:
            m.filter.side_effect = RuntimeError("boom")
            # profile lookup via getattr — exception path triggered when
            # filtering members. Force org to exist via mocked profile.
            fake_profile = MagicMock()
            fake_profile.organization = MagicMock(name="X", inn="1")
            with patch.object(type(user), "profile", create=True, new=fake_profile):
                assert _get_organization_context(user) == ""


class TestFranchiseContext:
    def test_no_nodes(self):
        assert _get_franchise_context() == "Сеть пока не содержит узлов."

    def test_with_nodes_and_orders(self, django_user_model):
        user = _make_user(django_user_model, "fr")
        node = NetworkNode.objects.create(
            name="N1", node_type="FACTORY", country="RU", city="Msk",
            email="z@e.ru", street="s", house_number="1"
        )
        from datetime import date
        prod = Product.objects.create(
            name="P", model="m", release_date=date(2024, 1, 1),
            network_node=node, price=Decimal("10"), stock=1
        )
        order = Order.objects.create(
            buyer=user, seller_node=node, status="DELIVERED",
            total_amount=Decimal("10")
        )
        OrderItem.objects.create(order=order, product=prod, quantity=1, unit_price=Decimal("10"))
        out = _get_franchise_context()
        assert "N1" in out
        assert "1 завершённых заказов" in out

    def test_handles_exception(self):
        with patch("network.models.NetworkNode.objects") as m:
            m.all.side_effect = RuntimeError("boom")
            assert _get_franchise_context() == ""


# --- _build_chat_system_prompt ---------------------------------------------


class TestBuildPrompt:
    @pytest.mark.parametrize(
        "ctx,expected_marker",
        [
            ("wishlist", "вишлист"),
            ("shop", "AI Shop"),
            ("b2b", "B2B-портал"),
            ("rfq", "B2B-портал"),
            ("org", "организац"),
            ("franchise", "франчайзинг"),
            ("dashboard", "франчайзинг"),
            ("payguard", "PayGuard"),
            ("xref", "Cross-Reference"),
            ("profitguard", "ProfitGuard"),
            ("general", "Retail AI"),
            (None, "Retail AI"),
        ],
    )
    def test_role_per_context(self, django_user_model, ctx, expected_marker):
        user = _make_user(django_user_model, f"u_{ctx or 'none'}")
        prompt = _build_chat_system_prompt(ctx, user)
        assert expected_marker.lower() in prompt.lower()


# --- AIChatView endpoint ---------------------------------------------------


class TestChatView:
    def test_unauthenticated_returns_401(self):
        client = APIClient()
        r = client.post(URL, {"message": "hi"}, format="json")
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_no_context_uses_generic_session_id(self, django_user_model):
        user = _make_user(django_user_model, "nctx")
        mock_provider = _mock_provider("hi")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=mock_provider,
        ):
            r = _client(user).post(URL, {"message": "Привет"}, format="json")
        assert r.status_code == status.HTTP_200_OK
        rec = AIInteraction.objects.filter(user=user).first()
        assert rec is not None
        assert rec.session_id == "chat"
        # system content в логе redacted (содержит KB/attachment) — проверяем
        # факт редакции, а реальный prompt смотрим в call args провайдера.
        assert rec.input_messages[0]["role"] == "system"
        assert rec.input_messages[0].get("redacted") is True
        sys_prompt = mock_provider.chat.call_args.args[0][0]["content"]
        assert "Retail AI" in sys_prompt
        assert "вишлист" not in sys_prompt.lower()

    @pytest.mark.parametrize(
        "ctx", ["shop", "wishlist", "b2b", "rfq", "org", "franchise", "dashboard", "general"]
    )
    def test_context_persists_session_id(self, django_user_model, ctx):
        user = _make_user(django_user_model, f"v_{ctx}")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("ok"),
        ):
            r = _client(user).post(
                URL, {"message": "test", "context": ctx}, format="json"
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        rec = AIInteraction.objects.filter(user=user).first()
        assert rec.session_id == f"chat-{ctx}"

    def test_invalid_context_returns_400(self, django_user_model):
        user = _make_user(django_user_model, "bad")
        r = _client(user).post(
            URL, {"message": "x", "context": "totally-bogus"}, format="json"
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    def test_wishlist_context_includes_items(self, django_user_model):
        user = _make_user(django_user_model, "wl")
        wl = Wishlist.objects.create(user=user)
        WishlistItem.objects.create(
            wishlist=wl, name="DesiredItem", price=Decimal("99"),
            priority="HIGH", status="WANT"
        )
        mock_provider = _mock_provider("ok")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=mock_provider,
        ):
            r = _client(user).post(
                URL, {"message": "?", "context": "wishlist"}, format="json"
            )
        assert r.status_code == status.HTTP_200_OK
        # system-prompt в логе редактирован → проверяем факт + длину;
        # содержимое смотрим в args провайдера.
        rec = AIInteraction.objects.filter(user=user).first()
        assert rec.input_messages[0].get("redacted") is True
        sys_prompt = mock_provider.chat.call_args.args[0][0]["content"]
        assert "DesiredItem" in sys_prompt

    def test_history_truncated_to_last_10(self, django_user_model):
        user = _make_user(django_user_model, "hist")
        history = [{"role": "user", "content": f"m{i}"} for i in range(15)]
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("ok"),
        ):
            r = _client(user).post(
                URL,
                {"message": "now", "history": history, "context": "general"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        rec = AIInteraction.objects.filter(user=user).first()
        # 1 system + last 10 history + 1 user message + 1 metadata system message
        assert len(rec.input_messages) == 13
        assert rec.input_messages[1]["content"] == "m5"

    def test_provider_failure_returns_503(self, django_user_model):
        user = _make_user(django_user_model, "fail")
        provider = MagicMock()
        provider.chat.side_effect = RuntimeError("LLM down")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=provider,
        ):
            r = _client(user).post(
                URL, {"message": "x", "context": "general"}, format="json"
            )
        assert r.status_code == status.HTTP_503_SERVICE_UNAVAILABLE

    def test_history_too_long_400(self, django_user_model):
        user = _make_user(django_user_model, "hl")
        history = [{"role": "user", "content": "x"} for _ in range(25)]
        r = _client(user).post(
            URL, {"message": "x", "history": history}, format="json"
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

    def test_multipart_history_as_json_string(self, django_user_model):
        """multipart-запрос с history как JSON-строка (формат AIChatWidget+attachment)."""
        import json as _json
        user = _make_user(django_user_model, "mp")
        history = [{"role": "user", "content": "prev"}]
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("ok"),
        ):
            r = _client(user).post(
                URL,
                {
                    "message": "now",
                    "history": _json.dumps(history),
                    "context": "general",
                },
                format="multipart",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        rec = AIInteraction.objects.filter(user=user).first()
        # 1 system + 1 prev history + 1 user message + 1 metadata system message
        assert len(rec.input_messages) == 4
        assert rec.input_messages[1]["content"] == "prev"

    def test_multipart_history_invalid_json_400(self, django_user_model):
        user = _make_user(django_user_model, "mpbad")
        r = _client(user).post(
            URL,
            {"message": "x", "history": "not-json", "context": "general"},
            format="multipart",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST
        assert "history" in r.data

    def test_blank_context_treated_as_generic(self, django_user_model):
        user = _make_user(django_user_model, "blank")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("ok"),
        ):
            r = _client(user).post(
                URL, {"message": "x", "context": ""}, format="json"
            )
        assert r.status_code == status.HTTP_200_OK
        rec = AIInteraction.objects.filter(user=user).first()
        assert rec.session_id == "chat"

    def test_product_id_injects_product_block_into_prompt(self, django_user_model):
        """product_id передаётся → в системный промпт вставляется блок с данными товара."""
        from datetime import date

        user = _make_user(django_user_model, "produser")
        node = NetworkNode.objects.create(
            name="PNode", node_type="FACTORY", country="RU", city="Msk",
            email="p@e.ru", street="s", house_number="1",
        )
        product = Product.objects.create(
            name="Веб-камера CamHD", model="CHD-100", sku="CAM001",
            brand="BrandX", release_date=date(2024, 1, 1),
            network_node=node, price=Decimal("2990"), currency="RUB",
            stock=10, description="Отличная камера для видеозвонков",
        )
        mock_provider = _mock_provider("Камера CamHD отлично подойдёт!")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=mock_provider,
        ):
            r = _client(user).post(
                URL,
                {"message": "расскажи об этом товаре", "context": "general", "product_id": product.pk},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        sys_prompt = mock_provider.chat.call_args.args[0][0]["content"]
        assert "Веб-камера CamHD" in sys_prompt
        assert "CHD-100" in sys_prompt
        assert "2990" in sys_prompt
        assert "10" in sys_prompt

    def test_product_id_unknown_silently_ignored(self, django_user_model):
        """Несуществующий product_id не приводит к ошибке — просто нет блока."""
        user = _make_user(django_user_model, "noprod")
        mock_provider = _mock_provider("ok")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=mock_provider,
        ):
            r = _client(user).post(
                URL,
                {"message": "что это?", "context": "general", "product_id": 999999},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        sys_prompt = mock_provider.chat.call_args.args[0][0]["content"]
        assert "Пользователь сейчас смотрит товар" not in sys_prompt

    def test_product_id_not_sent_on_non_product_pages(self, django_user_model):
        """Без product_id в запросе промпт не содержит блок товара."""
        user = _make_user(django_user_model, "nopid")
        mock_provider = _mock_provider("ok")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=mock_provider,
        ):
            r = _client(user).post(
                URL,
                {"message": "помоги с выбором", "context": "general"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        sys_prompt = mock_provider.chat.call_args.args[0][0]["content"]
        assert "Пользователь сейчас смотрит товар" not in sys_prompt

    def test_shop_context_empty_catalog_fallback_skipped_when_product_id_set(self, django_user_model):
        """context=shop + пустой каталог + product_id → детерминированный fallback НЕ срабатывает.

        Критический путь: строка ``if not shop_products and not product_id`` в AIChatView.post.
        Если product_id передан — даже при пустом каталоге пользователь получает ответ от LLM
        (а не «по запросу ничего не найдено»), потому что данные товара уже вшиты в системный промпт.
        """
        from datetime import date

        user = _make_user(django_user_model, "shopfb")
        node = NetworkNode.objects.create(
            name="FBNode", node_type="FACTORY", country="RU", city="Msk",
            email="fb@e.ru", street="s", house_number="1",
        )
        product = Product.objects.create(
            name="Монитор HD27", model="HD27", sku="MON001",
            brand="ViewMax", release_date=date(2024, 1, 1),
            network_node=node, price=Decimal("18990"), currency="RUB",
            stock=5, description="27-дюймовый монитор Full HD",
        )
        mock_provider = _mock_provider("Это отличный монитор!")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=mock_provider),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]),
        ):
            r = _client(user).post(
                URL,
                {"message": "расскажи о мониторе", "context": "shop", "product_id": product.pk},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        data = r.json()
        assert data.get("provider") != "deterministic_fallback", (
            "Fallback не должен срабатывать при наличии product_id, даже если каталог пуст"
        )
        sys_prompt = mock_provider.chat.call_args.args[0][0]["content"]
        assert "Монитор HD27" in sys_prompt
        assert "Пользователь сейчас смотрит товар" in sys_prompt

    def test_shop_business_intent_passes_semantic_tags_to_retriever(self, django_user_model):
        user = _make_user(django_user_model, "coffee_intent")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("ok")),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]) as mock_retrieve,
        ):
            r = _client(user).post(
                URL,
                {"message": "Что нужно для открытия кофейни?", "context": "shop"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        assert "ai orchestration stages" in r.json()["answer"].lower()
        assert "покрытие инвентаря" in r.json()["answer"].lower()
        _, kwargs = mock_retrieve.call_args
        assert kwargs["strict_vertical"] is True
        assert "coffee-shop" in kwargs["semantic_tags"]

    def test_shop_business_meta_present_for_gap_scenario(self, django_user_model):
        """Когда RAG пуст, ответ должен содержать business_meta с честной оценкой покрытия."""
        user = _make_user(django_user_model, "meta_gap_user")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("ok")),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]),
        ):
            r = _client(user).post(
                URL,
                {"message": "Хочу открыть кофейню", "context": "shop"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        data = r.json()
        meta = data.get("business_meta")
        assert meta is not None, "business_meta отсутствует в ответе при gap-сценарии"
        assert meta["detected_vertical"] == "coffee_shop"
        assert "coverage_score" in meta
        assert 0.0 <= meta["coverage_score"] <= 1.0
        assert isinstance(meta["available_domains"], list)
        assert isinstance(meta["missing_domains"], list)
        assert meta["strict_vertical"] is True
        assert meta["rfq_recommended"] is True
        assert meta["procurement_ready"] is False  # coverage low → not ready
        assert "honesty_notice" in meta
        assert meta["critic_status"] == "gap"


# --- _get_product_block unit tests -----------------------------------------


class TestGetProductBlock:
    def test_returns_block_for_existing_product(self):
        from datetime import date

        node = NetworkNode.objects.create(
            name="BNode", node_type="FACTORY", country="RU", city="Msk",
            email="b@e.ru", street="s", house_number="1",
        )
        product = Product.objects.create(
            name="Смартфон X1", model="X1-PRO", sku="SM001",
            brand="TechBrand", release_date=date(2024, 1, 1),
            network_node=node, price=Decimal("15000"), currency="RUB",
            stock=3, description="Флагманский смартфон",
        )
        block = _get_product_block(product.pk)
        assert "Смартфон X1" in block
        assert "X1-PRO" in block
        assert "SM001" in block
        assert "TechBrand" in block
        assert "15000" in block
        assert "3" in block
        assert "Флагманский смартфон" in block

    def test_returns_empty_string_for_missing_product(self):
        block = _get_product_block(999999)
        assert block == ""


# --- _parse_tool_call unit tests -------------------------------------------


class TestParseToolCall:
    def test_parses_simple_json_blob(self):
        content = '{"tool_call": {"name": "search_products", "arguments": {"query": "камера"}}}'
        result = _parse_tool_call(content)
        assert result is not None
        assert result["name"] == "search_products"
        assert result["arguments"]["query"] == "камера"

    def test_parses_nested_arguments(self):
        content = '{"tool_call": {"name": "get_product_details", "arguments": {"product_id": 42, "extra": {"flag": true}}}}'
        result = _parse_tool_call(content)
        assert result is not None
        assert result["name"] == "get_product_details"
        assert result["arguments"]["product_id"] == 42

    def test_parses_json_embedded_in_prose(self):
        content = 'Я вызову инструмент: {"tool_call": {"name": "check_stock", "arguments": {"product_id": 7}}} — для проверки.'
        result = _parse_tool_call(content)
        assert result is not None
        assert result["name"] == "check_stock"

    def test_returns_none_when_no_tool_call(self):
        assert _parse_tool_call("Просто текст без JSON") is None
        assert _parse_tool_call("") is None
        assert _parse_tool_call('{"other": "value"}') is None

    def test_returns_none_for_malformed_json(self):
        assert _parse_tool_call('{"tool_call": {broken json}}') is None


# ---------------------------------------------------------------------------
# AIChatView — retry_info in 503 response
# ---------------------------------------------------------------------------


class TestAIChatViewRetryInfo:
    """
    Verify that AIChatView surfaces retry_info in the 503 body when
    RetryExhaustedError is raised in non-prod / debug mode.
    """

    URL = "/api/v1/ai/chat/"

    def _make_user(self, django_user_model, username="retryuser"):
        return django_user_model.objects.create_user(
            username=username, email=f"{username}@example.com", password="pw"
        )

    def _client(self, user) -> APIClient:
        c = APIClient()
        c.force_authenticate(user=user)
        return c

    def _exhausted_error(self, attempts: int = 3) -> RetryExhaustedError:
        import urllib.error

        original = urllib.error.HTTPError(
            url="https://llm.example.com",
            code=503,
            msg="Service Unavailable",
            hdrs=None,
            fp=None,
        )
        return RetryExhaustedError(attempts_made=attempts, last_error=original)

    def test_503_contains_retry_info_in_debug_mode(self, django_user_model):
        user = self._make_user(django_user_model)
        client = self._client(user)

        with (
            patch("ai_assistant.views_shopping.get_llm_provider") as mock_factory,
            patch.object(
                __import__("electronics_network.config", fromlist=["app_settings"]).app_settings,
                "debug",
                True,
            ),
        ):
            mock_provider = MagicMock()
            mock_provider.chat.side_effect = self._exhausted_error(3)
            mock_factory.return_value = mock_provider

            response = client.post(
                self.URL,
                {"message": "hello"},
                format="json",
            )

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        data = response.data
        assert "retry_info" in data
        assert data["retry_info"]["attempts_made"] == 3
        assert "last_error" in data["retry_info"]

    def test_503_contains_retry_info_in_non_prod_environment(self, django_user_model):
        user = self._make_user(django_user_model, username="retrydev")
        client = self._client(user)

        from electronics_network.config import app_settings

        with (
            patch("ai_assistant.views_shopping.get_llm_provider") as mock_factory,
            patch.multiple(app_settings, debug=False, environment="dev"),
        ):
            mock_provider = MagicMock()
            mock_provider.chat.side_effect = self._exhausted_error(2)
            mock_factory.return_value = mock_provider

            response = client.post(
                self.URL,
                {"message": "hello"},
                format="json",
            )

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        data = response.data
        assert "retry_info" in data
        assert data["retry_info"]["attempts_made"] == 2

    def test_503_omits_retry_info_in_prod_mode(self, django_user_model):
        user = self._make_user(django_user_model, username="retryprod")
        client = self._client(user)

        from electronics_network.config import app_settings

        with (
            patch("ai_assistant.views_shopping.get_llm_provider") as mock_factory,
            patch.multiple(app_settings, debug=False, environment="prod"),
        ):
            mock_provider = MagicMock()
            mock_provider.chat.side_effect = self._exhausted_error(3)
            mock_factory.return_value = mock_provider

            response = client.post(
                self.URL,
                {"message": "hello"},
                format="json",
            )

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        data = response.data
        assert "retry_info" not in data
        assert "detail" in data

    def test_503_generic_exception_has_no_retry_info(self, django_user_model):
        """Non-retry exceptions produce plain 503 without retry_info."""
        user = self._make_user(django_user_model, username="retrygeneric")
        client = self._client(user)

        with patch("ai_assistant.views_shopping.get_llm_provider") as mock_factory:
            mock_provider = MagicMock()
            mock_provider.chat.side_effect = RuntimeError("unexpected failure")
            mock_factory.return_value = mock_provider

            response = client.post(
                self.URL,
                {"message": "hello"},
                format="json",
            )

        assert response.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        data = response.data
        assert "retry_info" not in data


# ---------------------------------------------------------------------------
# Integration: full retry path through the Django view layer
# ---------------------------------------------------------------------------


def _make_http_error(code: int) -> urllib.error.HTTPError:
    """Build a urllib HTTPError for the given status code."""
    return urllib.error.HTTPError(
        url="https://example.com",
        code=code,
        msg=f"HTTP {code}",
        hdrs=HTTPMessage(),
        fp=None,
    )


def _yandex_urlopen_mock(text: str = "retry-ok"):
    """Return a context-manager mock whose .read() returns a valid YandexGPT JSON body."""
    data = {
        "result": {
            "alternatives": [
                {"message": {"text": text}, "status": "ALTERNATIVE_STATUS_FINAL"}
            ],
            "usage": {
                "inputTextTokens": "3",
                "completionTokens": "2",
                "totalTokens": "5",
            },
        }
    }
    mock_resp = MagicMock()
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)
    mock_resp.read.return_value = json.dumps(data).encode()
    return mock_resp


_GIGA_OAUTH_BYTES = json.dumps({"access_token": "giga-token-abc"}).encode()
_GIGA_CHAT_BYTES = json.dumps(
    {
        "choices": [{"message": {"content": "giga-retry-ok"}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 4, "completion_tokens": 3, "total_tokens": 7},
    }
).encode()


def _giga_urlopen_mock(response_bytes: bytes):
    """Return a context-manager mock for GigaChat HTTP responses."""
    mock_resp = MagicMock()
    mock_resp.__enter__ = lambda s: s
    mock_resp.__exit__ = MagicMock(return_value=False)
    mock_resp.read.return_value = response_bytes
    return mock_resp


@pytest.mark.django_db
class TestChatViewRetryIntegration:
    """
    Integration tests: full HTTP request/response cycle through the Django view.

    Instead of mocking the LLM provider entirely, these tests wire up a real
    YandexGPTProvider or GigaChatProvider (with retry_attempts=3, backoff=0 to
    avoid sleeps) and only stub out urllib.request.urlopen so we can control
    which attempts succeed or fail.

    This verifies that:
      - 503 failures that are eventually resolved by the retry loop result in
        HTTP 200 from the view.
      - When every attempt fails (retry exhaustion), the view returns HTTP 503
        with a meaningful error message.
    """

    def _make_user(self, django_user_model, username="retry_user"):
        return django_user_model.objects.create_user(
            username=username, email=f"{username}@example.com", password="pw"
        )

    def _client(self, user) -> APIClient:
        c = APIClient()
        c.force_authenticate(user=user)
        return c

    # ------------------------------------------------------------------
    # YandexGPT: 503 twice → success on third attempt → view returns 200
    # ------------------------------------------------------------------

    def test_yandex_two_503s_then_success_returns_200(self, django_user_model):
        """YandexGPT: upstream 503 on first two calls → success → view returns 200."""
        from ai_assistant.providers.yandexgpt_provider import YandexGPTProvider

        user = self._make_user(django_user_model, "yandex_retry_ok")
        provider = YandexGPTProvider(
            api_key="y-key", folder_id="folder123", retry_attempts=3, retry_backoff_base=0.0
        )
        call_count = 0

        def fake_urlopen(req, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count <= 2:
                raise _make_http_error(503)
            return _yandex_urlopen_mock("Всё хорошо!")

        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider),
            patch(
                "ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen",
                side_effect=fake_urlopen,
            ),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            r = self._client(user).post(
                URL, {"message": "тест", "context": "general"}, format="json"
            )

        assert r.status_code == status.HTTP_200_OK, r.data
        assert r.data["answer"] == "Всё хорошо!"
        assert call_count == 3

    # ------------------------------------------------------------------
    # YandexGPT: all attempts fail → view returns 503
    # ------------------------------------------------------------------

    def test_yandex_all_retries_exhausted_returns_503(self, django_user_model):
        """YandexGPT: all retry attempts exhausted → view returns 503 with error detail."""
        from ai_assistant.providers.yandexgpt_provider import YandexGPTProvider

        user = self._make_user(django_user_model, "yandex_retry_fail")
        provider = YandexGPTProvider(
            api_key="y-key", folder_id="folder123", retry_attempts=3, retry_backoff_base=0.0
        )

        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider),
            patch(
                "ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen",
                side_effect=_make_http_error(503),
            ),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            r = self._client(user).post(
                URL, {"message": "тест", "context": "general"}, format="json"
            )

        assert r.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert "detail" in r.data
        assert r.data["detail"]

    # ------------------------------------------------------------------
    # GigaChat: 503 twice on chat completion → success → view returns 200
    # ------------------------------------------------------------------

    def test_gigachat_two_503s_on_chat_then_success_returns_200(self, django_user_model):
        """GigaChat: OAuth OK, chat 503 twice → success → view returns 200."""
        from ai_assistant.providers.gigachat_provider import GigaChatProvider

        user = self._make_user(django_user_model, "giga_retry_ok")
        provider = GigaChatProvider(
            credentials="base64creds==",
            verify_ssl=False,
            retry_attempts=3,
            retry_backoff_base=0.0,
        )
        call_count = 0

        def fake_urlopen(req, context=None):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _giga_urlopen_mock(_GIGA_OAUTH_BYTES)
            if call_count in (2, 3):
                raise _make_http_error(503)
            return _giga_urlopen_mock(_GIGA_CHAT_BYTES)

        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider),
            patch(
                "ai_assistant.providers.gigachat_provider.urllib.request.urlopen",
                side_effect=fake_urlopen,
            ),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            r = self._client(user).post(
                URL, {"message": "привет", "context": "general"}, format="json"
            )

        assert r.status_code == status.HTTP_200_OK, r.data
        assert r.data["answer"] == "giga-retry-ok"
        assert call_count == 4

    # ------------------------------------------------------------------
    # GigaChat: all attempts fail → view returns 503
    # ------------------------------------------------------------------

    def test_gigachat_all_retries_exhausted_returns_503(self, django_user_model):
        """GigaChat: OAuth OK, all chat attempts exhausted → view returns 503."""
        from ai_assistant.providers.gigachat_provider import GigaChatProvider

        user = self._make_user(django_user_model, "giga_retry_fail")
        provider = GigaChatProvider(
            credentials="base64creds==",
            verify_ssl=False,
            retry_attempts=3,
            retry_backoff_base=0.0,
        )

        def fake_urlopen(req, context=None):
            if "oauth" in req.full_url:
                return _giga_urlopen_mock(_GIGA_OAUTH_BYTES)
            raise _make_http_error(503)

        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider),
            patch(
                "ai_assistant.providers.gigachat_provider.urllib.request.urlopen",
                side_effect=fake_urlopen,
            ),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            r = self._client(user).post(
                URL, {"message": "привет", "context": "general"}, format="json"
            )

        assert r.status_code == status.HTTP_503_SERVICE_UNAVAILABLE
        assert "detail" in r.data
        assert r.data["detail"]

    # ------------------------------------------------------------------
    # YandexGPT: OSError (network glitch) retried → eventual 200
    # ------------------------------------------------------------------

    def test_yandex_network_error_retried_returns_200(self, django_user_model):
        """YandexGPT: OSError on first attempt → retry → success → view returns 200."""
        from ai_assistant.providers.yandexgpt_provider import YandexGPTProvider

        user = self._make_user(django_user_model, "yandex_oserr_ok")
        provider = YandexGPTProvider(
            api_key="y-key", folder_id="folder123", retry_attempts=3, retry_backoff_base=0.0
        )
        call_count = 0

        def fake_urlopen(req, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise OSError("connection reset")
            return _yandex_urlopen_mock("recovered")

        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider),
            patch(
                "ai_assistant.providers.yandexgpt_provider.urllib.request.urlopen",
                side_effect=fake_urlopen,
            ),
            patch("ai_assistant.providers.retry.time.sleep"),
        ):
            r = self._client(user).post(
                URL, {"message": "тест", "context": "general"}, format="json"
            )

        assert r.status_code == status.HTTP_200_OK, r.data
        assert r.data["answer"] == "recovered"
        assert call_count == 2


# ---------------------------------------------------------------------------
# business_meta structured block in shop AI responses
# ---------------------------------------------------------------------------


@pytest.mark.django_db
class TestBusinessMetaInShopResponse:
    """
    Verify that `business_meta` is present in the chat response payload when
    context=shop and a recognisable business intent is detected.

    All required fields must be present and have the correct types so that the
    frontend can render enterprise UI indicators without parsing assistant text.
    """

    _REQUIRED_META_KEYS = {
        "detected_vertical",
        "scenario_name",
        "confidence_level",
        "coverage_score",
        "available_domains",
        "missing_domains",
        "strict_vertical",
        "critic_status",
        "revision_attempted",
        "procurement_ready",
        "rfq_recommended",
        "honesty_notice",
    }

    def _make_user(self, django_user_model, username="metauser"):
        return django_user_model.objects.create_user(
            username=username, email=f"{username}@example.com", password="pw"
        )

    def _client(self, user) -> APIClient:
        c = APIClient()
        c.force_authenticate(user=user)
        return c

    def test_business_meta_present_for_coffee_shop_intent(self, django_user_model):
        """context=shop + кофейня keyword → business_meta returned with all required keys."""
        user = self._make_user(django_user_model, "meta_coffee")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("ok")),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]),
        ):
            r = self._client(user).post(
                URL,
                {"message": "Что нужно для открытия кофейни?", "context": "shop"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        meta = r.data.get("business_meta")
        assert meta is not None, "business_meta должен быть в ответе для shop + бизнес-интент"
        for key in self._REQUIRED_META_KEYS:
            assert key in meta, f"Ключ '{key}' отсутствует в business_meta"

    def test_business_meta_detected_vertical_matches_intent(self, django_user_model):
        """detected_vertical в business_meta соответствует распознанному бизнес-интенту."""
        user = self._make_user(django_user_model, "meta_vertical")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("ok")),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]),
        ):
            r = self._client(user).post(
                URL,
                {"message": "Хочу открыть кофейню в Казани", "context": "shop"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        meta = r.data.get("business_meta")
        assert meta is not None
        assert meta["detected_vertical"] == "coffee_shop"

    def test_business_meta_confidence_level_is_valid_choice(self, django_user_model):
        """confidence_level — одно из допустимых значений ('high'/'medium'/'low')."""
        user = self._make_user(django_user_model, "meta_conf")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("ok")),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]),
        ):
            r = self._client(user).post(
                URL,
                {"message": "открыть кофейню, бюджет 2 млн", "context": "shop"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        meta = r.data.get("business_meta")
        assert meta is not None
        assert meta["confidence_level"] in ("high", "medium", "low")

    def test_business_meta_coverage_score_is_float_between_0_and_1(self, django_user_model):
        """coverage_score — float в диапазоне [0, 1]."""
        user = self._make_user(django_user_model, "meta_score")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("ok")),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]),
        ):
            r = self._client(user).post(
                URL,
                {"message": "оснастить beauty-салон", "context": "shop"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        meta = r.data.get("business_meta")
        assert meta is not None
        score = meta["coverage_score"]
        assert isinstance(score, (int, float)), f"coverage_score должен быть числом, получено: {type(score)}"
        assert 0.0 <= float(score) <= 1.0, f"coverage_score вне диапазона [0,1]: {score}"

    def test_business_meta_domains_are_lists(self, django_user_model):
        """available_domains и missing_domains — списки строк."""
        user = self._make_user(django_user_model, "meta_domains")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("ok")),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]),
        ):
            r = self._client(user).post(
                URL,
                {"message": "запустить ресторан с кухней", "context": "shop"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        meta = r.data.get("business_meta")
        assert meta is not None
        assert isinstance(meta["available_domains"], list)
        assert isinstance(meta["missing_domains"], list)

    def test_business_meta_low_coverage_has_honesty_notice(self, django_user_model):
        """При низком coverage (пустой каталог) honesty_notice непустой."""
        user = self._make_user(django_user_model, "meta_honest")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("ok")),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]),
        ):
            r = self._client(user).post(
                URL,
                {"message": "открыть кофейню", "context": "shop"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        meta = r.data.get("business_meta")
        assert meta is not None
        # Low coverage (empty catalog) → honesty_notice must be non-empty
        if meta["coverage_score"] < 0.7:
            assert meta["honesty_notice"], "honesty_notice должен быть непустым при низком coverage"

    def test_business_meta_absent_for_non_shop_context(self, django_user_model):
        """business_meta не возвращается для context != shop."""
        user = self._make_user(django_user_model, "meta_absent")
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("ok")):
            r = self._client(user).post(
                URL,
                {"message": "открыть кофейню", "context": "general"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        # For non-shop contexts business_meta should be null/absent
        assert r.data.get("business_meta") is None

    def test_business_meta_absent_when_no_business_intent(self, django_user_model):
        """business_meta = null когда нет распознанного бизнес-интента."""
        user = self._make_user(django_user_model, "meta_nointent")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("ok")),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]),
        ):
            r = self._client(user).post(
                URL,
                {"message": "какой сегодня курс доллара?", "context": "shop"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK, r.data
        # No business intent → business_meta should be null
        assert r.data.get("business_meta") is None
