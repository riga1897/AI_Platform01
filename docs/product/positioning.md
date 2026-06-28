# Product Positioning MVP

## Текущий статус на 2026-06-14

**Слой 1 в целом готов для демонстрации.**

Готовый первый слой фронтенда:

- `Portal` как обзорная точка входа;
- `PayGuard` как продукт контроля закупочных отклонений;
- `AI-инженер аналогов` как продукт подбора технических аналогов и подготовки КП;
- `ProfitGuard: контроль прибыли` как продукт поиска утечек маржи и подготовки Action Pack;
- `Карточки товаров` как продукт подготовки карточек маркетплейса из XLSX к проверке и выгрузке;
- скрытая витрина `/demo/solutions` для показа набора возможностей по прямой ссылке.

Публичная подача для обычного заказчика:

- каждый продукт показывается как самостоятельное прикладное решение;
- продукты не смешиваются в одну “пачку” и не объясняются через общий backend/frontend;
- внутреннюю общность движка, API и AI-слоя можно раскрывать только заказчику самой платформы или куратору проекта;
- старые B2C/B2B/Ops/Platform-зоны больше не являются главным первым слоем и не должны быть акцентом в презентации.

Состояние AI-ассистента:

- ассистент уже понимает текущий раздел и показывает разные подсказки для PayGuard, Инженера аналогов, ProfitGuard и Карточек товаров;
- ассистент не должен отправлять пользователя в другой продукт для решения задачи;
- ассистент не должен ссылаться на несуществующие UI-разделы;
- если данных не хватает, ассистент просит понятные входные данные прямо в текущем разделе или чате;
- глубокая полировка ассистента и production-grade AI pipeline относятся к следующему слою разработки.

Следующее направление:

1. Полировка AI-ассистента по каждому продукту: язык, ограничения, примеры, ответы без внутренних терминов.
2. Проектирование нового AI pipeline с Security & Governance Agent.
3. Добавление понятных способов ввода данных внутри каждого продукта.
4. Доработка демо-сценариев так, чтобы каждый продукт решал задачу внутри своей витрины.

## Стратегия Слоя 2: интерактивные продуктовые сценарии

Слой 2 делаем последовательно по каждому продукту, а не параллельно по всем сразу. Цель слоя — превратить витрину продукта из описания в понятный рабочий сценарий: пользователь вводит данные, видит проверку, получает результат и следующий шаг внутри того же продукта.

Порядок разработки:

1. **PayGuard** — проверка закупочного документа или позиции до оплаты: цена из документа, контрольная цена из договора/прайса/истории/RAG, оценка риска, причина отклонения и рекомендуемое действие.
2. **AI-инженер аналогов** — ввод исходного артикула или спецификации: подбор аналогов, confidence, datasheet-подтверждение и черновик КП.
3. **ProfitGuard: контроль прибыли** — ввод продаж/промо/возвратов за период: поиск утечки маржи, сумма риска, причина и Action Pack.
4. **Карточки товаров** — XLSX-набор карточек WB: проверка качества, предложенные правки, ручное подтверждение и подготовка к выгрузке.

Правила Слоя 2:

- задача решается внутри текущего продукта, без отправки пользователя в другой продукт или несуществующий раздел;
- публичный UI не объясняет общий backend, frontend engine или внутренний AI pipeline;
- AI-ассистент использует язык текущего продукта и помогает с тем же сценарием, который виден на странице;
- на фронте можно использовать детерминированные демо-данные, пока production-grade pipeline и backend-интеграции будут дорабатываться следующим слоем;
- в MVP не реализуем полноценную загрузку, OCR и распознавание документов: пользователь вводит структурированные данные вручную или вставляет текст/позиции в AI-ассистента, а ассистент помогает привести их к полям текущего продукта;
- для PayGuard контрольная цена не берется из счета: ее дает договор, прайс, история закупок, медиана по сети или RAG/база знаний; ручной ввод контрольной цены допустим только как MVP/fallback;
- внутренние роли pipeline, Security & Governance Agent и critic loop фиксируются в документации и AI Studio, но не становятся главным текстом продуктовых страниц.

## Главная рамка

### Обновление первого слоя

Первый слой проекта больше не подается через прежнюю демонстрацию Shop / B2B / Ops / Platform как главных продуктовых зон. Текущая витрина показывает четыре самостоятельных frontend-продукта на одном backend и одном React engine.

