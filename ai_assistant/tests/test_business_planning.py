from ai_assistant.business_planning import (
    bundle_completeness,
    choose_bundle_tier,
    honesty_notice,
    inventory_coverage,
    ops_preview,
    procurement_reasoning,
    saas_scaling_path,
    select_starter_kit,
)
from ai_assistant.business_ontology import intent_tags


def test_select_starter_kit_for_coffee_shop():
    kit = select_starter_kit("coffee_shop", tier="standard")
    assert kit is not None
    assert "Starter Kit" in str(kit["title"])


def test_select_starter_kit_handles_empty_intent():
    assert select_starter_kit(None) is None


def test_select_starter_kit_falls_back_to_any_tier():
    kit = select_starter_kit("coffee_shop", tier="enterprise")
    assert kit is not None
    assert kit["vertical"] == "coffee_shop"


def test_select_starter_kit_skips_malformed_entries(monkeypatch):
    from ai_assistant import business_planning

    monkeypatch.setattr(
        business_planning,
        "STARTER_KITS",
        {
            "broken": "not-a-kit",
            "valid": {
                "title": "Coffee Kit",
                "vertical": "coffee_shop",
                "required_tags": ("coffee-shop",),
                "tiers": ("standard",),
            },
        },
    )

    kit = select_starter_kit("coffee_shop", tier="standard")

    assert kit is not None
    assert kit["vertical"] == "coffee_shop"


def test_select_starter_kit_returns_none_when_no_vertical_matches():
    assert select_starter_kit("unknown", tier="standard") is None


def test_bundle_completeness_reports_missing():
    result = bundle_completeness("coffee_shop", ("payments", "inventory"))
    assert result.score < 100
    assert "security" in result.missing


def test_bundle_completeness_unknown_intent_is_complete():
    result = bundle_completeness(None, ())
    assert result.score == 100
    assert result.missing == ()


def test_procurement_reasoning_mentions_business_logic():
    text = procurement_reasoning("warehouse", ("warehouse", "logistics", "inventory"))
    assert "бизнес-сценарии" in text
    assert "MOQ" in text


def test_procurement_reasoning_without_intent_uses_generic_text():
    assert procurement_reasoning(None, ()) == "Подбор выполнен по релевантности каталога и доступности."


def test_choose_bundle_tier_prefers_budget_keywords():
    assert choose_bundle_tier("Нужен бюджетный вариант для старта") == "budget"


def test_choose_bundle_tier_prefers_premium_keywords():
    assert choose_bundle_tier("Нужен premium комплект") == "premium"


def test_choose_bundle_tier_defaults_to_standard():
    assert choose_bundle_tier("Нужен обычный комплект") == "standard"


def test_ops_and_saas_preview_for_beauty():
    assert "расписание мастеров" in ops_preview("beauty_salon")
    assert "CRM" in saas_scaling_path("beauty_salon")


def test_ops_and_saas_preview_for_coffee_shop():
    assert "кассовый контур" in ops_preview("coffee_shop")
    assert "POS analytics" in saas_scaling_path("coffee_shop")


def test_ops_and_saas_preview_default_text():
    assert "ключевых операционных KPI" in ops_preview("warehouse")
    assert "мульти-локации" in saas_scaling_path("warehouse")


def test_inventory_coverage_marks_missing_domains():
    coverage = inventory_coverage("coffee_shop", ("payments", "display"))
    assert coverage.coverage_score < 1.0
    assert "payments" in coverage.available_domains
    assert "inventory" in coverage.missing_domains


def test_inventory_coverage_unknown_intent_is_complete():
    coverage = inventory_coverage(None, ())
    assert coverage.coverage_score == 1.0
    assert coverage.available_domains == ()
    assert coverage.missing_domains == ()


def test_honesty_notice_for_low_coverage():
    coverage = inventory_coverage("coffee_shop", ("display",))
    text = honesty_notice("coffee_shop", coverage)
    assert "Честная оценка" in text
    assert "Не хватает" in text


def test_intent_tags_unknown_intent_returns_empty_tuple():
    assert intent_tags("unknown") == ()
