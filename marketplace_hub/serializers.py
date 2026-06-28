from rest_framework import serializers

from marketplace_hub.models import MarketplacePriceSnapshot, MarketplaceSyncLog


class MarketplaceSyncLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = MarketplaceSyncLog
        fields = [
            "id",
            "marketplace",
            "status",
            "imported_count",
            "error_count",
            "message",
            "warnings",
            "created_at",
        ]
        read_only_fields = fields


class MarketplacePriceSnapshotSerializer(serializers.ModelSerializer):
    class Meta:
        model = MarketplacePriceSnapshot
        fields = [
            "id",
            "marketplace",
            "sku",
            "name",
            "brand",
            "query",
            "price",
            "price_original",
            "rating",
            "reviews_count",
            "url",
            "timestamp",
        ]
        read_only_fields = fields