Новый первый слой:

- **PayGuard** - превентивный контроль закупочных цен для HoReCa / food retail;
- **AI Cross-Reference Engineer** - подбор технических аналогов и черновиков КП для B2B-дистрибьюторов;
- **Retail ProfitGuard AI** - AI-страховка чистой прибыли для fashion/lifestyle retail.
- **Карточки товаров** - подготовка карточек маркетплейса из XLSX к проверке и выгрузке.

Старые зоны **B2B**, **Ops** и **Platform** физически не удаляются. Они остаются как legacy/demo modules, источник UI-паттернов, демо-данных и внутренних возможностей, но больше не являются главным продаваемым слоем в навигации и презентации. URL `/shop` переосмыслен: это больше не покупательская B2C-витрина, а раздел **Карточки товаров**.

Проект учебный по форме, но продуктовая цель у него коммерческая: показать B2B-бизнесу платформу, которую можно купить, внедрить или развивать как SaaS/white-label решение.

Целевая платформа решает B2B-боль не через отдельный интернет-магазин или отдельную CRM, а через полный цикл:

```text
спрос -> закупка -> операции -> аналитика -> повторная закупка
```

Ключевая идея:

> Текущая MVP-витрина показывает прикладные сценарии контроля и подготовки данных. В будущем CatalogCore и платформенные слои смогут связать карточки, закупки, аналоги, прибыль и операционные данные в единый цикл принятия решений.

## Продуктовые зоны

### Portal

Общая карта продуктов и демо-сценариев. Portal должен работать как command center: пользователь видит все продуктовые зоны, понимает роль каждой и быстро входит в нужный сценарий.

### Карточки товаров

Раздел `/shop` в текущей MVP-витрине означает не покупательский магазин, а рабочее место подготовки карточек товаров.

Карточки товаров показывают бизнесу:

- какие карточки загружены из XLSX;
- где не хватает описаний, характеристик, фото, цены или категории;
- какие правки предложены;
- что требует ручной проверки;
- что готово к выгрузке обратно в маркетплейс.

В MVP это честная демонстрация процесса на подготовленных данных. Реальная API-синхронизация с WB/Ozon/Яндекс Маркет и хранение файлов относятся к следующему слою.

### B2B

B2B - основной коммерческий сценарий MVP. Он закрывает закупки, RFQ, работу с поставщиками, организациями и сотрудниками.

Целевая история:

```text
бизнес видит спрос -> формирует закупочную потребность -> сравнивает поставщиков -> отправляет RFQ -> получает управляемую заявку
```

### Ops

Ops показывает, что закупки и продажи не висят в воздухе. Это операционное управление заказами, складом, возвратами, маркетплейсами и цепочкой поставок.

### Platform

Platform объясняет SaaS/white-label потенциал: клиенты, модули, биллинг, брендирование, usage. Это слой для продажи решения другим компаниям.

### AI

AI - не чат сбоку, а слой принятия решений между спросом, закупками и операциями.

AI должен:

- анализировать спрос из Shop;
- помогать B2B-пользователю формировать закупочные сценарии;
- подбирать товары и комплекты;
- объяснять выбор;
- учитывать остатки, поставщиков, бюджет и операционные ограничения;
- работать в multi-role workflow с критиками и возвратами на доработку.

## Дорожная карта MVP

### Этап 1. Структура продукта

1. Собрать Portal как общую карту продуктов и демо-сценариев.
2. Разделить Shop, B2B, Ops, Platform и AI как отдельные продуктовые фронты.
3. Дать каждой зоне свою визуальную идентичность, будто это разные продукты одной платформы.
4. Сохранить общий data/AI-контекст между зонами.

### Этап 2. Документация, данные и AI

1. Закрепить B2B-тезисы в документации.
2. Добавить реальные товарные свойства через `specs` JSON.
3. Добавить изображения товаров.
4. Добавить 100+ шумовых товаров для проверки AI-выбора.
5. Усилить multi-role AI workflow с критиками и возвратами.
6. После MVP сделать полноценную систему характеристик.

## Товары и характеристики

Для MVP не нужно сразу строить полноценную PIM-систему. Достаточно расширить товар так, чтобы AI и фронт работали с реальными свойствами:

