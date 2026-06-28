# FRONTEND_ROUTES

> Техническая карта маршрутов. Главный MVP-слой сейчас: `/`, `/payguard`, `/cross-reference`, `/profitguard`, `/shop`. Старые зоны `/b2b`, `/ops`, `/platform` и часть прежних `/shop/*` маршрутов сохранены как legacy/demo-модули и не являются основным первым слоем продукта.

Один frontend engine (`React + Vite`), один auth, один API client, один backend (`Django/DRF`). В текущей MVP-навигации продуктовый слой организован как 4 витрины:

1. `PayGuard` (`/payguard`)
2. `Инженер аналогов` (`/cross-reference`)
3. `ProfitGuard` (`/profitguard`)
4. `Карточки товаров` (`/shop`)

Legacy/demo route groups сохранены для совместимости и внутренних сценариев:

- `/b2b/*`
- `/ops/*`
- `/platform/*`
- прежние покупательские `/shop/*` маршруты: корзина, checkout, заказы, wishlist, карточка товара.

Shared cross-zone AI-инструменты вынесены отдельно:
- `/agent-studio`
- `/agent-history`
- `/knowledge`

Legacy маршруты сохранены через redirects для обратной совместимости deep links.

## Product positioning

- `/payguard`, `/cross-reference`, `/profitguard`, `/shop` — главные продуктовые витрины MVP.
- `/shop` сейчас означает `Карточки товаров`: подготовку карточек маркетплейса, а не B2C-магазин.
- `/b2b`, `/ops`, `/platform` — legacy/demo зоны, сохраненные в routes, но скрытые из основной MVP-навигации.
- AI — shared execution layer, который остается платформенной опцией и не подается как отдельный продукт для обычного заказчика.

---

## Routing Architecture

- `frontend/src/App.tsx`:
  - canonical MVP routes: `/`, `/payguard`, `/cross-reference`, `/profitguard`, `/shop`
  - legacy/demo route groups: `/b2b`, `/ops`, `/platform`, прежние `/shop/*`
  - shared AI routes: `/agent-studio`, `/agent-history`, `/knowledge`
  - legacy aliases: `<Navigate replace />` и `RedirectWithParams`
- `frontend/src/layouts/ZoneLayouts.tsx`:
  - thin wrappers: `ShopLayout`, `B2BLayout`, `OpsLayout`, `PlatformLayout`, `SharedAiLayout`, `SharedLayout`
  - все используют общий `AppLayout` с `zone` metadata
- `frontend/src/layouts/AppLayout.tsx`:
  - единый shell + `buildNavGroups(user, ragEnabled, zone)`
- `frontend/src/layouts/navHelpers.ts`:
  - зональная навигация + shared секции `AI-инструменты` и `Общее`
- `frontend/src/layouts/zoneTheme.ts`:
  - маппинг path → zone (`payguard|xref|profitguard|shop|b2b|ops|platform|ai|default`)
  - zone meta/tokens для навигации/hero

---

## Canonical Routes

## 1) Карточки товаров (`/shop`)

- `/shop` → `CatalogPage`

UX: кабинет подготовки карточек маркетплейса. Основная демо-логика: исходные XLSX-данные, результат проверки, пакет действий, статусы карточек.

Legacy-подмаршруты прежнего магазина сохранены для обратной совместимости:

- `/shop/products/:id` → `ProductDetailPage`
- `/shop/cart` → `CartPage`
- `/shop/checkout` → `CheckoutPage`
- `/shop/orders` → `MyOrdersPage`
- `/shop/wishlist` → `WishlistPage`
- `/shop/order-success/:id` → `OrderSuccessPage`

UX legacy-подмаршрутов: прежняя storefront-витрина, корзина, checkout, заказы клиента, wishlist.

## 2) B2B-портал (`/b2b`)

- `/b2b` → `B2BDashboardPage`
- `/b2b/catalog` → `SupplierCatalogPage`
- `/b2b/catalog/:id` → `SupplierProductDetailPage`
- `/b2b/rfq` → `RFQPage`
- `/b2b/organization` → `B2BDashboardPage` (organization overview)
- `/b2b/employees` → `OrgEmployeesPage`
- `/b2b/clients` → `B2BClientsPage` (через `EmployeeRoute`)

UX: корпоративные закупки и работа с B2B-клиентами.

## 3) Операционная панель (`/ops`)

- `/ops` → redirect на `/ops/dashboard`
- `/ops/dashboard` → `Dashboard`
- `/ops/network` → `NetworkPage`
- `/ops/franchise` → `FranchiseDashboardPage`
- `/ops/products` → `EmployeeProductsPage` (через `EmployeeRoute`)
- `/ops/orders` → `EmployeeOrdersPage` (через `EmployeeRoute`)
- `/ops/inventory` → `EmployeeInventoryPage` (через `EmployeeRoute`)
- `/ops/returns` → `EmployeeReturnsPage` (через `EmployeeRoute`)
- `/ops/demand` → `DemandSignalsPage` (через `EmployeeRoute`)
- `/ops/marketplaces` → `MarketplacesPage` (через `EmployeeRoute`)

