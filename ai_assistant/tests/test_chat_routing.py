"""
Тесты умной маршрутизации чата:
- _classify_chat_message()  — классификатор сложности сообщений
- AIChatView.post()         — гибридный эндпоинт: 200 (простой) / 202 (сложный)
"""

from __future__ import annotations

import threading
from unittest.mock import MagicMock, patch

import pytest
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.models import AgentPipeline
from ai_assistant.providers.base import LLMResponse
from ai_assistant.views_shopping import _classify_chat_message

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _mock_llm_provider(content: str = "ok") -> MagicMock:
    p = MagicMock()
    p.chat.return_value = LLMResponse(content=content, tokens_input=1, tokens_output=1)
    return p


def _make_user(django_user_model, username: str = "routeuser"):
    return django_user_model.objects.create_user(
        username=username, email=f"{username}@example.com", password="pw"
    )


def _auth_client(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user=user)
    return c


CHAT_URL = "/api/v1/ai/chat/"


# ---------------------------------------------------------------------------
# Unit: _classify_chat_message
# ---------------------------------------------------------------------------

class TestClassifyChatMessage:
    def test_simple_question_shop_context(self):
        assert _classify_chat_message("Есть ли в наличии iPhone?", "shop") is False

    def test_simple_question_no_context(self):
        assert _classify_chat_message("Что входит в заказ?", None) is False

    def test_strong_keyword_always_complex(self):
        assert _classify_chat_message("проанализируй наш рынок", "shop") is True

    def test_strong_keyword_compare_suppliers(self):
        assert _classify_chat_message("сравни поставщиков и реши с кем работать", "b2b") is True

    def test_strong_keyword_strategy(self):
        assert _classify_chat_message("предложи стратегию закупок на квартал", "b2b") is True

    def test_strong_keyword_case_insensitive(self):
        assert _classify_chat_message("Проанализируй рынок смартфонов", "franchise") is True

    def test_moderate_keyword_in_analytical_context(self):
        assert _classify_chat_message("составь план развития сети", "franchise") is True

    def test_moderate_keyword_in_shop_context_not_complex(self):
        assert _classify_chat_message("составь план", "shop") is False

    def test_long_message_in_analytical_context(self):
        long_msg = "a" * 151
        assert _classify_chat_message(long_msg, "dashboard") is True

    def test_long_message_in_shop_context_not_complex(self):
        long_msg = "Расскажи подробнее об этом товаре, " * 5
        assert _classify_chat_message(long_msg, "shop") is False

    def test_b2b_context_with_moderate_keyword(self):
        assert _classify_chat_message("прогноз продаж на год", "b2b") is True

    def test_rfq_context_with_long_message(self):
        long_msg = "Помоги оформить заявку на закупку " * 5
        assert _classify_chat_message(long_msg, "rfq") is True

    def test_wishlist_context_short_message_not_complex(self):
        assert _classify_chat_message("Что лучше купить?", "wishlist") is False

    def test_general_context_not_complex_without_keywords(self):
        assert _classify_chat_message("Как мне войти в систему?", "general") is False

    def test_swot_keyword(self):
        assert _classify_chat_message("Проведи SWOT-анализ нашей сети", None) is True

    def test_empty_message_not_complex(self):
        assert _classify_chat_message("", None) is False

    def test_org_context_with_moderate_keyword(self):
        assert _classify_chat_message("оцени эффективность команды", "org") is True

    def test_long_message_no_context_not_complex(self):
        long_msg = "a" * 200
        assert _classify_chat_message(long_msg, None) is False

    def test_long_message_general_context_not_complex(self):
        long_msg = "Расскажи подробнее о платформе, " * 6
        assert _classify_chat_message(long_msg, "general") is False

    def test_short_strong_keyword_no_context_is_complex(self):
        assert _classify_chat_message("swot", None) is True

    def test_mixed_language_with_strong_keyword_is_complex(self):
        assert _classify_chat_message("Please проанализируй our market", "shop") is True


# ---------------------------------------------------------------------------
# Integration: AIChatView — hybrid routing
# ---------------------------------------------------------------------------