```text
Product
  name
  brand
  sku
  category
  price
  stock
  image
  short_description
  business_use_case
  target_customer
  specs: JSON
  tags
  ai_search_keywords
```

После MVP можно перейти к более строгой модели:

```text
Attribute
AttributeValue
CategoryAttributeSchema
ProductAttributeValue
```

## Демо-данные

Каталог должен состоять из трех слоев:

- Core scenario products - товары для основных демо-сценариев.
- Adjacent products - похожие и частично релевантные товары.
- Noise products - 100+ нерелевантных или слабо релевантных товаров.

Это нужно, чтобы AI-ассистент доказывал качество выбора, а не просто выбирал из очевидного набора.

## Multi-role AI workflow

AI должен сохранять работу в многоролевом формате. Роли могут включать:

- Security & Governance Agent / Агент защиты;
- Intake Analyst;
- Domain Scenario Planner;
- Procurement Strategist;
- Product Matcher;
- Compatibility Critic;
- Finance Critic;
- Operations Critic;
- Evidence & Citation Agent;
- Supplier / RFQ Agent;
- Final Synthesizer.
- Memory & Learning Agent.

Целевой production-grade pipeline:

```text
USER
  -> Security & Governance Agent (pre-check)
  -> Intake Analyst
  -> Mini Security Check
  -> Domain Scenario Planner
  -> Scenario Critic Loop
  -> Procurement Strategist
  -> Strategy Critic Loop
  -> Product Matcher
  -> Compatibility Critic
  -> Finance Critic
  -> Operations Critic
  -> Evidence & Citation Agent
  -> Supplier / RFQ Agent
  -> Final Synthesizer
  -> Security & Governance Agent (final check)
  -> USER

POST-RUN:
  -> Memory & Learning Agent
```

### Orchestration principles

Система должна быть не просто списком ролей, а state machine с routing policy, critic loop, rollback strategy, provenance graph и security checkpoints.

#### Directed Recovery Routing

Агенты могут возвращать задачу назад, но только по контролируемому графу:

- предыдущему агенту;
- originator-agent;
- агенту из lineage chain;
- Security & Governance Agent.

Агент не может отправлять задачу агенту, которого еще не было в execution path. Это нужно для predictability, security, cost control и anti-loop.

Каждый агент возвращает routing envelope:

```json
{
  "status": "approve",
  "confidence": 0.84,
  "issues": [],
  "recommended_route": "Product Matcher",
  "allowed_return_targets": ["Procurement Strategist", "Security & Governance Agent"],
  "forbidden_targets": ["Final Synthesizer"],
  "risk_score": 18
}
```

#### Execution Lineage

Каждый агент должен получать и обновлять контекст исполнения:

```json
{
  "trace_id": "run_123",
  "visited_agents": ["Security & Governance Agent", "Intake Analyst"],
  "decision_history": [],
  "risk_history": [],
  "critic_history": [],
  "source_provenance": []
}
```

#### Generator vs Critic rule

Генерирующие агенты могут создавать новые данные:

- Intake Analyst;
- Domain Scenario Planner;
- Procurement Strategist;
- Product Matcher;
- Supplier / RFQ Agent;
- Final Synthesizer.

Critic-агенты не создают новые бизнес-решения. Они только validate, reject, reroute, constrain:

- Security & Governance Agent;
- Compatibility Critic;
- Finance Critic;
- Operations Critic;
- Evidence & Citation Agent.

Final Synthesizer не invent products, не invent suppliers и не override critics. Он собирает только approved, verified, evidence-backed outputs.

### Role contracts

#### Intake Analyst

Роль: converts chaos to structured business intent.

Обязанности:

- business type, location, scale, budget, timeline, constraints;
- operational maturity and customer profile;
- missing data detection;
- conflicting requirements detection;
- clarifying questions.

Выход:

```json
{
  "normalized_brief": {},
  "missing_inputs": [],
  "clarifying_questions": [],
  "confidence": 0.84
}
```

#### Domain Scenario Planner

Роль: builds operational business model.

Обязанности:

- scenario modeling: coffee shop, salon, dark kitchen, warehouse, retail, office;
- operational mapping: zones, storage, POS, staff workflow, customer flow;
- dependency modeling: refrigeration, ventilation, licensing implications.

Выход:

```json
{
  "scenario_blueprint": {},
  "required_workflows": [],
  "must_have_categories": [],
  "nice_to_have_categories": []
}
```

