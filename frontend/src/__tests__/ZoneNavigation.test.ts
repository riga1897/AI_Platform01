import { describe, expect, it } from 'vitest';
import { buildNavGroups } from '../layouts/navHelpers';

const EMPLOYEE = { is_staff: true, account_type: 'EMPLOYEE' as const };

function labelsForZone(zone: 'shop' | 'b2b' | 'ops' | 'platform' | 'ai' | 'payguard') {
  return buildNavGroups(EMPLOYEE, true, zone)
    .flatMap((g) => g.items)
    .map((i: { label: string }) => i.label);
}

function titlesForZone(zone: 'shop' | 'b2b' | 'ops' | 'platform' | 'ai' | 'payguard') {
  return buildNavGroups(EMPLOYEE, true, zone).map((g) => g.title);
}

describe('zone-aware navigation', () => {
  it('shows product cards shell links in shop zone', () => {
    const labels = labelsForZone('shop');
    const titles = titlesForZone('shop');
    expect(labels).toContain('Карточки товаров');
    expect(labels).toContain('Контроль закупочных рисков');
    expect(labels).toContain('Инженер аналогов');
    expect(labels).toContain('Контроль прибыли');
    expect(labels.indexOf('Карточки товаров')).toBeGreaterThan(labels.indexOf('Контроль прибыли'));
    expect(titles).toContain('Продукты');
    expect(titles).not.toContain('Карточки товаров');
    expect(labels).not.toContain('Карточки');
    expect(labels).not.toContain('Проверка качества');
    expect(labels).not.toContain('Черновики');
    expect(labels).not.toContain('Готово к выгрузке');
    expect(labels).not.toContain('Корзина');
    expect(labels).not.toContain('Каталог');
    expect(titles).not.toContain('Магазин');
    expect(titles).not.toContain('Операционная панель');
    expect(titles).not.toContain('B2B-портал');
  });

  it('shows MVP products in payguard zone without legacy zones', () => {
    const labels = labelsForZone('payguard');
    const titles = titlesForZone('payguard');
    expect(labels).toContain('Контроль закупочных рисков');
    expect(labels.indexOf('Карточки товаров')).toBeGreaterThan(labels.indexOf('Контроль прибыли'));
    expect(labels).not.toContain('AI Studio');
    expect(titles).not.toContain('B2B-портал');
    expect(titles).not.toContain('Операционная панель');
  });

  it('shows only b2b links in b2b zone', () => {
    const labels = labelsForZone('b2b');
    const titles = titlesForZone('b2b');
    expect(labels).toContain('Заявки на поставку');
    expect(labels).toContain('Карточки товаров');
    expect(titles).toContain('B2B-портал');
    expect(titles).not.toContain('Операционная панель');
  });

  it('shows ops-specific links in ops zone', () => {
    const labels = labelsForZone('ops');
    const titles = titlesForZone('ops');
    expect(titles).toContain('Операционная панель');
    expect(labels).toContain('Панель управления');
    expect(labels).not.toContain('AI Studio');
  });

  it('shows platform-specific links in platform zone when enabled via zone', () => {
    const titles = titlesForZone('platform');
    expect(titles).toContain('Управление платформой');
    expect(titles).not.toContain('Магазин');
  });

  it('keeps AI links out of shop/payguard sidebar', () => {
    expect(labelsForZone('shop')).not.toContain('AI Studio');
    expect(labelsForZone('payguard')).not.toContain('AI Studio');
  });
});
