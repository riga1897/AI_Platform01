# ADR 0001: Разделение ролей DEBUG и ENVIRONMENT

## Статус

Accepted

## Контекст

В проекте есть два похожих на первый взгляд переключателя:

- `DEBUG` — технический режим Django;
- `ENVIRONMENT` — смысловое окружение проекта: `dev`, `preprod`, `prod`.

Если использовать их как взаимозаменяемые признаки, появляется путаница: локальный backend, полный Docker, preprod и production начинают вести себя по-разному в зависимости от случайной комбинации переменных. Особенно это опасно для страниц проверки, health endpoints, security guards, логирования и production-like тестирования.

## Решение

`DEBUG` и `ENVIRONMENT` имеют разные роли.

| Окружение | DEBUG | ENVIRONMENT | Назначение |
|---|---|---|---|
| Локальная разработка | `True` | `dev` | Быстрая разработка, Vite, удобные локальные подсказки |
| Полный Docker / проверка перед CI | `False` | `preprod` | Production-like проверка без настоящего production |
| Production | `False` | `prod` | Боевой режим с fail-fast защитами |

Правила:

- `DEBUG=True` допустим только для локальной разработки с `ENVIRONMENT=dev`.
- Полный Docker запускается как `ENVIRONMENT=preprod` и `DEBUG=False`.
- Production не отлаживается через `DEBUG=True`.
- Логика dev/preprod/prod должна опираться на `ENVIRONMENT`, а не на `DEBUG`.
- Django debug-поведение, формат ошибок и удобство локальной разработки могут опираться на `DEBUG`.

## Последствия

- `/check/` показывает ссылку на локальный Vite `http://localhost:5173/` только при `ENVIRONMENT=dev`.
- В `preprod` и `prod` `/check/` не показывает локальные frontend-ссылки.
- Production-диагностика выполняется через `LOG_LEVEL=DEBUG`, Sentry, логи и защищенные диагностические инструменты, а не через `DEBUG=True`.
- Тестовые settings могут работать с `DEBUG=False`; dev-сценарии должны явно выставлять `ENVIRONMENT=dev`.
- Security guards остаются привязанными к `ENVIRONMENT=prod`, потому что это смысловой production-режим.

## Почему ADR появился сейчас

Раньше вопрос выглядел как локальная настройка запуска и портов. После разделения локального backend, Vite, полного Docker, `/check/`, `preprod` и production стало ясно, что это архитектурная политика, влияющая на несколько подсистем. Поэтому решение вынесено в ADR.