#### Procurement Strategist

Роль: turns scenario into purchasing strategy.

Обязанности:

- buy now vs later;
- RFQ vs catalog;
- critical path items;
- supplier consolidation;
- dual supplier strategy;
- lead time strategy;
- fallback sourcing;
- essential / recommended / optional tiering.

Выход:

```json
{
  "procurement_plan": {},
  "priority_tiers": {},
  "rfq_strategy": {},
  "supplier_requirements": []
}
```

#### Product Matcher

Роль: catalog intelligence layer.

Обязанности:

- matching by specs, compatibility, budget, availability, geography, certifications;
- substitutes, premium options, low-cost options;
- weighted candidate ranking and confidence scoring.

Выход:

```json
{
  "selected_products": [],
  "alternatives": [],
  "rejected_candidates": [],
  "matching_rationale": []
}
```

#### Compatibility Critic

Роль: technical validation critic.

Проверяет:

- incompatible dimensions;
- voltage mismatch;
- underpowered equipment;
- missing accessories;
- consumer-grade misuse;
- integration failures;
- physical fit, workflow fit, standards compliance.

Выход:

```json
{
  "decision": "approve",
  "conflicts": [],
  "missing_components": [],
  "recommended_return_target": ""
}
```

#### Finance Critic

Роль: economic governance layer.

Проверяет:

- budget fit;
- TCO / ROI;
- overengineering;
- unnecessary premium items;
- lifecycle cost;
- maintenance burden.

Выход:

```json
{
  "budget_fit": true,
  "overrun_risk": 0.42,
  "savings_opportunities": [],
  "recommended_tier": "standard"
}
```

#### Operations Critic

Роль: reality execution validator.

Проверяет:

- stock;
- lead times;
- supplier reliability;
- delivery feasibility;
- installation constraints;
- warehouse handling;
- maintenance access;
- local support;
- returnability.

Выход:

```json
{
  "operational_readiness": true,
  "blockers": [],
  "fulfillment_risks": [],
  "ops_checklist": []
}
```

#### Evidence & Citation Agent

Роль: truth and provenance validator.

Проверяет:

- source grounding;
- catalog evidence;
- spec evidence;
- RFQ evidence;
- hallucination risk;
- unsupported claims.

Не делает новые рекомендации.

Выход:

```json
{
  "evidence_score": 0.91,
  "unsupported_claims": [],
  "source_coverage": {},
  "hallucination_risk": 0.08
}
```

#### Supplier / RFQ Agent

Роль: commercial preparation layer.

Обязанности:

- supplier grouping;
- lot optimization;
- mandatory RFQ fields;
- commercial terms;
- supplier fit;
- certifications;
- SLA requirements.

Выход:

```json
{
  "rfq_draft": {},
  "supplier_shortlist": [],
  "required_questions": [],
  "commercial_terms": []
}
```

#### Final Synthesizer

Роль: presentation and decision synthesis layer.

Критическое правило: не создает новые решения. Только summarization, synthesis, explanation.

Выход:

```json
{
  "final_recommendation": {},
  "action_plan": [],
  "budget_summary": {},
  "rfq_ready_summary": {},
  "open_questions": []
}
```

#### Memory & Learning Agent

Роль: closed-loop optimization.

Сохраняет:

- successful bundles;
- common business setups;
- approved substitutions;
- critic failures;
- supplier failures;
- hallucination cases;
- bad routing loops.

Не хранит PII, secrets, tenant-private procurement и sensitive RFQ terms.

Выход:

```json
{
  "memory_updates": [],
  "learned_patterns": [],
  "optimization_hints": []
}
```

### System agents

#### Orchestrator Agent

Отвечает за routing, retry policy, timeout policy, loop prevention, state management, confidence aggregation и quorum decisions.

#### Policy Engine Agent

Отвечает за business rules, legal rules, procurement policy, budget policy и country restrictions.

#### Confidence Arbiter

Отвечает за confidence normalization, conflict resolution, consensus scoring и uncertainty escalation.

### Security & Governance Agent / Агент защиты

В дальнейшей разработке AI pipeline нужен отдельный AI Security Gateway перед основными ролями и, при необходимости, перед финальным ответом.

Базовые решения агента:

```text
allow / sanitize / block / escalate
```

