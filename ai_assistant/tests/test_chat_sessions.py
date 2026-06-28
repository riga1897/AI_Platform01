"""Тесты ChatSession + ChatMessage + session_id в AIChatView."""

from __future__ import annotations

import json
import uuid
from datetime import date
from unittest.mock import MagicMock, patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.models import ChatMessage, ChatSession
from ai_assistant.providers.base import LLMResponse

pytestmark = pytest.mark.django_db

URL = "/api/v1/ai/chat/"


def _mock_provider(content: str = "ok") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = LLMResponse(
        content=content, tokens_input=1, tokens_output=1
    )
    return provider


def _make_user(django_user_model, username: str = "sessuser"):
    return django_user_model.objects.create_user(
        username=username, email=f"{username}@test.com", password="pw"
    )


def _client(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


# ------------------------------------------------------------------
# Model tests
# ------------------------------------------------------------------


class TestChatSessionModel:
    def test_str(self, django_user_model):
        user = _make_user(django_user_model, "ms1")
        session = ChatSession.objects.create(user=user, context="shop")
        assert "shop" in str(session)
        assert str(session.session_key) in str(session)

    def test_session_key_is_unique(self, django_user_model):
        user = _make_user(django_user_model, "ms2")
        s1 = ChatSession.objects.create(user=user)
        s2 = ChatSession.objects.create(user=user)
        assert s1.session_key != s2.session_key

    def test_default_context_blank(self, django_user_model):
        user = _make_user(django_user_model, "ms3")
        s = ChatSession.objects.create(user=user)
        assert s.context == ""


class TestChatMessageModel:
    def test_str(self, django_user_model):
        user = _make_user(django_user_model, "mm1")
        session = ChatSession.objects.create(user=user, context="shop")
        msg = ChatMessage.objects.create(session=session, role="user", content="Привет")
        assert "user" in str(msg)

    def test_ordering(self, django_user_model):
        user = _make_user(django_user_model, "mm2")
        session = ChatSession.objects.create(user=user)
        m1 = ChatMessage.objects.create(session=session, role="user", content="first")
        m2 = ChatMessage.objects.create(session=session, role="assistant", content="second")
        msgs = list(session.messages.all())
        assert msgs[0].pk == m1.pk
        assert msgs[1].pk == m2.pk


# ------------------------------------------------------------------
# AIChatView session_id integration
# ------------------------------------------------------------------


class TestChatViewSessions:
    def test_new_session_created_without_session_id(self, django_user_model):
        user = _make_user(django_user_model, "ns1")

        class _FakeP:
            pk = 99
            id = 99
            name = "TestProd"
            price = "100.00"
            currency = "RUB"
            stock = 1
            brand = ""
            description = ""
            category = None

        # LLM returns plain text (no tool_call) → tools are NOT pre-executed
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_provider("Hello")),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[_FakeP()]),
        ):
            r = _client(user).post(URL, {"message": "Hi", "context": "shop"}, format="json")
        assert r.status_code == status.HTTP_200_OK
        assert "session_key" in r.data
        assert ChatSession.objects.filter(user=user).count() == 1
        session = ChatSession.objects.get(user=user)
        assert session.context == "shop"
        assert ChatMessage.objects.filter(session=session).count() == 2

    def test_existing_session_loads_history(self, django_user_model):
        user = _make_user(django_user_model, "es1")
        session = ChatSession.objects.create(user=user, context="general")
        ChatMessage.objects.create(session=session, role="user", content="prev_user")
        ChatMessage.objects.create(session=session, role="assistant", content="prev_bot")

        provider = _mock_provider("new_reply")
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider):
            r = _client(user).post(
                URL,
                {"message": "new_msg", "session_id": str(session.session_key)},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        call_messages = provider.chat.call_args.args[0]
        contents = [m["content"] for m in call_messages]
        assert "prev_user" in contents
        assert "prev_bot" in contents

    def test_session_messages_saved_after_reply(self, django_user_model):
        user = _make_user(django_user_model, "sm1")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("Answer"),
        ):
            r = _client(user).post(URL, {"message": "Question?", "context": "general"}, format="json")
        key = r.data["session_key"]
        session = ChatSession.objects.get(session_key=key)
        msgs = list(session.messages.all())
        assert len(msgs) == 2
        assert msgs[0].role == "user"
        assert msgs[0].content == "Question?"
        assert msgs[1].role == "assistant"
        assert msgs[1].content == "Answer"

    def test_wrong_user_cannot_use_others_session(self, django_user_model):
        user1 = _make_user(django_user_model, "ou1")
        user2 = _make_user(django_user_model, "ou2")
        session = ChatSession.objects.create(user=user1, context="shop")

        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("ok"),
        ):
            r = _client(user2).post(
                URL,
                {"message": "hack", "session_id": str(session.session_key)},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        new_key = r.data["session_key"]
        assert str(new_key) != str(session.session_key)

    def test_invalid_session_id_creates_new(self, django_user_model):
        user = _make_user(django_user_model, "inv1")
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("ok"),
        ):
            r = _client(user).post(
                URL,
                {"message": "test", "session_id": str(uuid.uuid4())},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        assert ChatSession.objects.filter(user=user).count() == 1

    def test_shop_context_injects_product_rag(self, django_user_model):
        """
        LLM receives tool schemas in system prompt; when it responds with a
        search_products tool_call, the tool is executed and the result is fed
        back before the final text answer is produced.
        """
        user = _make_user(django_user_model, "rag1")

        class _FakeProduct:
            pk = 1
            id = 1
            name = "Смартфон X"
            price = "29990.00"
            currency = "RUB"
            stock = 5
            brand = "TechBrand"
            description = "Флагман"
            category = None

        # LLM: round 1 → tool_call, round 2 → final text
        provider = MagicMock()
        provider.chat.side_effect = [
            LLMResponse(
                content='{"tool_call": {"name": "search_products", "arguments": {"query": "Что выбрать?"}}}',
                tokens_input=5, tokens_output=10,
            ),
            LLMResponse(
                content="Рекомендую смартфон X",
                tokens_input=20, tokens_output=8,
            ),
        ]

        search_payload = {
            "query": "Что выбрать?",
            "found": 1,
            "products": [{"id": 1, "name": "Смартфон X", "price": "29990.00",
                          "currency": "RUB", "stock": 5, "category": ""}],
        }

        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider),
            patch(
                "ai_assistant.views_shopping.retrieve_products",
                return_value=[_FakeProduct()],
            ) as mock_rag,
            patch(
                "ai_assistant.views_shopping.search_products",
                return_value=search_payload,
            ) as mock_search,
        ):
            r = _client(user).post(
                URL, {"message": "Что выбрать?", "context": "shop"}, format="json"
            )
        assert r.status_code == status.HTTP_200_OK
        mock_rag.assert_called_once()
        mock_search.assert_called_once_with("Что выбрать?", in_stock_only=True)
        # System prompt must include tool schemas injected from TOOLS_PROMPT_BLOCK
        first_call_sys = provider.chat.call_args_list[0].args[0][0]["content"]
        assert "search_products" in first_call_sys
        assert "tool_call" in first_call_sys
        assert r.data["answer"] == "Рекомендую смартфон X"
        assert r.data["products"][0]["name"] == "Смартфон X"

    def test_shop_context_empty_rag_still_calls_llm_with_orchestration(self, django_user_model):
        """Когда RAG пустой, чат все равно дает содержательный ответ через LLM."""
        user = _make_user(django_user_model, "rag_empty")
        provider = _mock_provider("Давайте уточним бюджет и формат точки.")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[]),
        ):
            r = _client(user).post(
                URL, {"message": "Найди несуществующее", "context": "shop"}, format="json"
            )
        assert r.status_code == status.HTTP_200_OK
        assert r.data["products"] == []
        assert "давайте уточним" in r.data["answer"].lower()
        assert "ai orchestration stages" in r.data["answer"].lower()
        assert r.data["provider"] != "deterministic_fallback"
        provider.chat.assert_called_once()

    def test_non_shop_context_no_product_rag(self, django_user_model):
        user = _make_user(django_user_model, "nrag1")
        provider = _mock_provider("ok")
        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider),
            patch(
                "ai_assistant.views_shopping.retrieve_products",
            ) as mock_rag,
            patch("ai_assistant.views_shopping.search_products") as mock_search,
        ):
            r = _client(user).post(
                URL, {"message": "test", "context": "b2b"}, format="json"
            )
        assert r.status_code == status.HTTP_200_OK
        mock_rag.assert_not_called()
        mock_search.assert_not_called()

    def test_shop_context_calls_product_tools_loop(self, django_user_model):
        """
        Schema-driven tool-calling loop: LLM sequentially selects
        search_products → get_product_details → check_stock via tool_call JSON,
        each tool is executed and the structured result fed back before the
        final text answer is produced.
        """
        user = _make_user(django_user_model, "tool_loop")

        class _FakeP:
            pk = 10
            id = 10
            name = "Ноутбук Pro"
            price = "59990.00"
            currency = "RUB"
            stock = 3
            brand = "TechCo"
            description = "Мощный"
            category = None

        # LLM: 3 tool_call rounds + 1 final answer
        provider = MagicMock()
        provider.chat.side_effect = [
            LLMResponse(
                content='{"tool_call": {"name": "search_products", "arguments": {"query": "Ноутбук", "in_stock_only": true}}}',
                tokens_input=5, tokens_output=12,
            ),
            LLMResponse(
                content='{"tool_call": {"name": "get_product_details", "arguments": {"product_id": 10}}}',
                tokens_input=18, tokens_output=12,
            ),
            LLMResponse(
                content='{"tool_call": {"name": "check_stock", "arguments": {"product_id": 10}}}',
                tokens_input=30, tokens_output=12,
            ),
            LLMResponse(
                content="Вот что нашли: Ноутбук Pro в наличии 3 шт.",
                tokens_input=50, tokens_output=15,
            ),
        ]

        search_payload = {
            "query": "Ноутбук", "found": 1,
            "products": [{"id": 10, "name": "Ноутбук Pro", "price": "59990.00",
                          "currency": "RUB", "stock": 3, "category": ""}],
        }
        details_payload = {
            "id": 10, "name": "Ноутбук Pro", "brand": "TechCo", "model": "Pro",
            "sku": "NB10", "category": "", "price": "59990.00",
            "currency": "RUB", "stock": 3, "description": "Мощный",
        }
        stock_payload = {
            "product_id": 10, "name": "Ноутбук Pro",
            "supplier_stock": 3, "nodes": [], "total": 3,
        }

        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[_FakeP()]),
            patch(
                "ai_assistant.views_shopping.search_products",
                return_value=search_payload,
            ) as mock_search,
            patch(
                "ai_assistant.views_shopping.get_product_details",
                return_value=details_payload,
            ) as mock_details,
            patch(
                "ai_assistant.views_shopping.check_stock",
                return_value=stock_payload,
            ) as mock_stock,
        ):
            r = _client(user).post(
                URL, {"message": "Ноутбук", "context": "shop"}, format="json"
            )
        assert r.status_code == status.HTTP_200_OK
        # All 3 tools must have been called by the loop
        mock_search.assert_called_once_with("Ноутбук", in_stock_only=True)
        mock_details.assert_called_once_with(10)
        mock_stock.assert_called_once_with(10)
        # LLM was called 4 times (3 tool rounds + 1 final)
        assert provider.chat.call_count == 4
        assert "Ноутбук Pro" in r.data["answer"]

    def test_shop_tool_call_malformed_arguments_returns_graceful_response(
        self, django_user_model
    ):
        """
        Regression: if LLM emits a tool_call with invalid/missing arguments
        (e.g., non-integer product_id), the view must return a 200 with the
        LLM's final answer — never a generic 503.
        """
        user = _make_user(django_user_model, "malform1")

        class _FakeP:
            pk = 5
            id = 5
            name = "Prod"
            price = "10.00"
            currency = "RUB"
            stock = 2
            brand = ""
            description = ""
            category = None

        # LLM: round 1 → tool_call with bad product_id ("abc"), round 2 → final
        provider = MagicMock()
        provider.chat.side_effect = [
            LLMResponse(
                content='{"tool_call": {"name": "get_product_details", "arguments": {"product_id": "abc"}}}',
                tokens_input=5, tokens_output=10,
            ),
            LLMResponse(
                content="Вот информация о товаре.",
                tokens_input=15, tokens_output=8,
            ),
        ]

        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider),
            patch("ai_assistant.views_shopping.retrieve_products", return_value=[_FakeP()]),
        ):
            r = _client(user).post(
                URL, {"message": "Расскажи о товаре", "context": "shop"}, format="json"
            )

        # Must return 200, not 503
        assert r.status_code == status.HTTP_200_OK
        assert r.data["answer"] == "Вот информация о товаре."