@patch("ai_assistant.views_shopping.retrieve_products", return_value=[])
class TestAIChatViewHybridRouting:
    """
    Тесты гибридного POST /api/v1/ai/chat/.

    Простые вопросы → 200 + поле answer.
    Сложные вопросы → 202 + поле pipeline_id.
    """

    def test_simple_question_returns_200_with_answer(
        self, _mock_retrieve, django_user_model
    ):
        user = _make_user(django_user_model, "simple01")
        client = _auth_client(user)

        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_llm_provider()):
            r = client.post(
                CHAT_URL,
                {"message": "Есть ли в наличии iPhone?", "context": "shop"},
                format="json",
            )

        assert r.status_code == status.HTTP_200_OK
        data = r.json()
        assert "answer" in data
        assert "pipeline_id" not in data or data.get("pipeline_id") is None

    def test_complex_question_returns_202_with_pipeline_id(
        self, _mock_retrieve, django_user_model
    ):
        user = _make_user(django_user_model, "complex01")
        client = _auth_client(user)

        with (
            patch("ai_assistant.views_shopping._classify_chat_message", return_value=True),
            patch("ai_assistant.views_shopping.run_pipeline_task" if False else
                  "ai_assistant.tasks.run_pipeline_task") as _task,
            patch("ai_assistant.agents.router.RouterService.start", return_value={"status": "RUNNING", "message": "", "questions": []}),
        ):
            r = client.post(
                CHAT_URL,
                {"message": "проанализируй наш рынок и предложи стратегию закупок", "context": "b2b"},
                format="json",
            )

        assert r.status_code == status.HTTP_202_ACCEPTED
        data = r.json()
        assert "pipeline_id" in data
        assert data["pipeline_id"] is not None
        assert "answer" in data

    def test_complex_question_creates_agent_pipeline(
        self, _mock_retrieve, django_user_model
    ):
        user = _make_user(django_user_model, "complex02")
        client = _auth_client(user)

        initial_count = AgentPipeline.objects.count()

        with (
            patch("ai_assistant.views_shopping._classify_chat_message", return_value=True),
            patch("ai_assistant.tasks.run_pipeline_task.delay"),
            patch("ai_assistant.agents.router.RouterService.start", return_value={"status": "RUNNING", "message": "", "questions": []}),
        ):
            r = client.post(
                CHAT_URL,
                {"message": "проанализируй наш рынок", "context": "franchise"},
                format="json",
            )

        assert r.status_code == status.HTTP_202_ACCEPTED
        assert AgentPipeline.objects.count() == initial_count + 1

    def test_complex_pipeline_task_contains_context_and_product_block(
        self, _mock_retrieve, django_user_model
    ):
        from datetime import date
        from decimal import Decimal

        from network.models import NetworkNode, Product

        user = _make_user(django_user_model, "complex03")
        client = _auth_client(user)

        node = NetworkNode.objects.create(
            name="N1", node_type="FACTORY", country="RU", city="Msk",
            email="n@e.ru", street="s", house_number="1",
        )
        product = Product.objects.create(
            name="Test Phone", model="TP1", release_date=date(2024, 1, 1),
            network_node=node, price=Decimal("10000"), currency="RUB", stock=5,
        )

        with (
            patch("ai_assistant.views_shopping._classify_chat_message", return_value=True),
            patch("ai_assistant.tasks.run_pipeline_task.delay"),
            patch("ai_assistant.agents.router.RouterService.start", return_value={"status": "RUNNING", "message": "", "questions": []}),
        ):
            r = client.post(
                CHAT_URL,
                {
                    "message": "проанализируй наш рынок",
                    "context": "b2b",
                    "product_id": product.pk,
                },
                format="json",
            )

        assert r.status_code == status.HTTP_202_ACCEPTED
        pipeline = AgentPipeline.objects.filter(created_by=user).first()
        assert pipeline is not None
        assert "Test Phone" in pipeline.task
        assert "Вопрос пользователя" in pipeline.task

    def test_complex_question_dispatches_celery_task(
        self, _mock_retrieve, django_user_model
    ):
        user = _make_user(django_user_model, "complex04")
        client = _auth_client(user)

        with (
            patch("ai_assistant.views_shopping._classify_chat_message", return_value=True),
            patch("ai_assistant.tasks.run_pipeline_task.delay") as mock_delay,
            patch("ai_assistant.agents.router.RouterService.start", return_value={"status": "RUNNING", "message": "", "questions": []}),
        ):
            client.post(
                CHAT_URL,
                {"message": "проанализируй наш рынок", "context": "b2b"},
                format="json",
            )

        mock_delay.assert_called_once()

    def test_simple_question_does_not_dispatch_celery_task(
        self, _mock_retrieve, django_user_model
    ):
        user = _make_user(django_user_model, "simple02")
        client = _auth_client(user)

        with (
            patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_llm_provider()),
            patch("ai_assistant.tasks.run_pipeline_task.delay") as mock_delay,
        ):
            client.post(
                CHAT_URL,
                {"message": "Сколько стоит доставка?", "context": "shop"},
                format="json",
            )

        mock_delay.assert_not_called()

    def test_pipeline_response_contains_placeholder_answer(
        self, _mock_retrieve, django_user_model
    ):
        user = _make_user(django_user_model, "complex05")
        client = _auth_client(user)

        with (
            patch("ai_assistant.views_shopping._classify_chat_message", return_value=True),
            patch("ai_assistant.tasks.run_pipeline_task.delay"),
            patch("ai_assistant.agents.router.RouterService.start", return_value={"status": "RUNNING", "message": "", "questions": []}),
        ):
            r = client.post(
                CHAT_URL,
                {"message": "проанализируй наш рынок", "context": "franchise"},
                format="json",
            )

        data = r.json()
        assert "анализ" in data["answer"].lower() or "🔍" in data["answer"]

    def test_simple_question_no_pipeline_created(
        self, _mock_retrieve, django_user_model
    ):
        user = _make_user(django_user_model, "simple03")
        client = _auth_client(user)
        initial_count = AgentPipeline.objects.count()

        with patch("ai_assistant.views_shopping.get_llm_provider", return_value=_mock_llm_provider()):
            client.post(
                CHAT_URL,
                {"message": "Что входит в заказ?", "context": "general"},
                format="json",
            )

        assert AgentPipeline.objects.count() == initial_count

    def test_pipeline_id_matches_created_pipeline(
        self, _mock_retrieve, django_user_model
    ):
        user = _make_user(django_user_model, "complex06")
        client = _auth_client(user)

        with (
            patch("ai_assistant.views_shopping._classify_chat_message", return_value=True),
            patch("ai_assistant.tasks.run_pipeline_task.delay"),
            patch("ai_assistant.agents.router.RouterService.start", return_value={"status": "RUNNING", "message": "", "questions": []}),
        ):
            r = client.post(
                CHAT_URL,
                {"message": "проанализируй наш рынок", "context": "b2b"},
                format="json",
            )

        data = r.json()
        pipeline = AgentPipeline.objects.filter(created_by=user).first()
        assert pipeline is not None
        assert data["pipeline_id"] == pipeline.pk

    def test_unauthenticated_complex_message_returns_401(
        self, _mock_retrieve
    ):
        anon_client = APIClient()

        r = anon_client.post(
            CHAT_URL,
            {"message": "проанализируй наш рынок", "context": "b2b"},
            format="json",
        )

        assert r.status_code == status.HTTP_401_UNAUTHORIZED

    def test_inactive_user_complex_message_returns_403(
        self, _mock_retrieve, django_user_model
    ):
        user = django_user_model.objects.create_user(
            username="inactive01",
            email="inactive01@example.com",
            password="pw",
            is_active=False,
        )
        client = _auth_client(user)

        r = client.post(
            CHAT_URL,
            {"message": "проанализируй наш рынок", "context": "b2b"},
            format="json",
        )

        assert r.status_code in (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN)

    @pytest.mark.django_db(transaction=True)
    def test_two_concurrent_pipeline_requests_get_separate_ids(
        self, _mock_retrieve, django_user_model
    ):
        user = _make_user(django_user_model, "concurrent01")
        results: list[dict] = []
        errors: list[Exception] = []

        def fire_request() -> None:
            c = _auth_client(user)
            try:
                r = c.post(
                    CHAT_URL,
                    {"message": "проанализируй наш рынок", "context": "b2b"},
                    format="json",
                )
                results.append({"status": r.status_code, "data": r.json()})
            except Exception as exc:
                errors.append(exc)

        with (
            patch("ai_assistant.views_shopping._classify_chat_message", return_value=True),
            patch("ai_assistant.tasks.run_pipeline_task.delay"),
            patch(
                "ai_assistant.agents.router.RouterService.start",
                return_value={"status": "RUNNING", "message": "", "questions": []},
            ),
        ):
            t1 = threading.Thread(target=fire_request)
            t2 = threading.Thread(target=fire_request)
            t1.start()
            t2.start()
            t1.join(timeout=10)
            t2.join(timeout=10)

        assert not errors, f"Thread errors: {errors}"
        assert len(results) == 2
        assert all(r["status"] == status.HTTP_202_ACCEPTED for r in results)
        pipeline_ids = [r["data"]["pipeline_id"] for r in results]
        assert pipeline_ids[0] != pipeline_ids[1]
        assert AgentPipeline.objects.filter(created_by=user).count() == 2

    def test_pipeline_id_matches_pk_with_prior_pipelines(
        self, _mock_retrieve, django_user_model
    ):
        user = _make_user(django_user_model, "prior01")
        client = _auth_client(user)

        AgentPipeline.objects.create(
            created_by=user,
            task="old task",
            status="COMPLETED",
        )
        AgentPipeline.objects.create(
            created_by=user,
            task="another old task",
            status="FAILED",
        )

        with (
            patch("ai_assistant.views_shopping._classify_chat_message", return_value=True),
            patch("ai_assistant.tasks.run_pipeline_task.delay"),
            patch("ai_assistant.agents.router.RouterService.start", return_value={"status": "RUNNING", "message": "", "questions": []}),
        ):
            r = client.post(
                CHAT_URL,
                {"message": "проанализируй наш рынок", "context": "b2b"},
                format="json",
            )

        assert r.status_code == status.HTTP_202_ACCEPTED
        data = r.json()
        new_pipeline = AgentPipeline.objects.filter(created_by=user, status="PENDING").first()
        assert new_pipeline is not None
        assert data["pipeline_id"] == new_pipeline.pk
