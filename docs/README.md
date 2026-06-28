# Документация проекта

Документация приведена к текущему состоянию MVP: главный демонстрационный слой состоит из портала и четырех самостоятельных продуктовых витрин: PayGuard, Инженер аналогов, ProfitGuard и Карточки товаров.

## Актуальный статус

MVP в демонстрационном объеме завершен и зафиксирован. Это не production-ready версия: загрузка файлов, OCR, реальные внешние действия, production security/policy layer и backend orchestration AI Pipeline относятся к следующему этапу.

## Быстрый вход

| Документ | Для чего |
|---|---|
| [`mvp/demo-script.md`](mvp/demo-script.md) | Порядок демонстрации MVP заказчику. |
| [`planning/roadmap.md`](planning/roadmap.md) | Текущий статус, решения и журнал изменений. |
| [`adr/`](adr/) | Архитектурные решения, влияющие на несколько подсистем. |
| [`technical/development.md`](technical/development.md) | Запуск, порты, окружения, Docker и диагностические endpoints. |
| [`mvp/ai-pipeline-strategy.md`](mvp/ai-pipeline-strategy.md) | Граница AI Pipeline и Security Agent в MVP. |
| [`product/positioning.md`](product/positioning.md) | Продуктовое позиционирование и упаковка. |

## Структура

| Папка | Содержание |
|---|---|
| `mvp/` | MVP-статус, сценарий демонстрации, стратегия AI Pipeline. |
| `planning/` | Roadmap и решения по развитию. |
| `adr/` | Architecture Decision Records: правила, которые нельзя переизобретать в отдельных документах. |
| `product/` | Позиционирование продуктов и коммерческая логика. |
| `technical/` | Разработка, маршруты frontend, требования, email compatibility. |
| `demo-assets/` | Изображения для демонстрации и презентации. |
| `project-notes/` | Исторические заметки по окружению и прежнему направлению проекта. |

## Что считается источником правды

1. Текущий MVP-статус: [`planning/roadmap.md`](planning/roadmap.md).
2. Порядок демонстрации: [`mvp/demo-script.md`](mvp/demo-script.md).
3. Границы AI-слоя: [`mvp/ai-pipeline-strategy.md`](mvp/ai-pipeline-strategy.md).
4. Архитектурные решения по окружениям и режимам запуска: [`adr/`](adr/).

Исторические документы и входные материалы, если они остаются в репозитории, не должны переопределять актуальный MVP-статус.
