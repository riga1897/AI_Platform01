"""Backend-данные и расчеты для демонстрационных MVP-продуктов."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from drf_spectacular.utils import OpenApiTypes, extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

PAYGUARD_CASES: list[dict[str, Any]] = [
    {
        "id": "cheese",
        "title": "Сыр гауда 2 кг",
        "supplier": "ФудСервис Юг",
        "position": "Сыр гауда 2 кг",
        "invoicePrice": 1380,
        "baselinePrice": 1200,
        "controlSource": "Договорная цена",
        "quantity": 240,
        "pack": "короб 6 шт",
    },
    {
        "id": "chicken",
        "title": "Куриное филе",
        "supplier": "АгроПоставка",
        "position": "Куриное филе охлажденное",
        "invoicePrice": 385,
        "baselinePrice": 352,
        "controlSource": "История закупок",
        "quantity": 680,
        "pack": "лоток 5 кг",
    },
    {
        "id": "coffee",
        "title": "Кофе зерно",
        "supplier": "Кофе Трейд",
        "position": "Кофе зерно арабика 1 кг",
        "invoicePrice": 1180,
        "baselinePrice": 1185,
        "controlSource": "Прайс поставщика",
        "quantity": 90,
        "pack": "пакет 1 кг",
    },
    {
        "id": "milk",
        "title": "Молоко 3,2%",
        "supplier": "Ферма Север",
        "position": "Молоко пастеризованное 3,2%",
        "invoicePrice": 92,
        "baselinePrice": 88,
        "controlSource": "Медиана по сети",
        "quantity": 360,
        "pack": "короб 12 шт",
    },
]


def _payguard_draft(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "supplier": item["supplier"],
        "position": item["position"],
        "invoicePrice": item["invoicePrice"],
        "baselinePrice": item["baselinePrice"],
        "controlSource": item["controlSource"],
        "quantity": item["quantity"],
        "pack": item["pack"],
    }


def _payguard_analysis(draft: dict[str, Any]) -> dict[str, Any]:
    invoice_price = float(draft.get("invoicePrice") or 0)
    baseline_price = float(draft.get("baselinePrice") or 0)
    quantity = float(draft.get("quantity") or 0)
    deviation = ((invoice_price - baseline_price) / baseline_price) * 100 if baseline_price > 0 else 0
    overpay = max(0, invoice_price - baseline_price) * max(0, quantity)
    risk_score = min(98, max(8, round(abs(deviation) * 3.6 + overpay / 1400)))

    if deviation >= 14 or overpay >= 50000:
        return {
            "deviation": deviation,
            "overpay": overpay,
            "riskScore": risk_score,
            "status": "На удержание",
            "tone": "#dc2626",
            "summary": "Оплату лучше остановить до пояснения поставщика.",
            "reason": "Цена заметно выше контрольной цены PayGuard. Риск переплаты требует ручного подтверждения.",
            "action": "Отправить строку на удержание, запросить объяснение и проверить фасовку.",
            "trigger": "Срабатывает при отклонении цены от 14% или потенциальной переплате от 50 000 ₽.",
            "actionPack": [
                "Удержать оплату до подтверждения цены.",
                "Запросить у поставщика причину изменения цены или фасовки.",
                "Передать кейс закупкам и финансам с расчетом переплаты.",
            ],
        }
    if deviation >= 7:
        return {
            "deviation": deviation,
            "overpay": overpay,
            "riskScore": risk_score,
            "status": "На согласование",
            "tone": "#d97706",
            "summary": "Нужно согласование ответственного сотрудника.",
            "reason": "Отклонение выше рабочего порога, но сумма риска не блокирующая.",
            "action": "Отправить строку на согласование с расчетом переплаты и историей цены.",
            "trigger": "Срабатывает при отклонении цены от 7% до 14%, если сумма риска не требует удержания.",
            "actionPack": [
                "Показать ответственному расчет отклонения.",
                "Приложить базовую или договорную цену.",
                "Разрешить оплату только после подтверждения.",
            ],
        }
    if deviation >= 2:
        return {
            "deviation": deviation,
            "overpay": overpay,
            "riskScore": risk_score,
            "status": "Запросить пояснение",
            "tone": "#2563eb",
            "summary": "Достаточно запросить короткое пояснение.",
            "reason": "Есть умеренный рост цены, который может быть связан с сезонностью или упаковкой.",
            "action": "Запросить пояснение поставщика и сохранить его в карточке документа.",
            "trigger": "Срабатывает при отклонении цены от 2% до 7%.",
            "actionPack": [
                "Запросить короткое пояснение у поставщика.",
                "Проверить фасовку и единицу измерения.",
                "Сохранить пояснение в истории документа.",
            ],
        }
    return {
        "deviation": deviation,
        "overpay": overpay,
        "riskScore": min(18, risk_score),
        "status": "К оплате",
        "tone": "#059669",
        "summary": "Документ проходит проверку PayGuard.",
        "reason": "Цена находится в допустимом диапазоне относительно базы.",
        "action": "Передать строку к оплате без дополнительного согласования.",
        "trigger": "Срабатывает, когда цена не выше контрольной цены больше чем на 2%.",
        "actionPack": [
            "Отметить строку как проверенную.",
            "Передать строку к оплате без дополнительного согласования.",
            "Сохранить расчет в журнале проверки.",
        ],
    }


def _names(rows: list[dict[str, Any]]) -> str:
    return ", ".join(row["item"]["title"] for row in rows) if rows else "нет строк"


def _payguard_payload(active_case_id: str | None = None, draft: dict[str, Any] | None = None) -> dict[str, Any]:
    active_id = active_case_id or PAYGUARD_CASES[0]["id"]
    active_case = next((item for item in PAYGUARD_CASES if item["id"] == active_id), PAYGUARD_CASES[0])
    active_draft = draft or _payguard_draft(active_case)
    rows: list[dict[str, Any]] = []
    for item in PAYGUARD_CASES:
        row_item = deepcopy(item)
        row_draft = active_draft if item["id"] == active_id else _payguard_draft(item)
        if item["id"] == active_id:
            row_item.update(row_draft)
        rows.append({"item": row_item, "analysis": _payguard_analysis(row_draft)})

    groups = {
        "payableRows": [row for row in rows if row["analysis"]["status"] == "К оплате"],
        "holdRows": [row for row in rows if row["analysis"]["status"] == "На удержание"],
        "approvalRows": [row for row in rows if row["analysis"]["status"] == "На согласование"],
        "explanationRows": [row for row in rows if row["analysis"]["status"] == "Запросить пояснение"],
    }
    risk_rows = len(groups["holdRows"]) + len(groups["approvalRows"]) + len(groups["explanationRows"])
    if groups["holdRows"]:
        decision_title = "Частичная оплата"
        decision_text = "Оплатить только проверенные строки, проблемные строки отправить на удержание, согласование или пояснение."
        decision_tone = "#dc2626"
    elif groups["approvalRows"]:
        decision_title = "Оплата после согласования"
        decision_text = "Сначала согласовать рискованные строки, затем передать документ к оплате."
        decision_tone = "#d97706"
    elif groups["explanationRows"]:
        decision_title = "Оплата после пояснений"
        decision_text = "Запросить пояснения по отмеченным строкам, затем передать документ к оплате."
        decision_tone = "#2563eb"
    else:
        decision_title = "Можно оплатить полностью"
        decision_text = "Все строки прошли проверку, документ можно передать к оплате."
        decision_tone = "#059669"

    return {
        "cases": deepcopy(PAYGUARD_CASES),
        "activeCaseId": active_id,
        "draft": active_draft,
        "rows": rows,
        "summary": {
            "totalOverpay": sum(row["analysis"]["overpay"] for row in rows),
            "riskRows": risk_rows,
            "readyRows": len(rows) - risk_rows,
            "decisionTitle": decision_title,
            "decisionText": decision_text,
            "decisionTone": decision_tone,
            "payableRows": len(groups["payableRows"]),
            "holdRows": len(groups["holdRows"]),
            "approvalRows": len(groups["approvalRows"]),
            "explanationRows": len(groups["explanationRows"]),
            "payableNames": _names(groups["payableRows"]),
            "holdNames": _names(groups["holdRows"]),
            "approvalNames": _names(groups["approvalRows"]),
            "explanationNames": _names(groups["explanationRows"]),
        },
    }


SOURCE_REQUEST: dict[str, Any] = {
    "customer": "ТехноПром",
    "requestSource": "Заявка клиента из CRM #RFQ-1842",
    "priceSource": "История КП и последняя согласованная цена",
    "evidenceSources": ["Карточка исходного SKU", "Datasheet производителя", "Внутренний каталог", "История замен"],
}

REQUEST_LINES: list[dict[str, Any]] = [
    {
        "id": "line-filter",
        "article": "ABC-123",
        "name": "Фильтр тонкой очистки для линии розлива",
        "specs": "10 мкм, резьба 1/2, рабочее давление до 10 бар, пищевой допуск",
        "quantity": 40,
        "requestPrice": None,
        "controlPrice": 1600,
        "lineStatus": "Подбор выполнен",
    },
    {
        "id": "line-sensor",
        "article": "PRS-44",
        "name": "Датчик давления для пищевой линии",
        "specs": "0-10 бар, резьба 1/4, IP65, нержавеющий корпус",
        "quantity": 12,
        "requestPrice": 2100,
        "controlPrice": 2200,
        "lineStatus": "Нужен подбор",
    },
    {
        "id": "line-pump",
        "article": "NKM-20",
        "name": "Насос моющий для CIP-контура",
        "specs": "20 л/мин, пищевая среда, температура до 80 C",
        "quantity": 2,
        "requestPrice": None,
        "controlPrice": 50000,
        "lineStatus": "Нужен datasheet",
    },
    {
        "id": "line-valve",
        "article": "VAL-900",
        "name": "Клапан санитарный с редким фланцем",
        "specs": "DN25, редкий фланец, пищевая среда, температура до 120 C",
        "quantity": 6,
        "requestPrice": None,
        "controlPrice": 12800,
        "lineStatus": "Нет предложения",
    },
]


def _candidate(
    id_: str,
    article: str,
    name: str,
    brand: str,
    price: int,
    confidence: int,
    datasheet: int,
    recommendation: str,
    specs_match: str,
    difference: str,
    action_pack: list[str],
    availability: str = "В наличии",
) -> dict[str, Any]:
    return {
        "id": id_,
        "article": article,
        "name": name,
        "brand": brand,
        "price": price,
        "availability": availability,
        "confidence": confidence,
        "datasheet": datasheet,
        "recommendation": recommendation,
        "specsMatch": specs_match,
        "difference": difference,
        "actionPack": action_pack,
    }


CANDIDATES_BY_LINE: dict[str, list[dict[str, Any]]] = {
    "line-filter": [
        _candidate(
            "xyz-889",
            "XYZ-889",
            "Фильтр тонкой очистки 10 мкм",
            "NordFilter",
            1840,
            86,
            98,
            "На проверку",
            "Совпадают резьба, давление, класс фильтрации и пищевой допуск.",
            "Отличается материал корпуса: нержавеющая сталь вместо армированного пластика; нужно проверить температуру, среду и монтаж.",
            [
                "Не отправлять как финально одобренный аналог без инженерного подтверждения.",
                "Проверить материал корпуса, рабочую температуру, среду и монтаж.",
                "Приложить datasheet и явно отметить отличие материала в черновике предложения.",
            ],
        ),
        _candidate(
            "ftr-900",
            "FTR-900",
            "Картридж фильтра 10 мкм",
            "AquaLine",
            1560,
            94,
            93,
            "Рекомендовать",
            "Совпадают фильтрация, давление, резьба и материал корпуса; пищевой допуск подтвержден datasheet.",
            "Отличается производитель и срок поставки: склад 2 дня вместо наличия.",
            [
                "Включить в черновик предложения как основной аналог.",
                "Приложить datasheet и отметить совпадающие параметры.",
                "Показать срок поставки 2 дня как коммерческое ограничение.",
            ],
            "Склад 2 дня",
        ),
        _candidate(
            "abc-120",
            "ABC-120",
            "Фильтр промышленный 5 мкм",
            "CleanFlow",
            1720,
            74,
            80,
            "На проверку",
            "Совпадают резьба и давление.",
            "Класс фильтрации 5 мкм вместо 10 мкм, срок поставки дольше.",
            [
                "Проверить допустимость более тонкой фильтрации.",
                "Согласовать срок поставки с менеджером.",
                "Использовать только если клиент допускает замену класса фильтрации.",
            ],
            "Под заказ",
        ),
        _candidate(
            "cn-55",
            "CN-55",
            "Фильтр сетчатый 50 мкм",
            "BaseParts",
            920,
            48,
            62,
            "Не подходит",
            "Совпадает только резьба.",
            "Не совпадает класс фильтрации и нет подтверждения по давлению.",
            [
                "Исключить из предложения.",
                "Не использовать как замену для текущего запроса.",
                "Оставить в истории как отклоненный кандидат.",
            ],
        ),
    ],
    "line-sensor": [
        _candidate(
            "prs-44a",
            "PRS-44A",
            "Датчик давления 0-10 бар, IP65",
            "Sensorika",
            2380,
            91,
            95,
            "Рекомендовать",
            "Совпадают диапазон давления, резьба, класс защиты и корпус из нержавеющей стали.",
            "Цена выше цены в запросе; перед отправкой предложения требуется коммерческое согласование.",
            [
                "Включить в черновик предложения как основной аналог.",
                "Приложить datasheet и отметить совпадение диапазона давления и резьбы.",
                "Согласовать цену, потому что аналог дороже цены в запросе.",
            ],
        ),
        _candidate(
            "prs-40",
            "PRS-40",
            "Датчик давления 0-6 бар",
            "FlowParts",
            1680,
            69,
            82,
            "На проверку",
            "Совпадают резьба и класс защиты.",
            "Диапазон давления ниже требуемого 0-10 бар, поэтому нужна инженерная проверка.",
            [
                "Не отправлять клиенту без проверки рабочего давления.",
                "Уточнить фактическое давление в линии.",
                "Оставить как резервный вариант только при подтверждении инженером.",
            ],
            "Склад 4 дня",
        ),
        _candidate(
            "prs-lite",
            "PRS-Lite",
            "Бытовой датчик давления",
            "BaseParts",
            790,
            38,
            54,
            "Не подходит",
            "Совпадает только тип подключения.",
            "Нет пищевого допуска и промышленного класса защиты.",
            ["Исключить из предложения.", "Не использовать для пищевой линии.", "Сохранить как отклоненный кандидат."],
        ),
    ],
    "line-pump": [
        _candidate(
            "cip-22",
            "CIP-22",
            "Моющий насос 22 л/мин для пищевой среды",
            "AquaLine",
            48600,
            88,
            91,
            "На проверку",
            "Совпадают производительность, пищевая среда и температурный режим до 80 C.",
            "Есть расхождение по типу подключения к CIP-контуру: требуется подтверждение инженера перед заменой.",
            [
                "Не делать основным аналогом без проверки подключения к CIP-контуру.",
                "Приложить datasheet по температуре, пищевому допуску и типу подключения.",
                "Передать инженеру на подтверждение совместимости с линией.",
            ],
            "Склад 3 дня",
        ),
        _candidate(
            "nkm-18",
            "NKM-18",
            "Насос 18 л/мин для моющего контура",
            "NordPump",
            39200,
            76,
            87,
            "На проверку",
            "Совпадает среда и температура.",
            "Производительность ниже требуемых 20 л/мин, нужна инженерная проверка.",
            [
                "Проверить допустимость производительности 18 л/мин.",
                "Уточнить запас по расходу в контуре.",
                "Не делать основным аналогом без подтверждения инженера.",
            ],
        ),
        _candidate(
            "pump-basic",
            "PUMP-Basic",
            "Насос общего назначения",
            "BaseParts",
            24800,
            42,
            58,
            "Не подходит",
            "Совпадает только примерная производительность.",
            "Нет подтверждения пищевой среды и температуры 80 C.",
            ["Исключить из предложения.", "Не использовать для CIP-контура.", "Запросить у поставщика промышленный пищевой аналог."],
        ),
    ],
    "line-valve": [],
}


def _tone_for_recommendation(recommendation: str) -> str:
    if recommendation == "Рекомендовать":
        return "#059669"
    if recommendation == "На проверку":
        return "#d97706"
    return "#dc2626"


def _line_result(line: dict[str, Any]) -> dict[str, Any]:
    candidates = CANDIDATES_BY_LINE.get(line["id"], [])
    recommended = next((candidate for candidate in candidates if candidate["recommendation"] == "Рекомендовать"), None)
    review = [candidate for candidate in candidates if candidate["recommendation"] == "На проверку"]
    rejected = [candidate for candidate in candidates if candidate["recommendation"] == "Не подходит"]
    if not candidates:
        return {
            "tone": "#475569",
            "status": "Нет предложения",
            "candidate": "нет",
            "action": "Создать RFQ поставщикам или передать в ручной подбор.",
            "note": "Нет складского или datasheet-подтвержденного аналога.",
        }
    if recommended:
        needs_price_approval = recommended["price"] > line["controlPrice"]
        return {
            "tone": "#d97706" if needs_price_approval else "#059669",
            "status": "Рекомендовать после согласования цены" if needs_price_approval else "Рекомендовать",
            "candidate": recommended["article"],
            "action": "Согласовать цену перед включением в предложение." if needs_price_approval else "Можно использовать как основной аналог.",
            "note": f"{recommended['confidence']}% уверенность, {recommended['datasheet']}% datasheet.",
        }
    if review:
        return {
            "tone": "#d97706",
            "status": "На инженерную проверку",
            "candidate": ", ".join(candidate["article"] for candidate in review),
            "action": "Проверить ограничения по характеристикам, материалу, среде или сроку.",
            "note": f"{len(review)} кандидат(а) нельзя рекомендовать автоматически.",
        }
    return {
        "tone": "#dc2626",
        "status": "Исключить",
        "candidate": ", ".join(candidate["article"] for candidate in rejected) if rejected else "нет",
        "action": "Не использовать найденные кандидаты, нужен новый поиск.",
        "note": "Подходящих подтвержденных замен нет.",
    }


def _xref_payload() -> dict[str, Any]:
    candidates_by_line = deepcopy(CANDIDATES_BY_LINE)
    lines = deepcopy(REQUEST_LINES)
    line_results = [{"line": line, "result": _line_result(line)} for line in lines]
    ready = sum(1 for item in line_results if item["result"]["status"] == "Рекомендовать")
    price_approval = sum(1 for item in line_results if item["result"]["status"] == "Рекомендовать после согласования цены")
    engineering = sum(1 for item in line_results if item["result"]["status"] == "На инженерную проверку")
    no_offer = sum(1 for item in line_results if item["result"]["status"] == "Нет предложения")
    for line in lines:
        for candidate in candidates_by_line.get(line["id"], []):
            candidate["tone"] = _tone_for_recommendation(candidate["recommendation"])
            candidate["commercialTone"] = "#d97706" if candidate["price"] > line["controlPrice"] else "#059669"
            candidate["commercialCheck"] = "Согласовать цену" if candidate["price"] > line["controlPrice"] else "Цена в норме"
            candidate["priceDelta"] = ((candidate["price"] - line["controlPrice"]) / line["controlPrice"]) * 100
    return {
        "sourceRequest": deepcopy(SOURCE_REQUEST),
        "requestLines": lines,
        "candidatesByLine": candidates_by_line,
        "lineResults": line_results,
        "documentSummary": {
            "ready": ready,
            "priceApproval": price_approval,
            "engineering": engineering,
            "noOffer": no_offer,
            "decision": "Частично готово: есть строки с действиями"
            if no_offer > 0 or engineering > 0 or price_approval > 0
            else "Все строки готовы к использованию",
        },
    }


PROFIT_CASES: list[dict[str, Any]] = [
    {
        "id": "promo-second-pair",
        "title": "Акция -30% на вторую пару",
        "channel": "Розница + сайт",
        "store": "Сеть",
        "category": "Обувь",
        "period": "90 дней",
        "revenue": 3_840_000,
        "expectedMargin": 38,
        "actualMargin": 27,
        "leakAmount": 420_000,
        "confidence": 91,
        "reason": "Выручка выросла, но скидка съела маржу: в корзинах часто продается вторая пара с низкой наценкой.",
        "status": "Изменить промо",
        "action": "Пересобрать механику: ограничить скидку товарами с маржой выше 35% и поставить стоп-лист SKU.",
        "actionPack": [
            "Остановить текущую механику для низкомаржинальных SKU.",
            "Оставить скидку только для товаров с достаточной валовой маржой.",
            "Передать маркетингу список SKU, где промо уводит продажу ниже целевой прибыли.",
        ],
    },
    {
        "id": "store-manual-discounts",
        "title": "Магазин N4: ручные скидки",
        "channel": "Офлайн",
        "store": "Магазин N4",
        "category": "Одежда",
        "period": "30 дней",
        "revenue": 1_260_000,
        "expectedMargin": 42,
        "actualMargin": 31,
        "leakAmount": 186_000,
        "confidence": 86,
        "reason": "Ручные скидки на кассе на 46% выше среднего по сети и чаще применяются к товарам без промо.",
        "status": "Запросить объяснение",
        "action": "Запросить объяснение у управляющего, проверить правила ручных скидок и роли кассиров.",
        "actionPack": [
            "Сформировать список чеков с ручной скидкой выше порога.",
            "Проверить, кто применял скидку и была ли причина в комментарии.",
            "Ограничить право ручной скидки до подтверждения управляющим.",
        ],
    },
    {
        "id": "returns-without-sale",
        "title": "Возвраты без связи с продажей",
        "channel": "Розница",
        "store": "Магазины N2, N7",
        "category": "Аксессуары",
        "period": "45 дней",
        "revenue": 640_000,
        "expectedMargin": 44,
        "actualMargin": 22,
        "leakAmount": 128_000,
        "confidence": 78,
        "reason": "Часть возвратов не связана с исходной продажей или проходит с отличающейся ценой.",
        "status": "Проверить возвраты",
        "action": "Проверить возвраты без исходного чека, сверить цену возврата и ограничить ручные операции.",
        "actionPack": [
            "Поднять список возвратов без связанного чека.",
            "Сверить цену возврата с исходной продажей и программой лояльности.",
            "Передать спорные операции службе контроля.",
        ],
    },
    {
        "id": "loyalty-overlap",
        "title": "Наложение промо и лояльности",
        "channel": "Сайт",
        "store": "Онлайн",
        "category": "Lifestyle",
        "period": "14 дней",
        "revenue": 920_000,
        "expectedMargin": 36,
        "actualMargin": 34,
        "leakAmount": 24_000,
        "confidence": 67,
        "reason": "Промокод и бонусы лояльности иногда применяются вместе, но сумма риска пока умеренная.",
        "status": "Наблюдать",
        "action": "Оставить мониторинг и проверить правила совместимости скидок перед следующим промо.",
        "actionPack": [
            "Добавить правило контроля наложения промокода и бонусов.",
            "Проверить 20 крупнейших чеков с двойной скидкой.",
            "Вернуться к кейсу, если сумма риска превысит рабочий порог.",
        ],
    },
]


def _profit_tone(status_value: str) -> str:
    if status_value == "Изменить промо":
        return "#dc2626"
    if status_value == "Запросить объяснение":
        return "#d97706"
    if status_value == "Проверить возвраты":
        return "#2563eb"
    return "#059669"


def _profit_priority(status_value: str) -> str:
    return "Высокий" if status_value == "Изменить промо" else "Средний" if status_value in {"Запросить объяснение", "Проверить возвраты"} else "Низкий"


def _profit_payload() -> dict[str, Any]:
    cases = deepcopy(PROFIT_CASES)
    for case in cases:
        case["tone"] = _profit_tone(case["status"])
        case["priority"] = _profit_priority(case["status"])
        case["marginGap"] = max(0, case["expectedMargin"] - case["actualMargin"])
    groups = {
        "promo": [case for case in cases if case["status"] == "Изменить промо"],
        "explain": [case for case in cases if case["status"] == "Запросить объяснение"],
        "returns": [case for case in cases if case["status"] == "Проверить возвраты"],
        "monitor": [case for case in cases if case["status"] == "Наблюдать"],
    }
    if groups["promo"]:
        decision_title = "Нужно вмешательство в промо"
        decision_text = "Сначала изменить промо-механику, затем проверить ручные скидки и возвраты. Наблюдаемые кейсы оставить в мониторинге."
        decision_tone = "#dc2626"
    elif groups["explain"] or groups["returns"]:
        decision_title = "Есть операционные утечки"
        decision_text = "Проверить операционные кейсы и закрепить ограничения в правилах скидок и возвратов."
        decision_tone = "#d97706"
    else:
        decision_title = "Критичных утечек нет"
        decision_text = "Оставить мониторинг и вернуться к проверке на следующем периоде."
        decision_tone = "#059669"
    return {
        "cases": cases,
        "summary": {
            "totalLeak": sum(case["leakAmount"] for case in cases),
            "avgMarginGap": sum(case["marginGap"] for case in cases) / len(cases),
            "decisionTitle": decision_title,
            "decisionText": decision_text,
            "decisionTone": decision_tone,
            "promo": len(groups["promo"]),
            "explain": len(groups["explain"]),
            "returns": len(groups["returns"]),
            "monitor": len(groups["monitor"]),
            "promoNames": _case_names(groups["promo"]),
            "explainNames": _case_names(groups["explain"]),
            "returnsNames": _case_names(groups["returns"]),
            "monitorNames": _case_names(groups["monitor"]),
        },
    }


def _case_names(rows: list[dict[str, Any]]) -> str:
    return ", ".join(row["title"] for row in rows) if rows else "нет"


class PayGuardDemoView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Демо-данные PayGuard",
        responses={200: OpenApiTypes.OBJECT},
        tags=["ai-assistant"],
    )
    def get(self, request: Request) -> Response:
        return Response(_payguard_payload())

    @extend_schema(
        summary="Пересчитать демо-данные PayGuard",
        request=OpenApiTypes.OBJECT,
        responses={200: OpenApiTypes.OBJECT},
        tags=["ai-assistant"],
    )
    def post(self, request: Request) -> Response:
        return Response(_payguard_payload(request.data.get("activeCaseId"), request.data.get("draft")))


class CrossReferenceDemoView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Демо-данные CrossReference",
        responses={200: OpenApiTypes.OBJECT},
        tags=["ai-assistant"],
    )
    def get(self, request: Request) -> Response:
        return Response(_xref_payload())


class ProfitGuardDemoView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Демо-данные ProfitGuard",
        responses={200: OpenApiTypes.OBJECT},
        tags=["ai-assistant"],
    )
    def get(self, request: Request) -> Response:
        return Response(_profit_payload())