# ------------------------------------------------------------------
# AIChatSessionsView
# ------------------------------------------------------------------

SESSIONS_URL = "/api/v1/ai/sessions/"
SESSION_DETAIL_URL = "/api/v1/ai/sessions/{key}/"


class TestAIChatSessionsView:
    def test_unauthenticated_401(self):
        r = APIClient().get(SESSIONS_URL)
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_returns_empty_list_no_sessions(self, django_user_model):
        user = _make_user(django_user_model, "sl_empty")
        r = APIClient()
        r.force_authenticate(user=user)
        resp = r.get(SESSIONS_URL)
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data == []

    def test_returns_sessions_for_current_user(self, django_user_model):
        user = _make_user(django_user_model, "sl_user1")
        other = _make_user(django_user_model, "sl_other")
        s1 = ChatSession.objects.create(user=user, context="shop")
        s2 = ChatSession.objects.create(user=user, context="b2b")
        ChatSession.objects.create(user=other, context="general")
        c = APIClient()
        c.force_authenticate(user=user)
        resp = c.get(SESSIONS_URL)
        assert resp.status_code == status.HTTP_200_OK
        ids = {item["session_id"] for item in resp.data}
        assert str(s1.session_key) in ids
        assert str(s2.session_key) in ids
        assert len(resp.data) == 2

    def test_response_shape(self, django_user_model):
        user = _make_user(django_user_model, "sl_shape")
        s = ChatSession.objects.create(user=user, context="shop")
        ChatMessage.objects.create(session=s, role="user", content="Привет")
        c = APIClient()
        c.force_authenticate(user=user)
        resp = c.get(SESSIONS_URL)
        assert resp.status_code == status.HTTP_200_OK
        item = resp.data[0]
        assert "session_id" in item
        assert "context" in item
        assert "created_at" in item
        assert "updated_at" in item
        assert item["message_count"] == 1
        assert item["context"] == "shop"

    def test_max_20_sessions_returned(self, django_user_model):
        user = _make_user(django_user_model, "sl_max")
        for i in range(25):
            ChatSession.objects.create(user=user, context="general")
        c = APIClient()
        c.force_authenticate(user=user)
        resp = c.get(SESSIONS_URL)
        assert resp.status_code == status.HTTP_200_OK
        assert len(resp.data) == 20

    @pytest.mark.flaky(reruns=2)
    def test_ordered_by_updated_at_desc(self, django_user_model):
        import time
        user = _make_user(django_user_model, "sl_order")
        s1 = ChatSession.objects.create(user=user, context="shop")
        time.sleep(0.02)
        s2 = ChatSession.objects.create(user=user, context="b2b")
        c = APIClient()
        c.force_authenticate(user=user)
        resp = c.get(SESSIONS_URL)
        assert resp.status_code == status.HTTP_200_OK
        assert resp.data[0]["session_id"] == str(s2.session_key)
        assert resp.data[1]["session_id"] == str(s1.session_key)


