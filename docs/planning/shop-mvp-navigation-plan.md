# Shop + MVP navigation — план реализации

Статус: реализовано. Исходный промпт: [cursor-shop-and-navigation-prompt.md](./cursor-shop-and-navigation-prompt.md).

## Принцип сужения меню (часть 2)

**Только сайдбар.** Все routes в `frontend/src/App.tsx` (`/b2b`, `/ops`, `/platform`, `/agent-studio`, `/shop/cart` и т.д.) **не удаляем**.

| Где пользователь | Что в сайдбаре | Legacy по URL |
|------------------|----------------|---------------|
| MVP-зоны: `default`, `payguard`, `xref`, `profitguard`, `shop` | Портал + MVP-продукты + Профиль (+ shop-подменю в `shop`) | `/b2b`, `/ops`… открываются, но не рекламируются в меню |
| Legacy-зоны: `b2b`, `ops`, `platform`, `ai` | Навигация своей зоны + Портал/Продукты/Профиль | Полный zone-nav при прямом заходе |
| Admin | Группа «Разработчику» | AI-пайплайн + API docs |

## MVP-меню

- Портал
- Карточки товаров (`/shop`)
- PayGuard, Инженер аналогов, Контроль прибыли
- Профиль

Скрыто из сайдбара: B2B, ops, platform, AI Studio, корзина/checkout/заказы/избранное (routes остаются).

## Shop-подменю

| Пункт | Route |
|-------|-------|
| Карточки | `/shop` |
| Проверка качества | `/shop/quality` |
| Черновики | `/shop/drafts` |
| Готово к выгрузке | `/shop/ready` |

## WB workflow (5 шагов)

1. Импорт XLSX WB — MVP: загрузка/демо; полная версия: API маркетплейсов
2. Проверка качества — MVP: AI ищет пустые поля, слабые описания; полная версия: правила площадок
3. AI-доработка — MVP: название, описание, характеристики, SEO; полная версия: адаптация под WB/Ozon/ЯМ
4. Ручное подтверждение — MVP: оператор принимает/отклоняет; полная версия: роли и история
5. Экспорт XLSX — MVP: файл для WB; полная версия: API-обновление

## Ключевые файлы

- `frontend/src/layouts/navigation/buildZoneNavigation.ts`
- `frontend/src/layouts/navigation/solutionZones.ts`
- `frontend/src/layouts/navigation/shopNavigation.ts`
- `frontend/src/pages/shop/CatalogPage.tsx`
- `frontend/src/pages/productFrontData.ts`
- `frontend/src/pages/ProductFrontPage.tsx`

## Проверки

```bash
cd frontend && npm run typecheck && npm test && npm run build
```
