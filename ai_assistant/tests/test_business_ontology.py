from ai_assistant.business_ontology import (
    DEPENDENCY_GRAPH,
    STARTER_KITS,
    VERTICAL_RELATIONSHIPS,
    VERTICALS,
    detect_business_intent,
    intent_relationships,
    intent_tags,
)


def test_detect_business_intent_coffee():
    assert detect_business_intent("Что нужно для открытия кофейни?") == "coffee_shop"


def test_detect_business_intent_unknown_returns_none():
    assert detect_business_intent("Подбери мне случайный гаджет") is None


def test_intent_tags_for_warehouse():
    tags = intent_tags("warehouse")
    assert "warehouse" in tags
    assert "logistics" in tags


def test_verticals_and_kits_cover_demo_requirements():
    assert len(VERTICALS) >= 12
    assert "coffee_shop_standard_kit" in STARTER_KITS
    assert "coffee_shop_premium_kit" in STARTER_KITS
    assert "warehouse_operations_kit" in STARTER_KITS


def test_vertical_relationships_are_defined():
    rel = intent_relationships("coffee_shop")
    assert "inventory" in rel
    assert "analytics" in rel
    assert "coffee_shop" in VERTICAL_RELATIONSHIPS


def test_dependency_graph_contains_pos_requirements():
    dep = DEPENDENCY_GRAPH["pos-terminal"]
    assert "payment-terminal" in dep.required
    assert "self-checkout" in dep.upgrades
