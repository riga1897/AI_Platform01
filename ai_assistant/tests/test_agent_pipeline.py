"""
Тесты мультиагентной системы.

Покрытие:
- Юнит-тесты _build_messages() для каждого агента (мок LLM)
- Интеграция RouterService.start(): skip-clarify, AWAITING_REPLY, full pipeline
- RouterService.reply(): ДОСТАТОЧНО → pipeline, НЕДОСТАТОЧНО → ещё раунд
- RouterService._router_checkpoint() и _build_corrective_steps()
- API-view: AgentRunView, AgentStatusView, AgentReplyView, AgentResultView
  (статус-коды, форма ответа, проверка ownership)
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APIClient

from ai_assistant.agents.analyst import AnalystAgent
from ai_assistant.agents.base import EmptyLLMResponseError
from ai_assistant.agents.critic import CriticAgent
from ai_assistant.agents.decomposer import DecomposerAgent
from ai_assistant.agents.diagnost import DiagnostAgent
from ai_assistant.agents.evaluator import EvaluatorAgent
from ai_assistant.agents.feature_extractor import FeatureExtractorAgent
from ai_assistant.agents.generator import GeneratorAgent
from ai_assistant.agents.ideator import IdeatorAgent
from ai_assistant.agents.improver import ImproverAgent
from ai_assistant.agents.registry import get_agent, list_agents
from ai_assistant.agents.requirement_auditor import RequirementAuditorAgent
from ai_assistant.agents.researcher import ResearcherAgent
from ai_assistant.agents.router import RouterService, _task_is_complex
from ai_assistant.agents.structurer import StructurerAgent
from ai_assistant.agents.tester import TesterAgent
from ai_assistant.models import AgentPipeline, AgentStep
from ai_assistant.providers.base import LLMResponse

User = get_user_model()

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _llm_response(content: str = "result text with enough chars") -> LLMResponse:
    return LLMResponse(content=content, tokens_input=5, tokens_output=5)


def _mock_provider(content: str = "result text with enough chars") -> MagicMock:
    provider = MagicMock()
    provider.chat.return_value = _llm_response(content)
    return provider


def _make_user(username: str = "agent_user") -> User:
    return User.objects.create_user(
        username=username,
        email=f"{username}@example.com",
        password="pw",
    )


def _api_client(user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(user=user)
    return client


def _make_pipeline(user: User, task: str = "simple task", status: str = AgentPipeline.Status.PENDING) -> AgentPipeline:
    return AgentPipeline.objects.create(
        task=task,
        status=status,
        created_by=user,
    )


# ---------------------------------------------------------------------------
# Unit: _build_messages() for each agent
# ---------------------------------------------------------------------------


class TestDiagnostAgentMessages:
    def test_basic_task_in_messages(self):
        agent = DiagnostAgent()
        msgs = agent._build_messages("sys", {"task": "build a rocket"})
        assert msgs[0] == {"role": "system", "content": "sys"}
        assert any("build a rocket" in m["content"] for m in msgs)

    def test_history_appended(self):
        agent = DiagnostAgent()
        history = [{"role": "assistant", "content": "What is the budget?"}]
        msgs = agent._build_messages("sys", {"task": "task", "clarification_history": history})
        roles = [m["role"] for m in msgs]
        assert "assistant" in roles
        assert any("What is the budget?" in m["content"] for m in msgs)

    def test_empty_history(self):
        agent = DiagnostAgent()
        msgs = agent._build_messages("sys", {"task": "task", "clarification_history": []})
        assert len(msgs) == 2
        assert msgs[0]["role"] == "system"
        assert msgs[1]["role"] == "user"


class TestRequirementAuditorMessages:
    def test_task_and_history_in_user_message(self):
        agent = RequirementAuditorAgent()
        history = [
            {"role": "assistant", "content": "What framework?"},
            {"role": "user", "content": "Django"},
        ]
        msgs = agent._build_messages("sys", {"task": "build API", "clarification_history": history})
        user_msg = msgs[1]["content"]
        assert "build API" in user_msg
        assert "Django" in user_msg
        assert "ASSISTANT" in user_msg or "assistant" in user_msg.lower()

    def test_empty_history_shows_placeholder(self):
        agent = RequirementAuditorAgent()
        msgs = agent._build_messages("sys", {"task": "task", "clarification_history": []})
        assert "(нет)" in msgs[1]["content"]


class TestAnalystAgentMessages:
    def test_only_task(self):
        agent = AnalystAgent()
        msgs = agent._build_messages("sys", {"task": "analyse market"})
        assert "analyse market" in msgs[1]["content"]
        assert len(msgs) == 2

    def test_with_research_and_assumptions(self):
        agent = AnalystAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "task", "research_output": "RAG data", "assumptions": "assume X"},
        )
        content = msgs[1]["content"]
        assert "RAG data" in content
        assert "assume X" in content


class TestResearcherAgentMessages:
    def test_no_rag_placeholder(self):
        agent = ResearcherAgent()
        with patch.object(agent, "_fetch_rag_results", return_value=[]):
            msgs = agent._build_messages("sys", {"task": "topic"})
        assert "(База знаний не вернула релевантных фрагментов)" in msgs[1]["content"]

    def test_rag_results_included(self):
        agent = ResearcherAgent()
        with patch.object(agent, "_fetch_rag_results", return_value=["chunk A", "chunk B"]):
            msgs = agent._build_messages("sys", {"task": "topic"})
        content = msgs[1]["content"]
        assert "chunk A" in content
        assert "chunk B" in content


class TestFeatureExtractorMessages:
    def test_without_analysis(self):
        agent = FeatureExtractorAgent()
        msgs = agent._build_messages("sys", {"task": "extract features"})
        assert "extract features" in msgs[1]["content"]

    def test_with_analysis(self):
        agent = FeatureExtractorAgent()
        msgs = agent._build_messages("sys", {"task": "t", "analysis_output": "deep analysis"})
        assert "deep analysis" in msgs[1]["content"]


class TestIdeatorAgentMessages:
    def test_prefers_features_over_analysis(self):
        agent = IdeatorAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "t", "features_output": "feat", "analysis_output": "anal"},
        )
        content = msgs[1]["content"]
        assert "feat" in content
        assert "anal" not in content

    def test_falls_back_to_analysis(self):
        agent = IdeatorAgent()
        msgs = agent._build_messages("sys", {"task": "t", "analysis_output": "analysis data"})
        assert "analysis data" in msgs[1]["content"]


class TestGeneratorAgentMessages:
    def test_basic(self):
        agent = GeneratorAgent()
        msgs = agent._build_messages("sys", {"task": "generate something"})
        assert "generate something" in msgs[1]["content"]

    def test_with_features_and_ideas(self):
        agent = GeneratorAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "t", "features_output": "F1", "ideator_output": "idea X"},
        )
        content = msgs[1]["content"]
        assert "F1" in content
        assert "idea X" in content

    def test_falls_back_to_analysis_when_no_ideas(self):
        agent = GeneratorAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "t", "features_output": "", "ideator_output": "", "analysis_output": "anal"},
        )
        assert "anal" in msgs[1]["content"]


class TestCriticAgentMessages:
    def test_basic(self):
        agent = CriticAgent()
        msgs = agent._build_messages("sys", {"task": "review this"})
        assert "review this" in msgs[1]["content"]

    def test_with_generator_output_and_features(self):
        agent = CriticAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "t", "generator_output": "draft text", "features_output": "requirements"},
        )
        content = msgs[1]["content"]
        assert "draft text" in content
        assert "requirements" in content


class TestImproverAgentMessages:
    def test_with_critique(self):
        agent = ImproverAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "t", "generator_output": "draft", "critic_output": "issue A"},
        )
        content = msgs[1]["content"]
        assert "draft" in content
        assert "issue A" in content


class TestTesterAgentMessages:
    def test_prefers_improver_output(self):
        agent = TesterAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "t", "improver_output": "improved", "generator_output": "original"},
        )
        assert "improved" in msgs[1]["content"]

    def test_falls_back_to_generator(self):
        agent = TesterAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "t", "improver_output": "", "generator_output": "original text"},
        )
        assert "original text" in msgs[1]["content"]


class TestStructurerAgentMessages:
    def test_prefers_improver_output(self):
        agent = StructurerAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "t", "improver_output": "improved result", "generator_output": "raw"},
        )
        assert "improved result" in msgs[1]["content"]

    def test_falls_back_to_generator(self):
        agent = StructurerAgent()
        msgs = agent._build_messages("sys", {"task": "t", "generator_output": "raw gen"})
        assert "raw gen" in msgs[1]["content"]


class TestEvaluatorAgentMessages:
    def test_prefers_structurer_then_improver_then_generator(self):
        agent = EvaluatorAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "t", "structurer_output": "structured", "improver_output": "improved"},
        )
        assert "structured" in msgs[1]["content"]

    def test_with_tester_output(self):
        agent = EvaluatorAgent()
        msgs = agent._build_messages(
            "sys",
            {"task": "t", "tester_output": "test result", "structurer_output": "final"},
        )
        content = msgs[1]["content"]
        assert "test result" in content
        assert "final" in content


class TestDecomposerAgentMessages:
    def test_basic(self):
        agent = DecomposerAgent()
        msgs = agent._build_messages("sys", {"task": "complex task"})
        assert "complex task" in msgs[1]["content"]

    def test_with_analysis(self):
        agent = DecomposerAgent()
        msgs = agent._build_messages("sys", {"task": "t", "analysis_output": "deep"})
        assert "deep" in msgs[1]["content"]


# ---------------------------------------------------------------------------
# Unit: registry
# ---------------------------------------------------------------------------


class TestRegistry:
    def test_get_agent_returns_correct_class(self):
        agent = get_agent("diagnost")
        assert isinstance(agent, DiagnostAgent)
        assert agent.name == "diagnost"

    def test_get_agent_with_user_and_pipeline_id(self):
        agent = get_agent("analyst", user=None, pipeline_id=42)
        assert agent.pipeline_id == 42

    def test_get_agent_unknown_raises_keyerror(self):
        with pytest.raises(KeyError, match="не зарегистрирован"):
            get_agent("nonexistent_agent")

    def test_list_agents_contains_all_expected(self):
        agents = list_agents()
        expected = {
            "diagnost",
            "requirement_auditor",
            "researcher",
            "analyst",
            "feature_extractor",
            "ideator",
            "generator",
            "critic",
            "improver",
            "tester",
            "structurer",
            "evaluator",
            "decomposer",
        }
        assert expected.issubset(set(agents))


# ---------------------------------------------------------------------------
# Unit: RouterService helpers
# ---------------------------------------------------------------------------


class TestTaskIsComplex:
    def test_long_task_is_complex(self):
        long_task = "x" * 301
        assert _task_is_complex(long_task) is True

    def test_short_simple_task_not_complex(self):
        assert _task_is_complex("simple task") is False

    def test_keyword_makes_complex(self):
        assert _task_is_complex("разработай систему") is True
        assert _task_is_complex("спроектируй архитектуру") is True
        assert _task_is_complex("полный анализ") is True


class TestParseQuestions:
    def test_extracts_dash_lines(self):
        text = "- What is the budget?\n- What is the timeline?\nSome other text"
        questions = RouterService._parse_questions(text)
        assert questions == ["What is the budget?", "What is the timeline?"]

    def test_empty_output(self):
        assert RouterService._parse_questions("") == []

    def test_no_dash_lines(self):
        assert RouterService._parse_questions("ДОСТАТОЧНО") == []


class TestRouterCheckpoint:
    def test_empty_output_fails(self):
        context = {"analyst_output": ""}
        assert RouterService._router_checkpoint(context, "analyst") is False

    def test_short_output_fails(self):
        context = {"analyst_output": "ok"}
        assert RouterService._router_checkpoint(context, "analyst") is False

    def test_sufficient_output_passes(self):
        context = {"analyst_output": "a" * 20}
        assert RouterService._router_checkpoint(context, "analyst") is True

    def test_missing_key_fails(self):
        context = {}
        assert RouterService._router_checkpoint(context, "analyst") is False


class TestBuildCorrectiveSteps:
    def test_after_analyst_inserts_critic(self):
        result = RouterService._build_corrective_steps("analyst", [])
        assert result == ["critic"]

    def test_after_analyst_no_duplicate_critic(self):
        result = RouterService._build_corrective_steps("analyst", ["critic"])
        assert result == []

    def test_after_generator_inserts_critic_and_improver(self):
        result = RouterService._build_corrective_steps("generator", [])
        assert "critic" in result
        assert "improver" in result

    def test_after_generator_no_duplicates(self):
        result = RouterService._build_corrective_steps("generator", ["critic", "improver"])
        assert result == []

    def test_after_improver_inserts_evaluator(self):
        result = RouterService._build_corrective_steps("improver", [])
        assert result == ["evaluator"]

    def test_after_improver_no_duplicate_evaluator(self):
        result = RouterService._build_corrective_steps("improver", ["evaluator"])
        assert result == []


# ---------------------------------------------------------------------------
# Integration: RouterService.start()
# ---------------------------------------------------------------------------

PATCH_PROVIDER = "ai_assistant.agents.base.get_llm_provider"


class TestRouterServiceStart:
    def test_skip_clarify_executes_pipeline(self, django_user_model):
        user = _make_user("router_skip")
        pipeline = _make_pipeline(user, task="не спрашивай, сделай что-нибудь простое")

        mock_provider = _mock_provider("sufficient output with many chars here")

        with (
            patch(PATCH_PROVIDER, return_value=mock_provider),
            patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]),
        ):
            result = RouterService().start(pipeline, user=user)

        pipeline.refresh_from_db()
        assert result["status"] in (
            AgentPipeline.Status.COMPLETED,
            AgentPipeline.Status.RUNNING,
            AgentPipeline.Status.FAILED,
        )
        assert "status" in result
        assert "message" in result
        assert "questions" in result

    def test_skip_clarify_sets_assumptions_in_plan(self, django_user_model):
        user = _make_user("router_assumptions")
        pipeline = _make_pipeline(user, task="без уточнений сделай анализ рынка")

        with (
            patch(PATCH_PROVIDER, return_value=_mock_provider("long enough output content here")),
            patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]),
        ):
            RouterService().start(pipeline, user=user)

        pipeline.refresh_from_db()
        assert "assumptions" in pipeline.plan

    def test_awaiting_reply_when_diagnost_asks_questions(self, django_user_model):
        user = _make_user("router_await")
        pipeline = _make_pipeline(user, task="build something")

        diagnost_response = "- What is the scale?\n- What is the budget?"

        with patch(PATCH_PROVIDER, return_value=_mock_provider(diagnost_response)):
            result = RouterService().start(pipeline, user=user)

        pipeline.refresh_from_db()
        assert result["status"] == AgentPipeline.Status.AWAITING_REPLY
        assert len(result["questions"]) == 2
        assert pipeline.status == AgentPipeline.Status.AWAITING_REPLY

    def test_diagnost_sufficient_executes_pipeline(self, django_user_model):
        user = _make_user("router_sufficient")
        pipeline = _make_pipeline(user, task="build something")

        with (
            patch(PATCH_PROVIDER, return_value=_mock_provider("ДОСТАТОЧНО")),
            patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]),
        ):
            result = RouterService().start(pipeline, user=user)

        assert result["status"] != AgentPipeline.Status.AWAITING_REPLY

    def test_diagnost_step_created(self, django_user_model):
        user = _make_user("router_step")
        pipeline = _make_pipeline(user, task="analyze this task for me")

        with patch(PATCH_PROVIDER, return_value=_mock_provider("- What platform?\n- Mobile or web?")):
            RouterService().start(pipeline, user=user)

        assert AgentStep.objects.filter(pipeline=pipeline, agent_name="diagnost").exists()


# ---------------------------------------------------------------------------
# Integration: RouterService.reply()
# ---------------------------------------------------------------------------


class TestRouterServiceReply:
    def test_auditor_sufficient_executes_pipeline(self, django_user_model):
        user = _make_user("router_reply_suff")
        pipeline = _make_pipeline(user, task="task", status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": [{"role": "assistant", "content": "Q?"}]}
        pipeline.save()

        with (
            patch(PATCH_PROVIDER, return_value=_mock_provider("ДОСТАТОЧНО")),
            patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]),
        ):
            result = RouterService().reply(pipeline, user_reply="Here is my answer", user=user)

        assert result["status"] != AgentPipeline.Status.AWAITING_REPLY

    def test_auditor_insufficient_returns_awaiting_reply(self, django_user_model):
        user = _make_user("router_reply_insuff")
        pipeline = _make_pipeline(user, task="task", status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": [{"role": "assistant", "content": "Q?"}]}
        pipeline.save()

        responses = [
            _llm_response("НЕДОСТАТОЧНО"),
            _llm_response("- What else do you need?\n- More details?"),
        ]
        mock_provider = MagicMock()
        mock_provider.chat.side_effect = responses

        with patch(PATCH_PROVIDER, return_value=mock_provider):
            result = RouterService().reply(pipeline, user_reply="vague answer", user=user)

        assert result["status"] == AgentPipeline.Status.AWAITING_REPLY
        assert len(result["questions"]) > 0

    def test_reply_adds_user_message_to_history(self, django_user_model):
        user = _make_user("router_reply_hist")
        pipeline = _make_pipeline(user, task="task", status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()

        with (
            patch(PATCH_PROVIDER, return_value=_mock_provider("ДОСТАТОЧНО")),
            patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]),
        ):
            RouterService().reply(pipeline, user_reply="my answer text", user=user)

        pipeline.refresh_from_db()
        history = pipeline.plan.get("clarification_history", [])
        user_messages = [e for e in history if e.get("role") == "user"]
        assert any("my answer text" in e["content"] for e in user_messages)

    def test_auditor_step_created(self, django_user_model):
        user = _make_user("router_reply_step")
        pipeline = _make_pipeline(user, task="task", status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()

        with (
            patch(PATCH_PROVIDER, return_value=_mock_provider("ДОСТАТОЧНО")),
            patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]),
        ):
            RouterService().reply(pipeline, user_reply="answer", user=user)

        assert AgentStep.objects.filter(pipeline=pipeline, agent_name="requirement_auditor").exists()


# ---------------------------------------------------------------------------
# API: AgentListView  GET /api/v1/ai/agent/
# ---------------------------------------------------------------------------

LIST_URL = "/api/v1/ai/agent/"


class TestAgentListView:
    def test_unauthenticated_returns_401(self):
        client = APIClient()
        resp = client.get(LIST_URL)
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_returns_only_own_pipelines(self):
        owner = _make_user("list_owner")
        other = _make_user("list_other")
        _make_pipeline(owner, task="owner task")
        _make_pipeline(other, task="other task")

        client = _api_client(owner)
        resp = client.get(LIST_URL)

        assert resp.status_code == status.HTTP_200_OK
        tasks = [item["task"] for item in resp.json()]
        assert "owner task" in tasks
        assert "other task" not in tasks

    def test_other_users_pipelines_not_visible(self):
        owner = _make_user("list_isolation_owner")
        other = _make_user("list_isolation_other")
        _make_pipeline(owner, task="secret task")

        client = _api_client(other)
        resp = client.get(LIST_URL)

        assert resp.status_code == status.HTTP_200_OK
        assert resp.json() == []

    def test_empty_list_when_no_pipelines(self):
        user = _make_user("list_empty")
        client = _api_client(user)
        resp = client.get(LIST_URL)
        assert resp.status_code == status.HTTP_200_OK
        assert resp.json() == []

    def test_descending_date_order(self):
        import datetime

        from django.utils import timezone

        user = _make_user("list_order")
        now = timezone.now()

        pipeline_old = AgentPipeline.objects.create(
            task="old task",
            status=AgentPipeline.Status.COMPLETED,
            created_by=user,
        )
        AgentPipeline.objects.filter(pk=pipeline_old.pk).update(created_at=now - datetime.timedelta(hours=2))

        pipeline_mid = AgentPipeline.objects.create(
            task="mid task",
            status=AgentPipeline.Status.COMPLETED,
            created_by=user,
        )
        AgentPipeline.objects.filter(pk=pipeline_mid.pk).update(created_at=now - datetime.timedelta(hours=1))

        pipeline_new = AgentPipeline.objects.create(
            task="new task",
            status=AgentPipeline.Status.PENDING,
            created_by=user,
        )
        AgentPipeline.objects.filter(pk=pipeline_new.pk).update(created_at=now)

        client = _api_client(user)
        resp = client.get(LIST_URL)

        assert resp.status_code == status.HTTP_200_OK
        tasks = [item["task"] for item in resp.json()]
        assert tasks.index("new task") < tasks.index("mid task") < tasks.index("old task")

    def test_response_shape_matches_list_serializer(self):
        user = _make_user("list_shape")
        _make_pipeline(user, task="shape test task", status=AgentPipeline.Status.RUNNING)

        client = _api_client(user)
        resp = client.get(LIST_URL)

        assert resp.status_code == status.HTTP_200_OK
        item = resp.json()[0]
        assert "id" in item
        assert "task" in item
        assert "status" in item
        assert "created_at" in item
        assert "updated_at" in item
        assert "steps" not in item
        assert "result" not in item

    def test_returns_all_own_pipelines(self):
        user = _make_user("list_all")
        for i in range(5):
            _make_pipeline(user, task=f"task {i}")

        client = _api_client(user)
        resp = client.get(LIST_URL)

        assert resp.status_code == status.HTTP_200_OK
        assert len(resp.json()) == 5

    def test_task_field_value_is_correct(self):
        user = _make_user("list_task_value")
        _make_pipeline(user, task="exact task text")

        client = _api_client(user)
        resp = client.get(LIST_URL)

        assert resp.json()[0]["task"] == "exact task text"

    def test_status_field_value_is_correct(self):
        user = _make_user("list_status_value")
        _make_pipeline(user, task="t", status=AgentPipeline.Status.COMPLETED)

        client = _api_client(user)
        resp = client.get(LIST_URL)

        assert resp.json()[0]["status"] == AgentPipeline.Status.COMPLETED


# ---------------------------------------------------------------------------
# API: AgentRunView  POST /api/v1/ai/agent/run/
# ---------------------------------------------------------------------------

RUN_URL = "/api/v1/ai/agent/run/"
PATCH_DISPATCH = "ai_assistant.views_agents._dispatch_pipeline"


class TestAgentRunView:
    def test_unauthenticated_returns_401(self):
        client = APIClient()
        resp = client.post(RUN_URL, {"task": "do something"}, format="json")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_missing_task_returns_400(self):
        user = _make_user("run_nofield")
        client = _api_client(user)
        resp = client.post(RUN_URL, {}, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_awaiting_reply_creates_pipeline_and_returns_200(self):
        """AWAITING_REPLY path: Diagnost asks questions → 200 OK with questions."""
        user = _make_user("run_ok")
        client = _api_client(user)

        with patch(PATCH_PROVIDER, return_value=_mock_provider("- Q1?\n- Q2?")):
            resp = client.post(RUN_URL, {"task": "do something for me"}, format="json")

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert "pipeline_id" in data
        assert "status" in data
        assert "message" in data
        assert "questions" in data
        assert AgentPipeline.objects.filter(pk=data["pipeline_id"]).exists()

    def test_pipeline_owned_by_requesting_user(self):
        user = _make_user("run_owner")
        client = _api_client(user)

        with patch(PATCH_PROVIDER, return_value=_mock_provider("- Q?")):
            resp = client.post(RUN_URL, {"task": "do something"}, format="json")

        pipeline = AgentPipeline.objects.get(pk=resp.json()["pipeline_id"])
        assert pipeline.created_by == user

    def test_skip_clarify_task_dispatches_and_returns_202(self):
        """Skip-clarify path: pipeline dispatched to background → 202 Accepted."""
        user = _make_user("run_skip")
        client = _api_client(user)

        with (
            patch(PATCH_PROVIDER, return_value=_mock_provider("long output with sufficient chars")),
            patch(PATCH_DISPATCH) as mock_dispatch,
        ):
            resp = client.post(RUN_URL, {"task": "не спрашивай, просто сделай"}, format="json")

        assert resp.status_code == status.HTTP_202_ACCEPTED
        data = resp.json()
        assert data["status"] != AgentPipeline.Status.AWAITING_REPLY
        assert "pipeline_id" in data
        mock_dispatch.assert_called_once()

    def test_awaiting_reply_status_returned_with_200(self):
        """Diagnost asks questions → 200 OK with AWAITING_REPLY status."""
        user = _make_user("run_await")
        client = _api_client(user)

        with patch(PATCH_PROVIDER, return_value=_mock_provider("- What budget?\n- What timeline?")):
            resp = client.post(RUN_URL, {"task": "build something"}, format="json")

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["status"] == AgentPipeline.Status.AWAITING_REPLY
        assert len(data["questions"]) == 2

    def test_sufficient_task_dispatches_and_returns_202(self):
        """Diagnost says ДОСТАТОЧНО → pipeline dispatched → 202 Accepted."""
        user = _make_user("run_suff")
        client = _api_client(user)

        with patch(PATCH_PROVIDER, return_value=_mock_provider("ДОСТАТОЧНО")), patch(PATCH_DISPATCH) as mock_dispatch:
            resp = client.post(RUN_URL, {"task": "build something"}, format="json")

        assert resp.status_code == status.HTTP_202_ACCEPTED
        mock_dispatch.assert_called_once()

    def test_dispatch_failure_returns_500(self):
        """If _dispatch_pipeline raises, view returns 500 with detail."""
        user = _make_user("run_dispatch_fail")
        client = _api_client(user)

        with (
            patch(PATCH_PROVIDER, return_value=_mock_provider("ДОСТАТОЧНО")),
            patch(PATCH_DISPATCH, side_effect=RuntimeError("broker down")),
        ):
            resp = client.post(RUN_URL, {"task": "build something"}, format="json")

        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        data = resp.json()
        assert "detail" in data
        assert data["status"] == AgentPipeline.Status.FAILED

    def test_task_too_long_returns_400(self):
        user = _make_user("run_long")
        client = _api_client(user)
        long_task = "x" * 4001
        resp = client.post(RUN_URL, {"task": long_task}, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST


# ---------------------------------------------------------------------------
# API: AgentStatusView  GET /api/v1/ai/agent/<id>/status/
# ---------------------------------------------------------------------------


class TestAgentStatusView:
    def _url(self, pipeline_id: int) -> str:
        return f"/api/v1/ai/agent/{pipeline_id}/status/"

    def test_returns_pipeline_data_and_steps(self):
        user = _make_user("status_ok")
        pipeline = _make_pipeline(user, task="some task")
        AgentStep.objects.create(
            pipeline=pipeline,
            agent_name="diagnost",
            input={},
            output="Q?",
            status=AgentStep.Status.COMPLETED,
            order=0,
        )

        client = _api_client(user)
        resp = client.get(self._url(pipeline.pk))

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["id"] == pipeline.pk
        assert data["task"] == "some task"
        assert "status" in data
        assert "steps" in data
        assert len(data["steps"]) == 1
        assert data["steps"][0]["agent_name"] == "diagnost"

    def test_returns_404_for_other_users_pipeline(self):
        owner = _make_user("status_owner")
        other = _make_user("status_other")
        pipeline = _make_pipeline(owner, task="task")

        client = _api_client(other)
        resp = client.get(self._url(pipeline.pk))
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_returns_404_for_nonexistent_pipeline(self):
        user = _make_user("status_notfound")
        client = _api_client(user)
        resp = client.get(self._url(99999))
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_unauthenticated_returns_401(self):
        client = APIClient()
        resp = client.get(self._url(1))
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_step_fields_present(self):
        user = _make_user("status_fields")
        pipeline = _make_pipeline(user)
        AgentStep.objects.create(
            pipeline=pipeline,
            agent_name="analyst",
            input={},
            output="output text",
            status=AgentStep.Status.COMPLETED,
            order=0,
        )

        client = _api_client(user)
        resp = client.get(self._url(pipeline.pk))
        step = resp.json()["steps"][0]
        assert "id" in step
        assert "agent_name" in step
        assert "status" in step
        assert "output" in step
        assert "order" in step
        assert "created_at" in step

    def test_status_reflects_running_after_dispatch(self):
        """After 202 dispatch, /status/ shows RUNNING and steps grow as pipeline executes."""
        user = _make_user("status_poll")
        client = _api_client(user)

        with patch(PATCH_PROVIDER, return_value=_mock_provider("ДОСТАТОЧНО")), patch(PATCH_DISPATCH):
            run_resp = client.post(RUN_URL, {"task": "build something"}, format="json")

        assert run_resp.status_code == status.HTTP_202_ACCEPTED
        pipeline_id = run_resp.json()["pipeline_id"]

        pipeline = AgentPipeline.objects.get(pk=pipeline_id)
        assert pipeline.status == AgentPipeline.Status.RUNNING

        status_resp = client.get(self._url(pipeline_id))
        assert status_resp.status_code == status.HTTP_200_OK
        data = status_resp.json()
        assert data["id"] == pipeline_id
        assert data["status"] == AgentPipeline.Status.RUNNING

        steps_before = len(status_resp.json()["steps"])
        AgentStep.objects.create(
            pipeline=pipeline,
            agent_name="analyst",
            input={},
            output="analysis output",
            status=AgentStep.Status.COMPLETED,
            order=steps_before,
        )
        status_resp2 = client.get(self._url(pipeline_id))
        steps_after = status_resp2.json()["steps"]
        assert len(steps_after) == steps_before + 1
        assert any(s["agent_name"] == "analyst" for s in steps_after)


# ---------------------------------------------------------------------------
# API: AgentReplyView  POST /api/v1/ai/agent/<id>/reply/
# ---------------------------------------------------------------------------


class TestAgentReplyView:
    def _url(self, pipeline_id: int) -> str:
        return f"/api/v1/ai/agent/{pipeline_id}/reply/"

    def test_returns_400_when_not_awaiting(self):
        user = _make_user("reply_not_await")
        pipeline = _make_pipeline(user, status=AgentPipeline.Status.PENDING)
        client = _api_client(user)
        resp = client.post(self._url(pipeline.pk), {"reply": "answer"}, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_returns_404_for_other_users_pipeline(self):
        owner = _make_user("reply_owner")
        other = _make_user("reply_other")
        pipeline = _make_pipeline(owner, status=AgentPipeline.Status.AWAITING_REPLY)
        client = _api_client(other)
        resp = client.post(self._url(pipeline.pk), {"reply": "answer"}, format="json")
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_returns_404_for_nonexistent_pipeline(self):
        user = _make_user("reply_notfound")
        client = _api_client(user)
        resp = client.post(self._url(99999), {"reply": "answer"}, format="json")
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_unauthenticated_returns_401(self):
        client = APIClient()
        resp = client.post(self._url(1), {"reply": "answer"}, format="json")
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_missing_reply_field_returns_400(self):
        user = _make_user("reply_nofield")
        pipeline = _make_pipeline(user, status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()
        client = _api_client(user)
        resp = client.post(self._url(pipeline.pk), {}, format="json")
        assert resp.status_code == status.HTTP_400_BAD_REQUEST

    def test_auditor_sufficient_dispatches_and_returns_202(self):
        """RequirementAuditor says ДОСТАТОЧНО → pipeline dispatched → 202 Accepted."""
        user = _make_user("reply_ok")
        pipeline = _make_pipeline(user, status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": [{"role": "assistant", "content": "Q?"}]}
        pipeline.save()
        client = _api_client(user)

        with patch(PATCH_PROVIDER, return_value=_mock_provider("ДОСТАТОЧНО")), patch(PATCH_DISPATCH) as mock_dispatch:
            resp = client.post(self._url(pipeline.pk), {"reply": "good answer"}, format="json")

        assert resp.status_code == status.HTTP_202_ACCEPTED
        data = resp.json()
        assert "pipeline_id" in data
        assert "status" in data
        assert "message" in data
        mock_dispatch.assert_called_once()

    def test_auditor_insufficient_returns_200_with_awaiting_status(self):
        user = _make_user("reply_insuff")
        pipeline = _make_pipeline(user, status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": []}
        pipeline.save()
        client = _api_client(user)

        responses = [
            _llm_response("НЕДОСТАТОЧНО"),
            _llm_response("- Clarify X?\n- Clarify Y?"),
        ]
        mock_provider = MagicMock()
        mock_provider.chat.side_effect = responses

        with patch(PATCH_PROVIDER, return_value=mock_provider):
            resp = client.post(self._url(pipeline.pk), {"reply": "vague"}, format="json")

        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["status"] == AgentPipeline.Status.AWAITING_REPLY

    def test_reply_dispatch_failure_returns_500(self):
        """If _dispatch_pipeline raises after auditor approves → 500 with FAILED status."""
        user = _make_user("reply_dispatch_fail")
        pipeline = _make_pipeline(user, status=AgentPipeline.Status.AWAITING_REPLY)
        pipeline.plan = {"clarification_history": [{"role": "assistant", "content": "Q?"}]}
        pipeline.save()
        client = _api_client(user)

        with (
            patch(PATCH_PROVIDER, return_value=_mock_provider("ДОСТАТОЧНО")),
            patch(PATCH_DISPATCH, side_effect=RuntimeError("broker down")),
        ):
            resp = client.post(self._url(pipeline.pk), {"reply": "good answer"}, format="json")

        assert resp.status_code == status.HTTP_500_INTERNAL_SERVER_ERROR
        data = resp.json()
        assert "detail" in data
        assert data["status"] == AgentPipeline.Status.FAILED


# ---------------------------------------------------------------------------
# API: AgentResultView  GET /api/v1/ai/agent/<id>/result/
# ---------------------------------------------------------------------------


class TestAgentResultView:
    def _url(self, pipeline_id: int) -> str:
        return f"/api/v1/ai/agent/{pipeline_id}/result/"

    def test_returns_result_for_completed_pipeline(self):
        user = _make_user("result_ok")
        pipeline = _make_pipeline(user, status=AgentPipeline.Status.COMPLETED)
        pipeline.result = "Final answer text"
        pipeline.save()
        client = _api_client(user)
        resp = client.get(self._url(pipeline.pk))
        assert resp.status_code == status.HTTP_200_OK
        data = resp.json()
        assert data["result"] == "Final answer text"
        assert data["pipeline_id"] == pipeline.pk

    def test_returns_409_for_pending_pipeline(self):
        user = _make_user("result_pending")
        pipeline = _make_pipeline(user, status=AgentPipeline.Status.PENDING)
        client = _api_client(user)
        resp = client.get(self._url(pipeline.pk))
        assert resp.status_code == status.HTTP_409_CONFLICT

    def test_returns_409_for_running_pipeline(self):
        user = _make_user("result_running")
        pipeline = _make_pipeline(user, status=AgentPipeline.Status.RUNNING)
        client = _api_client(user)
        resp = client.get(self._url(pipeline.pk))
        assert resp.status_code == status.HTTP_409_CONFLICT

    def test_returns_404_for_other_users_pipeline(self):
        owner = _make_user("result_owner")
        other = _make_user("result_other")
        pipeline = _make_pipeline(owner, status=AgentPipeline.Status.COMPLETED)
        pipeline.result = "done"
        pipeline.save()
        client = _api_client(other)
        resp = client.get(self._url(pipeline.pk))
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_returns_404_for_nonexistent(self):
        user = _make_user("result_notfound")
        client = _api_client(user)
        resp = client.get(self._url(99999))
        assert resp.status_code == status.HTTP_404_NOT_FOUND

    def test_unauthenticated_returns_401(self):
        client = APIClient()
        resp = client.get(self._url(1))
        assert resp.status_code == status.HTTP_401_UNAUTHORIZED

    def test_result_response_shape(self):
        user = _make_user("result_shape")
        pipeline = _make_pipeline(user, status=AgentPipeline.Status.COMPLETED)
        pipeline.result = "Result text"
        pipeline.save()
        client = _api_client(user)
        resp = client.get(self._url(pipeline.pk))
        data = resp.json()
        assert "pipeline_id" in data
        assert "status" in data
        assert "result" in data
        assert "task" in data
        assert "completed_at" in data


PATCH_SLEEP = "ai_assistant.agents.base.time.sleep"


# ---------------------------------------------------------------------------
# Unit: BaseAgent.run() — empty LLM response handling
# ---------------------------------------------------------------------------


class TestBaseAgentEmptyResponse:
    """BaseAgent.run() must raise EmptyLLMResponseError for empty/whitespace content."""

    def test_empty_string_raises(self):
        agent = AnalystAgent()
        mock_provider = _mock_provider("")
        with patch(PATCH_PROVIDER, return_value=mock_provider), patch(PATCH_SLEEP), pytest.raises(EmptyLLMResponseError):
            agent.run({"task": "do something"})

    def test_whitespace_only_raises(self):
        agent = AnalystAgent()
        mock_provider = _mock_provider("   \n\t  ")
        with patch(PATCH_PROVIDER, return_value=mock_provider), patch(PATCH_SLEEP), pytest.raises(EmptyLLMResponseError):
            agent.run({"task": "do something"})

    def test_non_empty_content_does_not_raise(self):
        agent = AnalystAgent()
        mock_provider = _mock_provider("a valid non-empty response from the model")
        with patch(PATCH_PROVIDER, return_value=mock_provider):
            result = agent.run({"task": "do something"})
        assert result == "a valid non-empty response from the model"

    def test_error_message_contains_agent_name(self):
        agent = AnalystAgent()
        mock_provider = _mock_provider("")
        with patch(PATCH_PROVIDER, return_value=mock_provider), patch(PATCH_SLEEP), pytest.raises(EmptyLLMResponseError, match="analyst"):
            agent.run({"task": "do something"})


# ---------------------------------------------------------------------------
# Integration: empty response in _execute_pipeline fails step cleanly
# ---------------------------------------------------------------------------


class TestPipelineEmptyResponseHandling:
    """When an agent returns empty content, the pipeline step and pipeline itself are marked FAILED."""

    def test_empty_response_fails_pipeline(self):
        user = _make_user("empty_pipeline")
        pipeline = _make_pipeline(user, task="без уточнений сделай анализ")
        pipeline.plan = {"clarification_history": [], "assumptions": ""}
        pipeline.save()

        empty_provider = _mock_provider("")

        with (
            patch(PATCH_PROVIDER, return_value=empty_provider),
            patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]),
            patch(PATCH_SLEEP),
        ):
            result = RouterService()._execute_pipeline(pipeline, user=user)

        pipeline.refresh_from_db()
        assert pipeline.status == AgentPipeline.Status.FAILED
        assert result["status"] == AgentPipeline.Status.FAILED

    def test_empty_response_marks_step_failed(self):
        user = _make_user("empty_step")
        pipeline = _make_pipeline(user, task="без уточнений простая задача")
        pipeline.plan = {"clarification_history": [], "assumptions": ""}
        pipeline.save()

        empty_provider = _mock_provider("")

        with (
            patch(PATCH_PROVIDER, return_value=empty_provider),
            patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]),
            patch(PATCH_SLEEP),
        ):
            RouterService()._execute_pipeline(pipeline, user=user)

        failed_steps = AgentStep.objects.filter(pipeline=pipeline, status=AgentStep.Status.FAILED)
        assert failed_steps.exists()

    def test_empty_response_result_contains_error_info(self):
        user = _make_user("empty_result")
        pipeline = _make_pipeline(user, task="без уточнений тест")
        pipeline.plan = {"clarification_history": [], "assumptions": ""}
        pipeline.save()

        empty_provider = _mock_provider("")

        with (
            patch(PATCH_PROVIDER, return_value=empty_provider),
            patch("ai_assistant.agents.researcher.ResearcherAgent._fetch_rag_results", return_value=[]),
            patch(PATCH_SLEEP),
        ):
            result = RouterService()._execute_pipeline(pipeline, user=user)

        assert result["message"]
        assert (
            "Ошибка" in result["message"]
            or "empty" in result["message"].lower()
            or "пустой" in result["message"].lower()
        )


# ---------------------------------------------------------------------------
# Unit: BaseAgent.run() — retry logic for empty LLM responses
# ---------------------------------------------------------------------------


class TestBaseAgentRetry:
    """BaseAgent.run() retries up to agent_max_retries times on EmptyLLMResponseError."""

    def test_success_on_second_attempt(self):
        """First call returns empty, second call returns valid content → no error raised."""
        agent = AnalystAgent()
        responses = [
            _llm_response(""),
            _llm_response("valid response on retry"),
        ]
        mock_provider = MagicMock()
        mock_provider.chat.side_effect = responses

        with (
            patch(PATCH_PROVIDER, return_value=mock_provider),
            patch(PATCH_SLEEP) as mock_sleep,
            patch("ai_assistant.agents.base.app_settings") as mock_settings,
        ):
            mock_settings.agent_max_retries = 2
            mock_settings.agent_retry_backoff_base = 1.0
            mock_settings.ai_provider = "openai"
            result = agent.run({"task": "analyse this"})

        assert result == "valid response on retry"
        assert mock_provider.chat.call_count == 2
        mock_sleep.assert_called_once()

    def test_all_attempts_exhausted_raises(self):
        """All N+1 calls return empty → EmptyLLMResponseError is raised."""
        agent = AnalystAgent()
        mock_provider = _mock_provider("")

        with (
            patch(PATCH_PROVIDER, return_value=mock_provider),
            patch(PATCH_SLEEP),
            patch("ai_assistant.agents.base.app_settings") as mock_settings,
        ):
            mock_settings.agent_max_retries = 2
            mock_settings.agent_retry_backoff_base = 1.0
            mock_settings.ai_provider = "openai"

            with pytest.raises(EmptyLLMResponseError):
                agent.run({"task": "analyse this"})

        assert mock_provider.chat.call_count == 3

    def test_warning_logged_on_each_retry(self, caplog):
        """A WARNING is emitted for every failed attempt before the last."""
        import logging

        agent = AnalystAgent()
        mock_provider = _mock_provider("")

        with (
            patch(PATCH_PROVIDER, return_value=mock_provider),
            patch(PATCH_SLEEP),
            patch("ai_assistant.agents.base.app_settings") as mock_settings,
            caplog.at_level(logging.WARNING, logger="ai_assistant.agents.base"),
        ):
            mock_settings.agent_max_retries = 2
            mock_settings.agent_retry_backoff_base = 1.0
            mock_settings.ai_provider = "openai"

            with pytest.raises(EmptyLLMResponseError):
                agent.run({"task": "task"})

        warning_messages = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
        assert len(warning_messages) >= 3
        retry_warnings = [m for m in warning_messages if "retrying" in m.lower()]
        assert len(retry_warnings) == 2
        assert any("1/3" in m for m in retry_warnings)
        assert any("2/3" in m for m in retry_warnings)

    def test_no_retry_when_max_retries_zero(self):
        """With agent_max_retries=0 the error is raised immediately (no sleep, one call)."""
        agent = AnalystAgent()
        mock_provider = _mock_provider("")

        with (
            patch(PATCH_PROVIDER, return_value=mock_provider),
            patch(PATCH_SLEEP) as mock_sleep,
            patch("ai_assistant.agents.base.app_settings") as mock_settings,
        ):
            mock_settings.agent_max_retries = 0
            mock_settings.agent_retry_backoff_base = 1.0
            mock_settings.ai_provider = "openai"

            with pytest.raises(EmptyLLMResponseError):
                agent.run({"task": "task"})

        assert mock_provider.chat.call_count == 1
        mock_sleep.assert_not_called()

    def test_exponential_backoff_delays(self):
        """Sleep intervals grow exponentially between retries."""
        agent = AnalystAgent()
        mock_provider = _mock_provider("")

        with (
            patch(PATCH_PROVIDER, return_value=mock_provider),
            patch(PATCH_SLEEP) as mock_sleep,
            patch("ai_assistant.agents.base.app_settings") as mock_settings,
        ):
            mock_settings.agent_max_retries = 2
            mock_settings.agent_retry_backoff_base = 1.0
            mock_settings.ai_provider = "openai"

            with pytest.raises(EmptyLLMResponseError):
                agent.run({"task": "task"})

        sleep_calls = [call.args[0] for call in mock_sleep.call_args_list]
        assert len(sleep_calls) == 2
        assert sleep_calls[0] == pytest.approx(1.0)
        assert sleep_calls[1] == pytest.approx(2.0)
