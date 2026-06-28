from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class VerticalSpec:
    key: str
    label: str
    tags: tuple[str, ...]


@dataclass(frozen=True)
class DependencySpec:
    required: tuple[str, ...]
    optional: tuple[str, ...]
    upgrades: tuple[str, ...]


VERTICALS: tuple[VerticalSpec, ...] = (
    VerticalSpec("coffee_shop", "Coffee Shop / Cafe", ("coffee-shop", "horeca", "payments", "inventory", "starter-kit")),
    VerticalSpec("dark_kitchen", "Dark Kitchen", ("dark-kitchen", "horeca", "delivery", "packaging", "operations")),
    VerticalSpec("restaurant", "Restaurant", ("restaurant", "horeca", "kitchen", "payments", "procurement")),
    VerticalSpec("beauty_salon", "Beauty Salon", ("beauty", "salon", "appointments", "payments", "starter-kit")),
    VerticalSpec("retail_store", "Retail Store", ("retail", "store", "pos", "inventory", "operations")),
    VerticalSpec("warehouse", "Warehouse", ("warehouse", "logistics", "rfid", "inventory", "operations")),
    VerticalSpec("grocery", "Grocery / Mini Market", ("grocery", "mini-market", "refrigeration", "payments", "procurement")),
    VerticalSpec("fashion_retail", "Fashion Retail", ("fashion", "retail", "pos", "display", "starter-kit")),
    VerticalSpec("electronics_retail", "Electronics Retail", ("electronics", "retail", "warranty", "inventory", "security")),
    VerticalSpec("small_office", "Small Office / Startup", ("office", "startup", "collaboration", "networking", "operations")),
    VerticalSpec("logistics_delivery", "Logistics / Delivery", ("logistics", "delivery", "tracking", "fleet", "operations")),
    VerticalSpec("franchise_ops", "Franchise Operations", ("franchise", "operations", "kpi", "procurement", "control-center")),
)


VERTICAL_RELATIONSHIPS: dict[str, tuple[str, ...]] = {
    "coffee_shop": ("infrastructure", "procurement", "operations", "staffing", "inventory", "replenishment", "analytics", "expansion"),
    "dark_kitchen": ("kitchen-infrastructure", "delivery-operations", "inventory", "packaging", "replenishment", "analytics"),
    "restaurant": ("kitchen-infrastructure", "payments", "inventory", "staffing", "replenishment", "analytics"),
    "beauty_salon": ("appointment-system", "reception", "sterilization", "inventory", "staffing", "analytics"),
    "retail_store": ("smart-retail", "queue-management", "payments", "inventory", "security", "analytics"),
    "warehouse": ("warehouse-automation", "logistics", "rfid", "inventory", "replenishment", "analytics"),
    "grocery": ("refrigeration", "packaging", "inventory", "payments", "replenishment", "analytics"),
    "fashion_retail": ("smart-retail", "customer-display", "inventory", "payments", "analytics"),
    "electronics_retail": ("smart-retail", "retail-security", "inventory", "warranty", "analytics"),
    "small_office": ("office-infrastructure", "business-networking", "collaboration", "security", "analytics"),
    "logistics_delivery": ("logistics-systems", "tracking", "inventory", "replenishment", "analytics"),
    "franchise_ops": ("franchise-management", "multi-location-control", "inventory", "procurement", "analytics"),
}


DEPENDENCY_GRAPH: dict[str, DependencySpec] = {
    "pos-terminal": DependencySpec(
        required=("payment-terminal", "receipt-printer"),
        optional=("customer-display", "queue-management"),
        upgrades=("self-checkout", "smart-analytics"),
    ),
    "warehouse-rfid": DependencySpec(
        required=("inventory-tablet", "label-printer"),
        optional=("pallet-tracker", "warehouse-camera"),
        upgrades=("warehouse-automation", "predictive-replenishment"),
    ),
    "salon-appointment-system": DependencySpec(
        required=("reception-desk", "payment-terminal"),
        optional=("waiting-display", "ring-light"),
        upgrades=("crm-loyalty", "smart-scheduling"),
    ),
}


