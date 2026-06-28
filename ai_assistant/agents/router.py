"""
RouterService — оркестратор мультиагентной системы.

Алгоритм:
1. Входной контур уточнения: Diagnost задаёт вопросы → пользователь отвечает →
   RequirementAuditor подтверждает достаточность.
2. Построение плана pipeline из нужных агентов.
3. Последовательное исполнение шагов с записью в AgentStep.
4. Router Checkpoint после ключевых шагов.
"""

from __future__ import annotations

import logging
from typing import Any

from django.utils import timezone

_logger = logging.getLogger(__name__)

_NO_CLARIFY_MARKERS = (
    "не спрашивай",
    "без уточнений",
    "без вопросов",
    "dont ask",
    "no questions",
    "skip questions",
)

_FULL_PIPELINE: list[str] = [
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
]

_LIGHT_PIPELINE: list[str] = [
    "analyst",
    "generator",
    "critic",
    "improver",
    "structurer",
]


def _task_is_complex(task: str) -> bool:
    """Эвристика: длинная задача или содержит ключевые слова → полный pipeline."""
    if len(task) > 300:
        return True
    complex_keywords = ("разработай", "спроектируй", "архитектур", "полный", "детальный", "комплексный")
    return any(kw in task.lower() for kw in complex_keywords)


