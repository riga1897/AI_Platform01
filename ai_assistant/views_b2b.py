"""
AI-эндпоинты для B2B-портала:
POST /api/v1/ai/generate-product-description/ — генерация описания товара из характеристик.
POST /api/v1/ai/demand-forecast/ — LLM-прогноз спроса по истории заказов узла сети.
"""

from __future__ import annotations

import time
from decimal import Decimal

from django.db.models import DecimalField, Sum, Value
from django.db.models.functions import Coalesce
from drf_spectacular.utils import OpenApiExample, OpenApiResponse, extend_schema
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from ai_assistant.models import AIInteraction
from ai_assistant.providers.factory import get_llm_provider
from ai_assistant.rag.prompt_builder import redact_for_log
from electronics_network.config import app_settings
from network.permissions import IsActiveEmployee, IsAuthenticatedOrgActive


class GenerateProductDescriptionRequestSerializer(serializers.Serializer):
    name = serializers.CharField(
        max_length=255,
        help_text="Название товара",
    )
    model = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        help_text="Модель / артикул",
    )
    brand = serializers.CharField(
        max_length=100,
        required=False,
        allow_blank=True,
        help_text="Бренд",
    )
    category = serializers.CharField(
        max_length=200,
        required=False,
        allow_blank=True,
        help_text="Категория товара",
    )
    characteristics = serializers.CharField(
        max_length=2000,
        required=False,
        allow_blank=True,
        help_text="Технические характеристики (в свободной форме)",
    )
    language = serializers.ChoiceField(
        choices=["ru", "en"],
        default="ru",
        help_text="Язык описания",
    )


class GenerateProductDescriptionResponseSerializer(serializers.Serializer):
    description = serializers.CharField()
    provider = serializers.CharField()
    latency_ms = serializers.IntegerField()