INTENT_KEYWORDS: dict[str, tuple[str, ...]] = {
    "coffee_shop": ("кофейн", "coffee shop", "cafe", "эспрессо"),
    "dark_kitchen": ("dark kitchen", "дарк китчен", "доставка еды"),
    "restaurant": ("ресторан", "restaurant", "хорека"),
    "beauty_salon": ("салон", "beauty", "парикмахер", "маникюр"),
    "retail_store": ("рознич", "retail store", "магазин"),
    "warehouse": ("склад", "warehouse", "паллет", "стеллаж"),
    "grocery": ("продуктов", "grocery", "мини маркет", "мини-маркет"),
    "fashion_retail": ("fashion", "одежд", "бутик"),
    "electronics_retail": ("электроник", "electronics retail"),
    "small_office": ("офис", "startup", "стартап"),
    "logistics_delivery": ("логист", "delivery", "доставка", "курьер"),
    "franchise_ops": ("франшиз", "franchise", "сеть точек"),
}


STARTER_KITS: dict[str, dict[str, object]] = {
    "coffee_shop_small_cafe_kit": {
        "title": "Small Cafe Kit",
        "vertical": "coffee_shop",
        "required_tags": ("coffee-shop", "payments", "inventory", "security"),
        "tiers": ("budget",),
    },
    "coffee_shop_standard_kit": {
        "title": "Coffee Shop Starter Kit",
        "vertical": "coffee_shop",
        "required_tags": ("coffee-shop", "payments", "inventory", "packaging"),
        "tiers": ("standard",),
    },
    "coffee_shop_premium_kit": {
        "title": "Premium Cafe Kit",
        "vertical": "coffee_shop",
        "required_tags": ("coffee-shop", "payments", "inventory", "analytics"),
        "tiers": ("premium",),
    },
    "coffee_shop_mobile_cart_kit": {
        "title": "Mobile Coffee Cart Kit",
        "vertical": "coffee_shop",
        "required_tags": ("coffee-shop", "payments", "mobile-pos", "operations"),
        "tiers": ("budget", "standard"),
    },
    "beauty_salon_starter_kit": {
        "title": "Beauty Salon Starter Kit",
        "vertical": "beauty_salon",
        "required_tags": ("beauty", "appointments", "payments", "operations"),
        "tiers": ("standard",),
    },
    "beauty_salon_express_kit": {
        "title": "Beauty Express Studio Kit",
        "vertical": "beauty_salon",
        "required_tags": ("beauty", "appointments", "reception", "payments"),
        "tiers": ("budget",),
    },
    "beauty_salon_premium_kit": {
        "title": "Premium Beauty Salon Kit",
        "vertical": "beauty_salon",
        "required_tags": ("beauty", "appointments", "sterilization", "analytics"),
        "tiers": ("premium",),
    },
    "warehouse_operations_kit": {
        "title": "Warehouse Operations Kit",
        "vertical": "warehouse",
        "required_tags": ("warehouse", "rfid", "inventory", "logistics"),
        "tiers": ("budget", "standard", "premium"),
    },
    "retail_pos_infrastructure_kit": {
        "title": "Retail POS Infrastructure Kit",
        "vertical": "retail_store",
        "required_tags": ("retail", "pos", "payments", "inventory"),
        "tiers": ("budget", "standard", "premium"),
    },
    "restaurant_launch_kit": {
        "title": "Restaurant Launch Kit",
        "vertical": "restaurant",
        "required_tags": ("restaurant", "kitchen", "payments", "starter-kit"),
        "tiers": ("budget", "standard", "premium"),
    },
    "dark_kitchen_launch_kit": {
        "title": "Dark Kitchen Launch Kit",
        "vertical": "dark_kitchen",
        "required_tags": ("dark-kitchen", "delivery", "packaging", "operations"),
        "tiers": ("budget", "standard", "premium"),
    },
    "franchise_control_kit": {
        "title": "Franchise Control Kit",
        "vertical": "franchise_ops",
        "required_tags": ("franchise", "operations", "inventory", "analytics"),
        "tiers": ("standard", "premium"),
    },
}


def detect_business_intent(message: str) -> str | None:
    text = message.lower()
    for intent, keywords in INTENT_KEYWORDS.items():
        if any(keyword in text for keyword in keywords):
            return intent
    return None


def intent_tags(intent: str | None) -> tuple[str, ...]:
    if not intent:
        return ()
    for vertical in VERTICALS:
        if vertical.key == intent:
            return vertical.tags
    return ()


def intent_relationships(intent: str | None) -> tuple[str, ...]:
    if not intent:
        return ()
    return VERTICAL_RELATIONSHIPS.get(intent, ())