class RouterService:
    """
    Оркестратор: управляет жизненным циклом AgentPipeline.

    Методы вызываются из API-views:
    - start(pipeline)    — инициирует первый шаг (Diagnost или сразу pipeline)
    - reply(pipeline, text) — обрабатывает ответ пользователя на вопросы Diagnost
    """

    def start(self, pipeline: Any, user: Any = None, skip_clarify: bool = False) -> dict[str, Any]:
        """
        Запустить pipeline: сначала контур уточнения, если нужно.

        Возвращает dict с ключами:
          status       — текущий статус pipeline
          message      — сообщение для пользователя (вопросы или старт)
          questions    — список вопросов (если AWAITING_REPLY)

        ``skip_clarify=True`` принудительно пропускает контур уточнения (Diagnost).
        Используется при маршрутизации из чат-виджета, где контекст уже вшит в задачу.
        """
        from ai_assistant.agents.diagnost import DiagnostAgent
        from ai_assistant.models import AgentPipeline, AgentStep

        task = pipeline.task

        skip_clarify = skip_clarify or any(marker in task.lower() for marker in _NO_CLARIFY_MARKERS)

        if skip_clarify:
            assumptions = (
                "Пользователь явно отказался от уточнений. "
                "Использую задачу как есть и делаю стандартные предположения."
            )
            plan_data = pipeline.plan or {}
            plan_data["assumptions"] = assumptions
            plan_data["clarification_history"] = []
            pipeline.plan = plan_data
            pipeline.status = AgentPipeline.Status.RUNNING
            pipeline.save(update_fields=["plan", "status"])
            return {
                "status": pipeline.status,
                "message": "Pipeline готов к запуску.",
                "questions": [],
            }

        diagnost = DiagnostAgent(user=user, pipeline_id=pipeline.pk)
        context = {
            "task": task,
            "clarification_history": [],
        }
        diagnost_step = AgentStep.objects.create(
            pipeline=pipeline,
            agent_name="diagnost",
            input={"task": task, "clarification_history": []},
            status=AgentStep.Status.RUNNING,
            order=0,
        )
        diagnost_output = diagnost.run(context)
        diagnost_step.output = diagnost_output
        diagnost_step.status = AgentStep.Status.COMPLETED
        diagnost_step.completed_at = timezone.now()
        diagnost_step.save(update_fields=["output", "status", "completed_at"])

        if diagnost_output.strip().upper() == "ДОСТАТОЧНО":
            plan_data = pipeline.plan or {}
            plan_data["clarification_history"] = []
            pipeline.plan = plan_data
            pipeline.status = AgentPipeline.Status.RUNNING
            pipeline.save(update_fields=["plan", "status"])
            return {
                "status": pipeline.status,
                "message": "Pipeline готов к запуску.",
                "questions": [],
            }

        questions = self._parse_questions(diagnost_output)
        plan_data = pipeline.plan or {}
        plan_data["clarification_history"] = [
            {"role": "assistant", "content": diagnost_output}
        ]
        pipeline.plan = plan_data
        pipeline.status = AgentPipeline.Status.AWAITING_REPLY
        pipeline.save(update_fields=["plan", "status"])

        return {
            "status": pipeline.status,
            "message": diagnost_output,
            "questions": questions,
        }

    def reply(self, pipeline: Any, user_reply: str, user: Any = None) -> dict[str, Any]:
        """
        Обработать ответ пользователя на вопросы Diagnost.

        Добавляет ответ в историю, запускает RequirementAuditor,
        и либо продолжает уточнение (ещё один раунд Diagnost),
        либо запускает основной pipeline.
        """
        from ai_assistant.agents.diagnost import DiagnostAgent
        from ai_assistant.agents.requirement_auditor import RequirementAuditorAgent
        from ai_assistant.models import AgentPipeline, AgentStep

        task = pipeline.task
        plan_data = pipeline.plan or {}
        history: list[dict] = plan_data.get("clarification_history", [])
        history.append({"role": "user", "content": user_reply})

        auditor = RequirementAuditorAgent(user=user, pipeline_id=pipeline.pk)
        audit_context = {"task": task, "clarification_history": history}
        auditor_step = AgentStep.objects.create(
            pipeline=pipeline,
            agent_name="requirement_auditor",
            input=audit_context,
            status=AgentStep.Status.RUNNING,
            order=AgentStep.objects.filter(pipeline=pipeline).count(),
        )
        audit_output = auditor.run(audit_context)
        auditor_step.output = audit_output
        auditor_step.status = AgentStep.Status.COMPLETED
        auditor_step.completed_at = timezone.now()
        auditor_step.save(update_fields=["output", "status", "completed_at"])

        normalized_audit = audit_output.strip().upper()
        if normalized_audit == "ДОСТАТОЧНО" or (
            "ДОСТАТОЧНО" in normalized_audit and "НЕДОСТАТОЧНО" not in normalized_audit
        ):
            plan_data["clarification_history"] = history
            pipeline.plan = plan_data
            pipeline.status = AgentPipeline.Status.RUNNING
            pipeline.save(update_fields=["plan", "status"])
            return {
                "status": pipeline.status,
                "message": "Pipeline готов к запуску.",
                "questions": [],
            }

        diagnost = DiagnostAgent(user=user, pipeline_id=pipeline.pk)
        diagnost_context = {"task": task, "clarification_history": history}
        diagnost_step2 = AgentStep.objects.create(
            pipeline=pipeline,
            agent_name="diagnost",
            input=diagnost_context,
            status=AgentStep.Status.RUNNING,
            order=AgentStep.objects.filter(pipeline=pipeline).count(),
        )
        diagnost_output = diagnost.run(diagnost_context)
        diagnost_step2.output = diagnost_output
        diagnost_step2.status = AgentStep.Status.COMPLETED
        diagnost_step2.completed_at = timezone.now()
        diagnost_step2.save(update_fields=["output", "status", "completed_at"])

        history.append({"role": "assistant", "content": diagnost_output})
        plan_data["clarification_history"] = history
        pipeline.plan = plan_data
        pipeline.status = AgentPipeline.Status.AWAITING_REPLY
        pipeline.save(update_fields=["plan", "status"])

        questions = self._parse_questions(diagnost_output)
        return {
            "status": pipeline.status,
            "message": diagnost_output,
            "questions": questions,
        }

    def _execute_pipeline(self, pipeline: Any, user: Any = None) -> dict[str, Any]:
        """
        Построить и выполнить основной pipeline агентов.

        Алгоритм:
        1. Выбрать FULL_PIPELINE или LIGHT_PIPELINE и сохранить в plan.
        2. Итерировать по изменяемой очереди remaining (так checkpoint может вставлять шаги).
        3. После каждого checkpoint-агента проверить качество вывода.
           Если вывод пустой или недостаточный — перестроить оставшийся план:
           вставить корректирующие агенты (critic + improver) в очередь.
        4. Сохранять актуальный план (executed + remaining) в pipeline.plan после каждого replan.
        """
        from ai_assistant.agents.registry import get_agent
        from ai_assistant.models import AgentPipeline, AgentStep

        task = pipeline.task
        plan_data = pipeline.plan or {}
        history = plan_data.get("clarification_history", [])
        assumptions = plan_data.get("assumptions", "")

        pipeline_type = "full" if _task_is_complex(task) else "light"
        initial_agents = list(_FULL_PIPELINE if pipeline_type == "full" else _LIGHT_PIPELINE)

        plan_data["pipeline_type"] = pipeline_type
        plan_data["pipeline"] = initial_agents[:]
        plan_data["replan_count"] = 0
        pipeline.status = AgentPipeline.Status.RUNNING
        pipeline.plan = plan_data
        pipeline.save(update_fields=["status", "plan"])

        context: dict[str, Any] = {
            "task": task,
            "clarification_history": history,
            "assumptions": assumptions,
        }

        base_order = AgentStep.objects.filter(pipeline=pipeline).count()
        remaining: list[str] = initial_agents[:]
        executed: list[str] = []
        step_index = base_order

        while remaining:
            agent_name = remaining.pop(0)
            executed.append(agent_name)

            step = AgentStep.objects.create(
                pipeline=pipeline,
                agent_name=agent_name,
                input=dict(context),
                status=AgentStep.Status.RUNNING,
                order=step_index,
            )
            step_index += 1

            try:
                agent = get_agent(agent_name, user=user, pipeline_id=pipeline.pk)
                output = agent.run(context)
                step.output = output
                step.status = AgentStep.Status.COMPLETED
                step.completed_at = timezone.now()
                step.save(update_fields=["output", "status", "completed_at"])
                context[f"{agent_name}_output"] = output
            except Exception as exc:
                _logger.exception("Agent %s failed in pipeline %s", agent_name, pipeline.pk)
                step.output = f"Ошибка: {exc}"
                step.status = AgentStep.Status.FAILED
                step.completed_at = timezone.now()
                step.save(update_fields=["output", "status", "completed_at"])
                pipeline.status = AgentPipeline.Status.FAILED
                pipeline.result = f"Ошибка на шаге {agent_name}: {exc}"
                pipeline.save(update_fields=["status", "result"])
                return {
                    "status": pipeline.status,
                    "message": pipeline.result,
                    "questions": [],
                }

            if agent_name in ("analyst", "generator", "improver"):
                checkpoint_ok = self._router_checkpoint(context, agent_name)
                if not checkpoint_ok:
                    replan_count = plan_data.get("replan_count", 0)
                    if replan_count < 2:
                        corrective = self._build_corrective_steps(agent_name, remaining)
                        if corrective:
                            _logger.info(
                                "Router checkpoint FAILED after %s in pipeline %s "
                                "(replan #%d). Inserting: %s",
                                agent_name, pipeline.pk, replan_count + 1, corrective,
                            )
                            remaining = corrective + remaining
                            plan_data["replan_count"] = replan_count + 1
                            plan_data["pipeline"] = executed + remaining
                            pipeline.plan = plan_data
                            pipeline.save(update_fields=["plan"])
                    else:
                        _logger.warning(
                            "Router checkpoint FAILED after %s in pipeline %s "
                            "but replan limit reached. Continuing.",
                            agent_name, pipeline.pk,
                        )

        final_output = (
            context.get("evaluator_output", "")
            or context.get("structurer_output", "")
            or context.get("improver_output", "")
            or context.get("generator_output", "")
        )

        plan_data["pipeline"] = executed
        pipeline.plan = plan_data
        pipeline.result = final_output
        pipeline.status = AgentPipeline.Status.COMPLETED
        pipeline.save(update_fields=["result", "status", "plan"])

        return {
            "status": pipeline.status,
            "message": final_output,
            "questions": [],
        }

    @staticmethod
    def _build_corrective_steps(after_agent: str, remaining: list[str]) -> list[str]:
        """
        Составить список корректирующих шагов, которые нужно вставить перед remaining.

        Логика:
        - После analyst: запускаем critic, чтобы выявить пробелы анализа.
        - После generator: запускаем critic + improver, чтобы улучшить черновик.
        - После improver: запускаем evaluator (если ещё не в очереди), чтобы оценить финальное качество.
        Уже стоящие в очереди агенты не дублируем.
        """
        corrective: list[str] = []
        if after_agent == "analyst":
            if "critic" not in remaining:
                corrective.append("critic")
        elif after_agent == "generator":
            if "critic" not in remaining:
                corrective.append("critic")
            if "improver" not in remaining:
                corrective.append("improver")
        elif after_agent == "improver" and "evaluator" not in remaining:
            corrective.append("evaluator")
        return corrective

    @staticmethod
    def _parse_questions(diagnost_output: str) -> list[str]:
        """Извлечь список вопросов из вывода DiagnostAgent."""
        lines = diagnost_output.strip().splitlines()
        questions = []
        for line in lines:
            line = line.strip()
            if line.startswith("- "):
                questions.append(line[2:].strip())
        return questions

    @staticmethod
    def _router_checkpoint(context: dict[str, Any], after_agent: str) -> bool:
        """
        Проверить качество вывода агента.

        Критерии (оба должны выполняться для True):
        - Вывод непустой.
        - Вывод содержит хотя бы 20 значимых символов (не только пробелы/пунктуация).

        Возвращает True если pipeline может продолжаться без вмешательства.
        """
        output_key = f"{after_agent}_output"
        output = context.get(output_key, "").strip()
        if not output:
            return False
        meaningful_chars = sum(1 for c in output if c.isalnum())
        return meaningful_chars >= 20
