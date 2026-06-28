"""
Реестр агентов мультиагентной системы.

AGENT_REGISTRY — словарь {agent_name: AgentClass}.
get_agent(name) — фабричная функция.
"""

from __future__ import annotations

from typing import Any

from ai_assistant.agents.base import BaseAgent


def _build_registry() -> dict[str, type]:
    """Импортирует и регистрирует все классы агентов (lazy, чтобы избежать circular imports)."""
    from ai_assistant.agents.analyst import AnalystAgent
    from ai_assistant.agents.critic import CriticAgent
    from ai_assistant.agents.decomposer import DecomposerAgent
    from ai_assistant.agents.diagnost import DiagnostAgent
    from ai_assistant.agents.evaluator import EvaluatorAgent
    from ai_assistant.agents.feature_extractor import FeatureExtractorAgent
    from ai_assistant.agents.generator import GeneratorAgent
    from ai_assistant.agents.ideator import IdeatorAgent
    from ai_assistant.agents.improver import ImproverAgent
    from ai_assistant.agents.requirement_auditor import RequirementAuditorAgent
    from ai_assistant.agents.researcher import ResearcherAgent
    from ai_assistant.agents.structurer import StructurerAgent
    from ai_assistant.agents.tester import TesterAgent

    return {
        "diagnost": DiagnostAgent,
        "requirement_auditor": RequirementAuditorAgent,
        "researcher": ResearcherAgent,
        "analyst": AnalystAgent,
        "feature_extractor": FeatureExtractorAgent,
        "ideator": IdeatorAgent,
        "generator": GeneratorAgent,
        "critic": CriticAgent,
        "improver": ImproverAgent,
        "tester": TesterAgent,
        "structurer": StructurerAgent,
        "evaluator": EvaluatorAgent,
        "decomposer": DecomposerAgent,
    }


def get_agent(name: str, user: Any = None, pipeline_id: int | None = None) -> BaseAgent:
    """
    Создать экземпляр агента по имени.

    Raises KeyError если агент не зарегистрирован.
    """
    registry = _build_registry()
    if name not in registry:
        raise KeyError(f"Агент '{name}' не зарегистрирован. Доступные: {list(registry)}")
    return registry[name](user=user, pipeline_id=pipeline_id)


def list_agents() -> list[str]:
    """Вернуть список имён всех зарегистрированных агентов."""
    return list(_build_registry().keys())