class GenerateProductDescriptionView(APIView):
    """
    AI-генерация описания товара для каталога поставщика.

    Принимает название и характеристики → возвращает готовое маркетинговое описание.
    Используется в B2B-портале при публикации товара поставщиком.
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Генерация описания товара (AI)",
        description=(
            "Генерирует полное маркетинговое описание товара по минимальным характеристикам "
            "(название, модель, бренд, категория, характеристики). Использует настроенный LLM-провайдер. "
            "Предназначено для поставщиков в B2B-портале для обогащения карточек товаров."
        ),
        request=GenerateProductDescriptionRequestSerializer,
        responses={
            status.HTTP_200_OK: GenerateProductDescriptionResponseSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Некорректные данные запроса."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_503_SERVICE_UNAVAILABLE: OpenApiResponse(description="LLM-провайдер недоступен."),
        },
        examples=[
            OpenApiExample(
                "Smartphone description request",
                value={
                    "name": "Смартфон XYZ Pro",
                    "model": "XYZ-2024",
                    "brand": "TechBrand",
                    "category": "Смартфоны",
                    "characteristics": '6.7" AMOLED, 12GB RAM, 256GB, 5000 mAh, IP68',
                    "language": "ru",
                },
                request_only=True,
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        req_serializer = GenerateProductDescriptionRequestSerializer(data=request.data)
        req_serializer.is_valid(raise_exception=True)
        data = req_serializer.validated_data

        name = data["name"]
        model_str = data.get("model", "")
        brand = data.get("brand", "")
        category = data.get("category", "")
        characteristics = data.get("characteristics", "")
        language = data.get("language", "ru")

        lang_instruction = "Напиши на русском языке." if language == "ru" else "Write in English."

        system_prompt = (
            "Ты — копирайтер для интернет-магазина электроники. "
            "Твоя задача — написать короткое (3–5 предложений), убедительное и информативное "
            "маркетинговое описание товара для B2B-каталога поставщика. "
            "Не придумывай характеристики, которых нет в запросе. "
            "Используй профессиональный, деловой стиль. "
            f"{lang_instruction}"
        )

        product_info_parts = [f"Название: {name}"]
        if brand:
            product_info_parts.append(f"Бренд: {brand}")
        if model_str:
            product_info_parts.append(f"Модель: {model_str}")
        if category:
            product_info_parts.append(f"Категория: {category}")
        if characteristics:
            product_info_parts.append(f"Характеристики: {characteristics}")

        user_message = "Напиши описание товара по следующим данным:\n" + "\n".join(product_info_parts)

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]

        try:
            provider = get_llm_provider()
            t_start = time.monotonic()
            llm_response = provider.chat(messages)
            latency_ms = int((time.monotonic() - t_start) * 1000)
        except Exception:
            import logging

            logging.getLogger(__name__).exception("generate-product-description LLM call failed")
            return Response(
                {"detail": "AI-сервис временно недоступен. Попробуйте позже."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        AIInteraction.objects.create(
            provider=app_settings.ai_provider,
            input_messages=redact_for_log(messages),
            output=llm_response.content,
            tokens_input=llm_response.tokens_input,
            tokens_output=llm_response.tokens_output,
            cost_usd=llm_response.cost_usd,
            latency_ms=latency_ms,
            user=request.user,
            session_id="generate-product-description",
        )

        return Response(
            {
                "description": llm_response.content,
                "provider": app_settings.ai_provider,
                "latency_ms": latency_ms,
            }
        )


class BulkGenerateProductDescriptionRequestSerializer(serializers.Serializer):
    product_ids = serializers.ListField(
        child=serializers.IntegerField(),
        min_length=1,
        max_length=100,
        help_text="Список ID товаров (до 100)",
    )
    language = serializers.ChoiceField(
        choices=["ru", "en"],
        default="ru",
        help_text="Язык описания",
    )


class BulkGenerateProductDescriptionItemSerializer(serializers.Serializer):
    product_id = serializers.IntegerField()
    description = serializers.CharField(allow_blank=True)
    error = serializers.CharField(allow_null=True)


class BulkGenerateProductDescriptionResponseSerializer(serializers.Serializer):
    results = BulkGenerateProductDescriptionItemSerializer(many=True)
    total = serializers.IntegerField()
    succeeded = serializers.IntegerField()
    failed = serializers.IntegerField()
    provider = serializers.CharField()


class BulkGenerateProductDescriptionView(APIView):
    """
    Массовая AI-генерация описаний товаров.

    POST /api/v1/ai/bulk-generate-product-descriptions/

    Принимает список product_ids → возвращает описание для каждого товара.
    Используется в B2B-каталоге для обогащения всего ассортимента одним кликом.
    """

    permission_classes = [IsAuthenticatedOrgActive]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Массовая генерация описаний товаров (AI)",
        description=(
            "Генерирует маркетинговые описания для списка товаров одним запросом. "
            "Принимает до 100 product_ids. Для каждого товара вызывает LLM-провайдер "
            "и возвращает описание или сообщение об ошибке. "
            "Используется поставщиками для массового обогащения карточек в B2B-каталоге."
        ),
        request=BulkGenerateProductDescriptionRequestSerializer,
        responses={
            status.HTTP_200_OK: BulkGenerateProductDescriptionResponseSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Некорректные данные запроса."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_503_SERVICE_UNAVAILABLE: OpenApiResponse(description="LLM-провайдер недоступен."),
        },
        examples=[
            OpenApiExample(
                "Bulk generate for 3 products",
                value={"product_ids": [1, 2, 3], "language": "ru"},
                request_only=True,
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        import logging

        from network.models import Product

        req_serializer = BulkGenerateProductDescriptionRequestSerializer(data=request.data)
        req_serializer.is_valid(raise_exception=True)
        data = req_serializer.validated_data

        product_ids: list[int] = data["product_ids"]
        language: str = data.get("language", "ru")

        lang_instruction = "Напиши на русском языке." if language == "ru" else "Write in English."
        system_prompt = (
            "Ты — копирайтер для интернет-магазина. "
            "Твоя задача — написать короткое (3–5 предложений), убедительное и информативное "
            "маркетинговое описание товара для B2B-каталога поставщика. "
            "Не придумывай характеристики, которых нет в запросе. "
            "Используй профессиональный, деловой стиль. "
            f"{lang_instruction}"
        )

        # Ограничиваемся товарами, видимыми в каталоге поставщика (stock > 0).
        # Это повторяет queryset SupplierCatalogViewSet и не дает получить
        # AI-контент для товаров, которые не опубликованы в каталоге.
        products = {
            p.pk: p
            for p in Product.objects.select_related("category").filter(
                pk__in=product_ids, stock__gt=0
            )
        }

        logger = logging.getLogger(__name__)
        results: list[dict] = []
        succeeded = 0
        failed = 0

        try:
            provider = get_llm_provider()
        except Exception:
            logger.exception("bulk-generate-product-descriptions: failed to initialise LLM provider")
            return Response(
                {"detail": "AI-сервис временно недоступен. Попробуйте позже."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        for pid in product_ids:
            product = products.get(pid)
            if product is None:
                results.append({"product_id": pid, "description": "", "error": "Товар не найден"})
                failed += 1
                continue

            category_name = product.category.name if product.category else ""
            characteristics_parts = [
                f"Цена: {product.price} {product.currency}",
                f"На складе: {product.stock} шт.",
            ]
            characteristics = ", ".join(characteristics_parts)

            product_info_parts = [f"Название: {product.name}"]
            if product.brand:
                product_info_parts.append(f"Бренд: {product.brand}")
            if product.model:
                product_info_parts.append(f"Модель: {product.model}")
            if category_name:
                product_info_parts.append(f"Категория: {category_name}")
            if characteristics:
                product_info_parts.append(f"Характеристики: {characteristics}")

            user_message = "Напиши описание товара по следующим данным:\n" + "\n".join(product_info_parts)
            messages = [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_message},
            ]

            try:
                t_start = time.monotonic()
                llm_response = provider.chat(messages)
                latency_ms = int((time.monotonic() - t_start) * 1000)
            except Exception:
                logger.exception("bulk-generate-product-descriptions: LLM call failed for product %s", pid)
                results.append({"product_id": pid, "description": "", "error": "Ошибка генерации"})
                failed += 1
                continue

            AIInteraction.objects.create(
                provider=app_settings.ai_provider,
                input_messages=redact_for_log(messages),
                output=llm_response.content,
                tokens_input=llm_response.tokens_input,
                tokens_output=llm_response.tokens_output,
                cost_usd=llm_response.cost_usd,
                latency_ms=latency_ms,
                user=request.user,
                session_id="bulk-generate-product-descriptions",
            )

            results.append({"product_id": pid, "description": llm_response.content, "error": None})
            succeeded += 1

        return Response(
            {
                "results": results,
                "total": len(product_ids),
                "succeeded": succeeded,
                "failed": failed,
                "provider": app_settings.ai_provider,
            }
        )


class DemandForecastRequestSerializer(serializers.Serializer):
    node_id = serializers.IntegerField(help_text="ID узла сети (NetworkNode)")
    period = serializers.ChoiceField(
        choices=["week", "month", "quarter"],
        default="month",
        help_text="Период прогноза: week / month / quarter",
    )


class DemandForecastResponseSerializer(serializers.Serializer):
    node_id = serializers.IntegerField()
    node_name = serializers.CharField()
    period = serializers.CharField()
    forecast = serializers.CharField()
    provider = serializers.CharField()
    latency_ms = serializers.IntegerField()


class DemandForecastView(APIView):
    """
    AI-прогноз спроса для франчайзи / операционного менеджера.

    POST /api/v1/ai/demand-forecast/

    Анализирует историю заказов узла сети (NetworkNode) и возвращает LLM-нарратив
    с прогнозом спроса на указанный период.
    """

    permission_classes = [IsActiveEmployee]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "ai"

    @extend_schema(
        summary="Прогноз спроса (AI)",
        description=(
            "Анализирует историю заказов узла сети (NetworkNode) и возвращает LLM-нарратив "
            "с прогнозом спроса на запрошенный период (week / month / quarter). "
            "Предназначено для операторов франчайзинга и операционных менеджеров."
        ),
        request=DemandForecastRequestSerializer,
        responses={
            status.HTTP_200_OK: DemandForecastResponseSerializer,
            status.HTTP_400_BAD_REQUEST: OpenApiResponse(description="Некорректные данные запроса."),
            status.HTTP_401_UNAUTHORIZED: OpenApiResponse(description="Требуется аутентификация."),
            status.HTTP_403_FORBIDDEN: OpenApiResponse(description="Требуется доступ сотрудника."),
            status.HTTP_404_NOT_FOUND: OpenApiResponse(description="Узел сети не найден."),
            status.HTTP_503_SERVICE_UNAVAILABLE: OpenApiResponse(description="LLM-провайдер недоступен."),
        },
        examples=[
            OpenApiExample(
                "Forecast for node 1 (month)",
                value={"node_id": 1, "period": "month"},
                request_only=True,
            ),
        ],
    )
    def post(self, request: Request) -> Response:
        from network.models import NetworkNode, Order, OrderItem

        req_serializer = DemandForecastRequestSerializer(data=request.data)
        req_serializer.is_valid(raise_exception=True)
        data = req_serializer.validated_data

        node_id: int = data["node_id"]
        period: str = data["period"]

        try:
            node = NetworkNode.objects.get(pk=node_id)
        except NetworkNode.DoesNotExist:
            return Response({"detail": "Узел сети не найден."}, status=status.HTTP_404_NOT_FOUND)

        orders = Order.objects.filter(
            seller_node=node,
            status__in=["CONFIRMED", "SHIPPED", "DELIVERED"],
        ).prefetch_related("items__product")

        order_count = orders.count()
        # Используем Coalesce(..., Value(Decimal("0"), output_field=DecimalField()))
        # — обязательно для Django 6: Coalesce(Sum(...), 0) падает с
        # FieldError("mixed types: DecimalField, IntegerField"). См. тот же
        # паттерн в network/views/analytics.py:FranchiseSummaryView.
        total_revenue = orders.aggregate(
            total=Coalesce(
                Sum("total_amount"),
                Value(Decimal("0"), output_field=DecimalField()),
            )
        )["total"]

        top_items_qs = (
            OrderItem.objects.filter(
                order__seller_node=node,
                order__status__in=["CONFIRMED", "SHIPPED", "DELIVERED"],
            )
            .values("product__name")
            .annotate(qty=Sum("quantity"))
            .order_by("-qty")[:5]
        )
        top_products_str = (
            ", ".join(f"{item['product__name']} ({item['qty']} шт.)" for item in top_items_qs) or "нет данных"
        )

        period_labels = {"week": "неделю", "month": "месяц", "quarter": "квартал"}
        period_label = period_labels.get(period, period)

        system_prompt = (
            "Ты — аналитик спроса для франчайзинговой сети продажи электроники. "
            "На основе исторических данных по заказам конкретного узла сети "
            "сформируй краткий прогноз спроса (3–6 предложений) на указанный период. "
            "Укажи, какие товары стоит закупить в первую очередь, и дай рекомендации "
            "по управлению запасами. Используй деловой стиль, пиши на русском языке."
        )
        user_message = (
            f"Узел сети: {node.name} (тип: {node.get_node_type_display()}, город: {node.city}).\n"
            f"Период прогноза: {period_label}.\n"
            f"Всего заказов в истории: {order_count}.\n"
            f"Суммарная выручка: {float(total_revenue):,.2f} руб.\n"
            f"Топ-5 товаров по количеству продаж: {top_products_str}.\n\n"
            "Сформируй прогноз спроса и рекомендации по закупкам."
        )

        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]

        try:
            provider = get_llm_provider()
            t_start = time.monotonic()
            llm_response = provider.chat(messages)
            latency_ms = int((time.monotonic() - t_start) * 1000)
        except Exception:
            import logging

            logging.getLogger(__name__).exception("demand-forecast LLM call failed")
            return Response(
                {"detail": "AI-сервис временно недоступен. Попробуйте позже."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        AIInteraction.objects.create(
            provider=app_settings.ai_provider,
            input_messages=redact_for_log(messages),
            output=llm_response.content,
            tokens_input=llm_response.tokens_input,
            tokens_output=llm_response.tokens_output,
            cost_usd=llm_response.cost_usd,
            latency_ms=latency_ms,
            user=request.user,
            session_id="demand-forecast",
        )

        return Response(
            {
                "node_id": node.pk,
                "node_name": node.name,
                "period": period,
                "forecast": llm_response.content,
                "provider": app_settings.ai_provider,
                "latency_ms": latency_ms,
            }
        )