UX: operations console (KPI, сеть, склад, заказы, спрос, маркетплейсы).

## 4) Управление платформой / SaaS (`/platform`)

- `/platform` → `PlatformHomePage`
- `/platform/tenants` → `PlatformTenantsPage`
- `/platform/modules` → `PlatformModulesPage`
- `/platform/billing` → `PlatformBillingPage`
- `/platform/branding` → `PlatformBrandingPage`
- `/platform/usage` → `PlatformUsagePage`

UX: platform management (tenants, modules, billing, branding, usage).

## Shared AI Routes (cross-zone)

- `/agent-studio` → `AgentPage`
- `/agent-history` → `AgentHistoryPage`
- `/knowledge` → `KnowledgeBasePage`

---

## Navigation Hierarchy (zone-aware)

`AppLayout` показывает разные основные секции в зависимости от активной зоны:

- **Зональный блок** (только контекст текущей зоны):
  - `payguard` → PayGuard
  - `xref` → Инженер аналогов
  - `profitguard` → Контроль прибыли
  - `shop` → Карточки товаров
  - `b2b` → B2B-портал
  - `ops` → Операционная панель
  - `platform` → Управление платформой
- **AI-инструменты**: только в `ops`/`platform`/`ai` shell
- **Общее**: `/profile` (+ admin extras на внутренних зонах)

Это убирает восприятие «одного общего dashboard sidebar» и даёт ощущение 4 отдельных MVP-витрин на едином engine.

---

## Legacy Redirect Aliases

| Old route | New canonical route | Zone | Notes |
|---|---|---|---|
| `/cart` | `/shop/cart` | shop | static redirect |
| `/checkout` | `/shop/checkout` | shop | static redirect |
| `/orders` | `/shop/orders` | shop | static redirect |
| `/wishlist` | `/shop/wishlist` | shop | static redirect |
| `/products` | `/shop` | shop | static redirect |
| `/product/:id` | `/shop/products/:id` | shop | param-preserving redirect |
| `/order-success/:id` | `/shop/order-success/:id` | shop | param-preserving redirect |
| `/rfq` | `/b2b/rfq` | b2b | static redirect |
| `/org-employees` | `/b2b/employees` | b2b | static redirect |
| `/b2b-clients` | `/b2b/clients` | b2b | static redirect |
| `/supplier-catalog` | `/b2b/catalog` | b2b | static redirect |
| `/supplier-catalog/:id` | `/b2b/catalog/:id` | b2b | param-preserving redirect |
| `/organization` | `/b2b/organization` | b2b | static redirect |
| `/dashboard` | `/ops/dashboard` | ops | static redirect |
| `/network` | `/ops/network` | ops | static redirect |
| `/franchise` | `/ops/franchise` | ops | static redirect |
| `/employee/products` | `/ops/products` | ops | static redirect |
| `/employee/orders` | `/ops/orders` | ops | static redirect |
| `/employee/inventory` | `/ops/inventory` | ops | static redirect |
| `/employee/returns` | `/ops/returns` | ops | static redirect |
| `/admin/demand` | `/ops/demand` | ops | static redirect |
| `/marketplaces` | `/ops/marketplaces` | ops | static redirect |
| `/agent` | `/agent-studio` | ai | compatibility alias |

---

## Route Quality Notes

- Dead/unreachable canonical routes: не обнаружены.
- Placeholder routes: нет явных пустых route-targets; используются реальные page components.
- Backward compatibility: сохранена через alias redirects.

---

## AI-assisted procurement example

Канонический пример UX:

`Нужен комплект для открытия кофейни`

Платформа использует AI как execution layer:

1. Понимает intent закупки.
2. Запускает pipeline анализа поставщиков/наличия/рисков.
3. Использует knowledge + catalog + demand signals.
4. Формирует рекомендованный комплект.
5. Готовит сравнение поставщиков и следующий шаг (например, RFQ).

Этот сценарий зафиксирован:

- в ранних архитектурных материалах как целевой сценарий платформы;
- в routing-документации как historical/core narrative, но не как текущая публичная подача MVP-витрины.

---

## Test Coverage

`frontend/src/__tests__/AppRouteCanonicals.test.tsx` покрывает:

- canonical routing:
  - `/shop`, `/shop/cart`
  - `/b2b`, `/b2b/catalog`
  - `/ops/dashboard`
  - `/platform`, `/platform/tenants`
- alias redirects:
  - `/cart`, `/checkout`, `/orders`, `/wishlist`
  - `/rfq`, `/supplier-catalog`
  - `/dashboard`, `/employee/products`, `/marketplaces`
  - dynamic: `/product/:id`, `/supplier-catalog/:id`

`frontend/src/__tests__/AppLayoutAdminNav.test.tsx` покрывает:

- zonal nav generation (`buildNavGroups`)
- admin-only items in `Общее`
- immutability/idempotent behavior nav builder.
