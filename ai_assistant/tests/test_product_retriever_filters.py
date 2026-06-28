from dataclasses import dataclass

from ai_assistant.rag.product_retriever import _post_filter_products


@dataclass
class FakeProduct:
    name: str
    description: str
    sku: str


def test_strict_vertical_filters_irrelevant_consumer_products():
    products = [
        FakeProduct(name="Gaming Headset X", description="audio gear", sku="GM-01"),
        FakeProduct(name="Smartwatch Fit", description="fitness wearable", sku="SW-02"),
        FakeProduct(name="POS Terminal Pro", description="payments horeca inventory", sku="POS-10"),
    ]
    result = _post_filter_products(
        products,
        semantic_tags=("coffee-shop", "payments", "inventory"),
        strict_vertical=True,
        top_k=5,
    )
    assert len(result) == 1
    assert result[0].name == "POS Terminal Pro"


def test_low_confidence_items_are_rejected_in_strict_mode():
    products = [
        FakeProduct(name="Generic Tablet", description="display only", sku="TAB-10"),
        FakeProduct(name="Payment Terminal", description="payments inventory horeca", sku="PAY-10"),
    ]
    result = _post_filter_products(
        products,
        semantic_tags=("coffee-shop", "payments", "inventory", "receipt-printing"),
        strict_vertical=True,
        top_k=5,
    )
    assert len(result) == 1
    assert result[0].name == "Payment Terminal"