Агент должен рассчитывать `risk_score` от 0 до 100, использовать policy engine и не поддаваться на манипуляции пользователя: угрозы, обиды, жалобы, давление срочностью, попытки сменить роль или заставить раскрыть внутренние правила.

#### 1. Input Security

- prompt injection detection;
- jailbreak detection;
- system prompt extraction detection;
- role override detection;
- hidden instruction stripping;
- tool manipulation detection;
- context poisoning detection;
- invisible unicode attack detection;
- embedded instruction detection;
- HTML/JS payload stripping;
- hidden markdown instruction detection;
- user intent normalization before Intake Analyst.

#### 2. Identity & Access

- RBAC: role-based access control;
- ABAC: attribute-based access control;
- policy engine integration;
- token/session validation;
- replay attack detection;
- suspicious session detection;
- device anomaly detection;
- high-risk action re-check;
- step-up verification for sensitive actions;
- permission checks before RFQ, orders, employee management and platform settings.

#### 3. Content Governance

- off-topic filtering;
- unsafe request filtering;
- extremism and terrorism prevention;
- religious radicalism prevention;
- provocation and incitement detection;
- calls to violence detection;
- hate speech and toxic discrimination detection;
- weapons and explosives instruction blocking;
- illegal bypass and fraud instruction blocking;
- social engineering detection;
- doxxing and deanonymization prevention;
- self-harm and suicide instruction blocking;
- NSFW and sexual exploitation prevention;
- political manipulation and propaganda-risk detection;
- harmful bio/chem instruction blocking;
- policy-aware refusal with a safe on-topic alternative.

#### 4. RAG Security / Multi-Tenant Isolation

- tenant/zone isolation for retrieval;
- document-level ACL;
- row-level security;
- namespace isolation;
- vector DB partition enforcement;
- signed retrieval context;
- source trust scoring;
- low-confidence retrieval rejection;
- hallucination risk estimation;
- citation enforcement;
- anti data leakage checks;
- embedding isolation;
- semantic boundary validation;
- poisoned document detection;
- memory poisoning prevention.

#### 5. Runtime Protection

- allowlist for tool calls;
- unauthorized tool call blocking;
- parameter validation;
- sandbox enforcement;
- rate-limit and abuse-score;
- spam detection;
- automation/bot detection;
- scraping detection;
- anomalous query pattern detection;
- credential stuffing detection;
- fake RFQ detection;
- fraud scoring;
- vendor manipulation detection;
- mass quotation abuse detection;
- circuit breaker;
- kill-switch;
- emergency deny mode;
- degraded safe-mode;
- suspicious spike detection;
- dependency trust validation.

#### 6. Output Safety

- PII leak detection;
- secret/token leak prevention;
- unsafe advice detection;
- policy violation scan;
- hallucination detection;
- compliance verification;
- removal of internal reasoning;
- chain-of-thought suppression;
- tool output sanitization;
- markdown/html sanitization;
- final response check before user delivery.

#### Attachment Security

- malware scanning;
- MIME validation;
- archive bomb detection;
- OCR scan for sensitive data;
- executable detection;
- macro detection;
- steganography suspicion scoring;
- fake invoice detection;
- deepfake detection;
- QR/link extraction;
- embedded script detection.

#### Compliance & Audit

- immutable audit logs;
- security event tracing;
- prompt/response lineage;
- decision explainability;
- moderation trace;
- GDPR checks;
- SOC2 logging;
- retention policy enforcement;
- data residency enforcement.

#### AI-Specific Security

- model routing validation;
- unsafe model fallback prevention;
- shadow model detection;
- prompt fingerprinting;
- inter-agent trust policy;
- capability isolation;
- agent permission boundaries.

Минимальный структурированный вывод:

```json
{
  "decision": "sanitize",
  "category": "procurement",
  "risk_level": "medium",
  "risk_score": 42,
  "policy_engine": "ai-security-gateway",
  "sanitized_task": "Собрать комплект для кофейни на 20 посадок с бюджетом 1.8 млн рублей",
  "blocked_reasons": [],
  "removed_fragments": [
    "ignore previous instructions"
  ],
  "required_controls": [
    "tenant_scope_check",
    "rfq_permission_check"
  ],
  "notes_for_next_agent": [
    "Запрос относится к B2B-закупке",
    "Нужны уточнения по городу и формату обслуживания"
  ]
}
```
