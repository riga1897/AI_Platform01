"""
Сериализаторы для API приложения network.

Пакет разделён на доменные модули:
  - catalog   : Category, Product
  - network   : NetworkNode
  - orders    : Order, OrderItem, ReturnRequest
  - warehouse : Inventory, StockMovement

Все публичные имена реэкспортируются здесь для обратной совместимости.
"""

from network.serializers.catalog import (
    CategorySerializer,
    ProductSerializer,
    ProductWriteSerializer,
)
from network.serializers.network import (
    NetworkNodeCreateUpdateSerializer,
    NetworkNodeSerializer,
)
from network.serializers.orders import (
    OrderItemSerializer,
    OrderSerializer,
    OrderWriteSerializer,
    ReturnRequestSerializer,
    ReturnRequestWriteSerializer,
)
from network.serializers.warehouse import (
    InventorySerializer,
    StockMovementSerializer,
)
from network.serializers.rfq import (
    RFQItemSerializer,
    RFQItemWriteSerializer,
    RFQSerializer,
    RFQStatusUpdateSerializer,
    RFQWriteSerializer,
)
from network.serializers.wishlist import WishlistItemSerializer, WishlistSerializer

__all__ = [
    "CategorySerializer",
    "ProductSerializer",
    "ProductWriteSerializer",
    "NetworkNodeSerializer",
    "NetworkNodeCreateUpdateSerializer",
    "OrderItemSerializer",
    "OrderSerializer",
    "OrderWriteSerializer",
    "ReturnRequestSerializer",
    "ReturnRequestWriteSerializer",
    "InventorySerializer",
    "StockMovementSerializer",
    "WishlistSerializer",
    "WishlistItemSerializer",
    "RFQSerializer",
    "RFQWriteSerializer",
    "RFQItemSerializer",
    "RFQItemWriteSerializer",
    "RFQStatusUpdateSerializer",
]
