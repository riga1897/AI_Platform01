from __future__ import annotations

from dataclasses import dataclass

from ai_assistant.business_ontology import STARTER_KITS


@dataclass(frozen=True)
class CompletenessResult:
    score: int
    missing: tuple[str, ...]


@dataclass(frozen=True)
class CoverageResult:
    coverage_score: float
    available_domains: tuple[str, ...]
    missing_domains: tuple[str, ...]


REQUIRED_CAPABILITIES: dict[str, tuple[str, ...]] = {
    "coffee_shop": ("payments", "inventory", "security", "packaging"),
    "dark_kitchen": ("delivery", "packaging", "inventory", "operations"),
    "restaurant": ("payments", "kitchen", "inventory", "operations"),
    "beauty_salon": ("appointments", "payments", "sterilization", "operations"),
    "warehouse": ("rfid", "inventory", "logistics", "replenishment"),
    "retail_store": ("pos", "payments", "inventory", "security"),
    "franchise_ops": ("operations", "analytics", "inventory", "procurement"),
}

CAPABILITY_SYNONYMS: dict[str, tuple[str, ...]] = {
    "payments": ("payment", "эквайринг", "pos", "касс"),
    "inventory": ("inventory", "склад", "barcode", "scanner", "rfid"),
    "security": ("security", "камера", "anti-theft", "безопас"),
    "packaging": ("packaging", "упаков", "label", "printer"),
    "kitchen": ("kitchen", "кухн", "horeca", "espresso"),
    "operations": ("operations", "dashboard", "ops", "workflow"),
    "appointments": ("appointment", "запис", "booking"),
    "sterilization": ("steriliz", "стерилиз"),
    "delivery": ("delivery", "достав", "logistics"),
    "rfid": ("rfid",),
    "logistics": ("logistics", "shipping", "отгруз"),
    "replenishment": ("replenishment", "пополнен", "min-stock"),
    "procurement": ("procurement", "rfq", "закуп"),
    "analytics": ("analytics", "kpi", "отчет"),
    "pos": ("pos", "касс", "terminal"),
}


def select_starter_kit(intent: str | None, tier: str = "standard") -> dict[str, object] | None:
    if not intent:
        return None
    for kit in STARTER_KITS.values():
        if not isinstance(kit, dict):
            continue
        if kit.get("vertical") != intent:
            continue
        tiers = kit.get("tiers", ())
        if isinstance(tiers, tuple) and tier in tiers:
            return kit
    for kit in STARTER_KITS.values():
        if isinstance(kit, dict) and kit.get("vertical") == intent:
            return kit
    return None


def choose_bundle_tier(message: str) -> str:
    text = message.lower()
    if any(token in text for token in ("премиум", "premium", "vip", "топ")):
        return "premium"
    if any(token in text for token in ("бюджет", "budget", "эконом", "дешев")):
        return "budget"
    return "standard"


def bundle_completeness(intent: str | None, selected_tags: tuple[str, ...]) -> CompletenessResult:
    required = REQUIRED_CAPABILITIES.get(intent or "", ())
    if not required:
        return CompletenessResult(score=100, missing=())
    selected = set(selected_tags)
    missing = tuple(tag for tag in required if tag not in selected)
    covered = len(required) - len(missing)
    score = int((covered / len(required)) * 100)
    return CompletenessResult(score=score, missing=missing)


def inventory_coverage(intent: str | None, selected_tags: tuple[str, ...]) -> CoverageResult:
    required = REQUIRED_CAPABILITIES.get(intent or "", ())
    if not required:
        return CoverageResult(coverage_score=1.0, available_domains=(), missing_domains=())
    haystack = " ".join(selected_tags).lower()
    available: list[str] = []
    missing: list[str] = []
    for domain in required:
        syn = CAPABILITY_SYNONYMS.get(domain, (domain,))
        if any(token in haystack for token in syn):
            available.append(domain)
        else:
            missing.append(domain)
    coverage = round(len(available) / max(1, len(required)), 2)
    return CoverageResult(
        coverage_score=coverage,
        available_domains=tuple(available),
        missing_domains=tuple(missing),
    )


def procurement_reasoning(intent: str | None, tags: tuple[str, ...]) -> str:
    if not intent:
        return "Подбор выполнен по релевантности каталога и доступности."
    tags_str = ", ".join(tags[:5]) if tags else "базовые бизнес-теги"
    return (
        "Выбор позиций основан на бизнес-сценарии, совместимости операционной инфраструктуры, "
        f"операционных ролях и теге(ах): {tags_str}. "
        "Рекомендуется запросить RFQ у 2-3 поставщиков и сверить MOQ/сроки."
    )


def honesty_notice(intent: str | None, coverage: CoverageResult) -> str:
    if coverage.coverage_score >= 0.7:
        return "Покрытие инвентаря достаточное для MVP-запуска, но перед закупкой проверьте критичные зависимости."
    missing = ", ".join(coverage.missing_domains[:5]) if coverage.missing_domains else "критичных зон нет"
    return (
        "Честная оценка: текущий демо-инвентарь покрывает сценарий частично. "
        f"Не хватает: {missing}. Лучше признать пробелы и доукомплектовать каталог, чем подменять нерелевантными товарами."
    )


def ops_preview(intent: str | None) -> str:
    if intent == "coffee_shop":
        return "Ops preview: кассовый контур, инвентаризация сырья, алерты по остаткам и пики продаж по сменам."
    if intent == "beauty_salon":
        return "Ops preview: расписание мастеров, контроль стерилизации, остатки расходников и загрузка по слотам."
    return "Ops preview: мониторинг запасов, закупок и ключевых операционных KPI."


def saas_scaling_path(intent: str | None) -> str:
    if intent == "coffee_shop":
        return "SaaS scaling path: POS analytics -> мульти-точки -> централизованные закупки -> сеть франшизы."
    if intent == "beauty_salon":
        return "SaaS scaling path: запись и CRM -> сеть салонов -> единый закупочный контур -> операционная аналитика."
    return "SaaS scaling path: базовый модуль -> операционный контроль -> мульти-локации -> сеть."