# ------------------------------------------------------------------
# AIChatSessionDetailView — GET & DELETE /api/v1/ai/sessions/{id}/
# ------------------------------------------------------------------

SESSION_DETAIL_URL = "/api/v1/ai/sessions/{}/"


class TestAIChatSessionDetailView:
    def test_get_unauthenticated_401(self):
        r = APIClient().get(SESSION_DETAIL_URL.format(uuid.uuid4()))
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_delete_unauthenticated_401(self):
        r = APIClient().delete(SESSION_DETAIL_URL.format(uuid.uuid4()))
        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_get_not_found_404(self, django_user_model):
        user = _make_user(django_user_model, "sd_notfound")
        c = _client(user)
        r = c.get(SESSION_DETAIL_URL.format(uuid.uuid4()))
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_get_other_users_session_404(self, django_user_model):
        owner = _make_user(django_user_model, "sd_owner")
        other = _make_user(django_user_model, "sd_other")
        session = ChatSession.objects.create(user=owner, context="shop")
        c = _client(other)
        r = c.get(SESSION_DETAIL_URL.format(session.session_key))
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_get_returns_session_with_messages(self, django_user_model):
        user = _make_user(django_user_model, "sd_get")
        session = ChatSession.objects.create(user=user, context="shop")
        ChatMessage.objects.create(session=session, role="user", content="Привет")
        ChatMessage.objects.create(session=session, role="assistant", content="Здравствуйте!")
        c = _client(user)
        r = c.get(SESSION_DETAIL_URL.format(session.session_key))
        assert r.status_code == status.HTTP_200_OK
        assert r.data["session_id"] == str(session.session_key)
        assert r.data["context"] == "shop"
        assert r.data["message_count"] == 2
        assert len(r.data["messages"]) == 2
        assert r.data["messages"][0]["role"] == "user"
        assert r.data["messages"][0]["content"] == "Привет"
        assert r.data["messages"][1]["role"] == "assistant"
        assert r.data["messages"][1]["content"] == "Здравствуйте!"

    def test_get_response_shape(self, django_user_model):
        user = _make_user(django_user_model, "sd_shape")
        session = ChatSession.objects.create(user=user, context="general")
        ChatMessage.objects.create(session=session, role="user", content="Тест")
        c = _client(user)
        r = c.get(SESSION_DETAIL_URL.format(session.session_key))
        assert r.status_code == status.HTTP_200_OK
        assert "session_id" in r.data
        assert "context" in r.data
        assert "created_at" in r.data
        assert "updated_at" in r.data
        assert "message_count" in r.data
        assert "messages" in r.data
        msg = r.data["messages"][0]
        assert "role" in msg
        assert "content" in msg
        assert "message_id" in msg

    def test_get_empty_session_messages_list(self, django_user_model):
        user = _make_user(django_user_model, "sd_empty")
        session = ChatSession.objects.create(user=user, context="b2b")
        c = _client(user)
        r = c.get(SESSION_DETAIL_URL.format(session.session_key))
        assert r.status_code == status.HTTP_200_OK
        assert r.data["messages"] == []
        assert r.data["message_count"] == 0

    def test_delete_own_session_204(self, django_user_model):
        user = _make_user(django_user_model, "sd_del")
        session = ChatSession.objects.create(user=user, context="shop")
        ChatMessage.objects.create(session=session, role="user", content="Hi")
        c = _client(user)
        r = c.delete(SESSION_DETAIL_URL.format(session.session_key))
        assert r.status_code == status.HTTP_204_NO_CONTENT
        assert not ChatSession.objects.filter(pk=session.pk).exists()
        assert not ChatMessage.objects.filter(session=session).exists()

    def test_delete_other_users_session_404(self, django_user_model):
        owner = _make_user(django_user_model, "sd_delown")
        other = _make_user(django_user_model, "sd_deloth")
        session = ChatSession.objects.create(user=owner, context="shop")
        c = _client(other)
        r = c.delete(SESSION_DETAIL_URL.format(session.session_key))
        assert r.status_code == status.HTTP_404_NOT_FOUND
        assert ChatSession.objects.filter(pk=session.pk).exists()

    def test_delete_nonexistent_session_404(self, django_user_model):
        user = _make_user(django_user_model, "sd_delne")
        c = _client(user)
        r = c.delete(SESSION_DETAIL_URL.format(uuid.uuid4()))
        assert r.status_code == status.HTTP_404_NOT_FOUND

    def test_messages_returned_in_chronological_order(self, django_user_model):
        user = _make_user(django_user_model, "sd_order")
        session = ChatSession.objects.create(user=user, context="general")
        m1 = ChatMessage.objects.create(session=session, role="user", content="First")
        m2 = ChatMessage.objects.create(session=session, role="assistant", content="Second")
        c = _client(user)
        r = c.get(SESSION_DETAIL_URL.format(session.session_key))
        assert r.status_code == status.HTTP_200_OK
        assert r.data["messages"][0]["message_id"] == m1.pk
        assert r.data["messages"][1]["message_id"] == m2.pk


