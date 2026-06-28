import { describe, it, expect } from 'vitest';
import {
  pathnameToContext,
  getChatPresentation,
  type AIChatContext,
} from '../components/aiChatContext';

describe('pathnameToContext', () => {
  const cases: Array<[string, AIChatContext]> = [
    ['/payguard', 'payguard'],
    ['/payguard/audit', 'payguard'],
    ['/cross-reference', 'xref'],
    ['/cross-reference/cases', 'xref'],
    ['/profitguard', 'profitguard'],
    ['/profitguard/action-pack', 'profitguard'],
    ['/shop', 'shop'],
    ['/shop/products/1', 'shop'],
    ['/cart', 'shop'],
    ['/checkout', 'shop'],
    ['/orders', 'shop'],
    ['/order-success/42', 'shop'],
    ['/wishlist', 'wishlist'],
    ['/supplier-catalog', 'b2b'],
    ['/b2b', 'b2b'],
    ['/b2b/catalog', 'b2b'],
    ['/rfq', 'rfq'],
    ['/ops/dashboard', 'dashboard'],
    ['/org-employees', 'org'],
    ['/franchise', 'franchise'],
    ['/dashboard', 'dashboard'],
    ['/components', 'general'],
    ['/', 'general'],
    ['', 'general'],
  ];
  it.each(cases)('maps %s -> %s', (path, ctx) => {
    expect(pathnameToContext(path)).toBe(ctx);
  });
});

describe('getChatPresentation', () => {
  it('returns Russian section-aware presentation for product fronts', () => {
    const payguard = getChatPresentation('payguard');
    expect(payguard.title).toContain('PayGuard');
    expect(payguard.greeting).toContain('закупочное');
    expect(payguard.scope).toContain('текущего раздела');

    const xref = getChatPresentation('xref');
    expect(xref.title).toContain('инженера аналогов');
    expect(xref.placeholder).toContain('datasheet');

    const profitguard = getChatPresentation('profitguard');
    expect(profitguard.title).toContain('ProfitGuard');
    expect(profitguard.greeting).toContain('маржи');
  });

  it('general assistant stays section-oriented', () => {
    const general = getChatPresentation('general');
    expect(general.title).toBe('AI-ассистент');
    expect(general.greeting).toContain('текущим разделом');
    expect(general.greeting).not.toContain('backend');
  });

  it('provides distinct titles per context', () => {
    const ctxs: AIChatContext[] = [
      'shop',
      'wishlist',
      'b2b',
      'rfq',
      'org',
      'franchise',
      'dashboard',
      'payguard',
      'xref',
      'profitguard',
      'general',
    ];
    const titles = new Set(ctxs.map(c => getChatPresentation(c).title));
    expect(titles.size).toBe(ctxs.length);
  });

  it('uses business-scenario placeholder for shop context', () => {
    const shop = getChatPresentation('shop');
    expect(shop.placeholder.toLowerCase()).toMatch(/кофейн|dark kitchen|салон/i);
  });
});