# ------------------------------------------------------------------
# product_id persistence across chat session resumptions (Task #229)
# ------------------------------------------------------------------


def _make_product(django_user_model):
    """Create a minimal Product for testing product_id persistence."""
    from network.models import Category, NetworkNode, Product

    node = NetworkNode.objects.create(
        name="Test Node",
        node_type="FACTORY",
        country="RU",
        city="Moscow",
        email="node@test.ru",
        street="Ленина",
        house_number="1",
    )
    cat = Category.objects.create(name="Electronics", slug="electronics-pid")
    return Product.objects.create(
        name="Test Phone",
        model="X1",
        price="999.00",
        currency="RUB",
        stock=10,
        release_date=date(2024, 1, 1),
        network_node=node,
        category=cat,
    )


class TestProductIdPersistence:
    """product_id is stored on ChatSession and restored on session resume."""

    def test_product_id_stored_on_new_session(self, django_user_model):
        """When product_id is sent on the first request, it is saved to the session."""
        user = _make_user(django_user_model, "pid_new")
        product = _make_product(django_user_model)

        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("ok"),
        ):
            r = _client(user).post(
                URL,
                {"message": "Tell me about this", "context": "general", "product_id": product.pk},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        session_key = r.data["session_key"]
        session = ChatSession.objects.get(session_key=session_key)
        assert session.product_id == product.pk

    def test_product_id_restored_on_resume_without_product_id(self, django_user_model):
        """
        On session resume, if client omits product_id, the stored product_id
        is used so the system prompt includes product context.
        """
        user = _make_user(django_user_model, "pid_resume")
        product = _make_product(django_user_model)

        session = ChatSession.objects.create(
            user=user,
            context="general",
            product_id=product.pk,
        )

        provider = _mock_provider("answer")
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider):
            r = _client(user).post(
                URL,
                {"message": "What about warranty?", "session_id": str(session.session_key)},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        # The system prompt must contain the product block (product name present)
        call_messages = provider.chat.call_args.args[0]
        system_content = call_messages[0]["content"]
        assert product.name in system_content

    def test_product_id_updated_when_client_sends_new_product_id(self, django_user_model):
        """
        If client sends a different product_id on resume, the session is updated
        to store the new product_id.
        """
        from network.models import Product

        user = _make_user(django_user_model, "pid_update")
        product1 = _make_product(django_user_model)
        product2 = Product.objects.create(
            name="Test Laptop",
            model="L1",
            price="1999.00",
            currency="RUB",
            stock=5,
            release_date=date(2024, 1, 1),
            network_node=product1.network_node,
            category=product1.category,
        )

        session = ChatSession.objects.create(
            user=user,
            context="general",
            product_id=product1.pk,
        )

        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("ok"),
        ):
            r = _client(user).post(
                URL,
                {
                    "message": "Compare these",
                    "session_id": str(session.session_key),
                    "product_id": product2.pk,
                },
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        session.refresh_from_db()
        assert session.product_id == product2.pk

    def test_product_id_none_on_session_without_product(self, django_user_model):
        """Session created without product_id stores None."""
        user = _make_user(django_user_model, "pid_none")

        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("ok"),
        ):
            r = _client(user).post(
                URL,
                {"message": "Hello", "context": "general"},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        session_key = r.data["session_key"]
        session = ChatSession.objects.get(session_key=session_key)
        assert session.product_id is None

    def test_session_product_not_overwritten_when_client_omits_product_id(self, django_user_model):
        """
        When client resumes session without product_id, the stored product_id
        on the session must not be cleared — it persists.
        """
        user = _make_user(django_user_model, "pid_persist")
        product = _make_product(django_user_model)

        session = ChatSession.objects.create(
            user=user,
            context="general",
            product_id=product.pk,
        )

        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("ok"),
        ):
            _client(user).post(
                URL,
                {"message": "Follow-up?", "session_id": str(session.session_key)},
                format="json",
            )
        session.refresh_from_db()
        assert session.product_id == product.pk

    def test_session_resume_without_stored_product_id_no_block(self, django_user_model):
        """If session has no stored product_id, the product block is not injected into the prompt."""
        user = _make_user(django_user_model, "pid_noblk")
        session = ChatSession.objects.create(user=user, context="general", product_id=None)

        provider = _mock_provider("ok")
        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=provider):
            r = _client(user).post(
                URL,
                {"message": "вопрос", "session_id": str(session.session_key)},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        sys_prompt = provider.chat.call_args.args[0][0]["content"]
        assert "Пользователь сейчас смотрит товар" not in sys_prompt


# ------------------------------------------------------------------
# Message trim tests
# ------------------------------------------------------------------


class TestChatSessionMessageTrim:
    """Tests for the per-session message cap (_trim_session_messages)."""

    def _seed_messages(self, session: ChatSession, count: int) -> None:
        """Pre-populate *session* with *count* messages (alternating user/assistant)."""
        roles = [ChatMessage.Role.USER, ChatMessage.Role.ASSISTANT]
        ChatMessage.objects.bulk_create(
            [
                ChatMessage(
                    session=session,
                    role=roles[i % 2],
                    content=f"msg-{i}",
                    was_complex=False,
                )
                for i in range(count)
            ]
        )

    def test_trim_removes_oldest_when_limit_exceeded(self, django_user_model):
        """After a new message pair pushes the count over the cap, oldest msgs are deleted."""
        user = _make_user(django_user_model, "trim_basic")
        session = ChatSession.objects.create(user=user, context="general")

        # Pre-seed 198 messages (just below the default 200 limit).
        self._seed_messages(session, 198)
        assert session.messages.count() == 198

        # One more POST adds 2 messages → total 200 (at the boundary, no trim yet).
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("reply-at-limit"),
        ):
            r = _client(user).post(
                URL,
                {"message": "at boundary", "session_id": str(session.session_key)},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        assert session.messages.count() == 200

        # Another POST adds 2 more → total would be 202; trim brings it back to 200.
        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider("reply-over-limit"),
        ):
            r2 = _client(user).post(
                URL,
                {"message": "over limit", "session_id": str(session.session_key)},
                format="json",
            )
        assert r2.status_code == status.HTTP_200_OK
        assert session.messages.count() == 200

    def test_trim_keeps_newest_messages(self, django_user_model):
        """The most recent messages (including the just-saved pair) must survive the trim."""
        user = _make_user(django_user_model, "trim_newest")
        session = ChatSession.objects.create(user=user, context="general")

        # Seed 200 existing messages.
        self._seed_messages(session, 200)

        new_question = "newest question stays"
        new_answer = "newest answer stays"

        with patch(
            "ai_assistant.views_shopping.get_llm_provider",
            return_value=_mock_provider(new_answer),
        ):
            r = _client(user).post(
                URL,
                {"message": new_question, "session_id": str(session.session_key)},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        assert session.messages.count() == 200

        contents = list(session.messages.order_by("id").values_list("content", flat=True))
        assert new_question in contents
        assert new_answer in contents

    def test_trim_disabled_when_max_is_zero(self, django_user_model):
        """When CHAT_SESSION_MAX_MESSAGES=0 the cap is disabled and messages accumulate."""
        user = _make_user(django_user_model, "trim_disabled")
        session = ChatSession.objects.create(user=user, context="general")
        self._seed_messages(session, 200)

        with (
            patch(
                "ai_assistant.views_shopping.get_llm_provider",
                return_value=_mock_provider("ok"),
            ),
            patch(
                "ai_assistant.views_shopping.app_settings.chat_session_max_messages",
                new=0,
            ),
        ):
            r = _client(user).post(
                URL,
                {"message": "no cap", "session_id": str(session.session_key)},
                format="json",
            )
        assert r.status_code == status.HTTP_200_OK
        assert session.messages.count() == 202

    def test_trim_unit_function_directly(self, django_user_model):
        """Unit test for _trim_session_messages helper in isolation."""
        from ai_assistant.views_shopping import _trim_session_messages

        user = _make_user(django_user_model, "trim_unit")
        session = ChatSession.objects.create(user=user, context="general")
        self._seed_messages(session, 10)

        _trim_session_messages(session, max_messages=7)

        assert session.messages.count() == 7

    def test_trim_noop_when_below_limit(self, django_user_model):
        """No messages are deleted when the count is already within the limit."""
        from ai_assistant.views_shopping import _trim_session_messages

        user = _make_user(django_user_model, "trim_noop")
        session = ChatSession.objects.create(user=user, context="general")
        self._seed_messages(session, 5)

        _trim_session_messages(session, max_messages=10)

        assert session.messages.count() == 5
