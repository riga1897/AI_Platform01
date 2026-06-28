/**
 * Визуальная зона UI: один движок React, несколько продающих сценариев.
 */

import type { CSSProperties } from 'react';

export type UiZone = 'payguard' | 'xref' | 'profitguard' | 'shop' | 'b2b' | 'ops' | 'platform' | 'ai' | 'default';

export type ZoneMeta = {
  label: string;
  shortLabel: string;
  description: string;
};

export function zoneMeta(zone: UiZone): ZoneMeta {
  switch (zone) {
    case 'payguard':
      return {
        label: 'PayGuard',
        shortLabel: 'PayGuard',
        description: 'Превентивный контроль закупочных цен и риск-статусов документов.',
      };
    case 'xref':
      return {
        label: 'Инженер аналогов',
        shortLabel: 'Аналоги',
        description: 'Подбор аналогов, datasheet proof и черновики КП для технических B2B-продаж.',
      };
    case 'profitguard':
      return {
        label: 'ProfitGuard: контроль прибыли',
        shortLabel: 'Контроль прибыли',
        description: 'Контроль чистой прибыли fashion-ритейла: скидки, промо, возвраты, лояльность.',
      };
    case 'shop':
      return {
        label: 'Карточки товаров',
        shortLabel: 'Карточки',
        description: 'Кабинет карточек маркетплейса: импорт XLSX WB, проверка качества, доработка и экспорт.',
      };
    case 'b2b':
      return {
        label: 'B2B-портал',
        shortLabel: 'B2B',
        description: 'Корпоративный портал закупок: каталог, RFQ, организация, сотрудники, клиенты.',
      };
    case 'ops':
      return {
        label: 'Операционная панель',
        shortLabel: 'Панель',
        description: 'Operational console: dashboard, сеть, франшиза, складские и аналитические потоки.',
      };
    case 'platform':
      return {
        label: 'Управление платформой',
        shortLabel: 'Платформа',
        description: 'SaaS management: tenants, modules, billing, branding, usage.',
      };
    case 'ai':
      return {
        label: 'AI-инструменты',
        shortLabel: 'AI',
        description: 'Кросс-зональные AI-инструменты: studio и history.',
      };
    default:
      return {
        label: 'Retail Platform',
        shortLabel: 'Core',
        description: 'Платформа прикладных решений для российского рынка.',
      };
  }
}

export function detectUiZone(pathname: string): UiZone {
  const p = pathname.split('?')[0] || '/';
  if (p === '/' || p.startsWith('/login') || p.startsWith('/profile') || p.startsWith('/components')) {
    return 'default';
  }
  if (p.startsWith('/payguard')) return 'payguard';
  if (p.startsWith('/cross-reference')) return 'xref';
  if (p.startsWith('/profitguard')) return 'profitguard';
  if (p.startsWith('/agent-studio') || p.startsWith('/agent-history')) {
    return 'ai';
  }
  if (p.startsWith('/platform')) return 'platform';
  if (
    p.startsWith('/shop') ||
    p === '/cart' ||
    p === '/checkout' ||
    p === '/orders' ||
    p.startsWith('/order-success') ||
    p === '/wishlist' ||
    p === '/products' ||
    p.startsWith('/product/') ||
    p.startsWith('/shop/wishlist')
  ) {
    return 'shop';
  }
  if (
    p.startsWith('/b2b') ||
    p.startsWith('/rfq') ||
    p.startsWith('/supplier-catalog') ||
    p.startsWith('/org-employees') ||
    p.startsWith('/b2b-clients') ||
    p.startsWith('/organization')
  ) {
    return 'b2b';
  }
  if (
    p.startsWith('/employee') ||
    p.startsWith('/marketplaces') ||
    p.startsWith('/admin/demand') ||
    p === '/dashboard' ||
    p.startsWith('/network') ||
    p.startsWith('/franchise') ||
    p.startsWith('/ops') ||
    p.startsWith('/analytics')
  ) {
    return 'ops';
  }
  return 'default';
}

/** Полный набор цветов навигации и акцентов под зону (sidebar + типографика). */
export type ZoneNavTokens = {
  sidebarBg: string;
  sidebarBorder: string;
  accent: string;
  headerSubtitle: string;
  logoTextColor: string;
  navGroupColor: string;
  navLinkColor: string;
  navLinkActiveBg: string;
  navLinkActiveColor: string;
  sidebarFooterTitleColor: string;
  sidebarFooterSubColor: string;
  logoDividerColor: string;
  sidebarFooterDividerColor: string;
};

export function zoneNavTokens(zone: UiZone): ZoneNavTokens {
  switch (zone) {
    case 'payguard':
      return {
        sidebarBg: 'linear-gradient(180deg, #faf9f7 0%, #e8e3dc 100%)',
        sidebarBorder: '#c9beb2',
        accent: '#71665d',
        headerSubtitle: 'Превентивный контроль закупочных отклонений',
        logoTextColor: '#50473f',
        navGroupColor: '#71665d',
        navLinkColor: '#4b5563',
        navLinkActiveBg: 'rgba(113, 102, 93, 0.13)',
        navLinkActiveColor: '#50473f',
        sidebarFooterTitleColor: '#71665d',
        sidebarFooterSubColor: '#6b7280',
        logoDividerColor: 'rgba(113, 102, 93, 0.16)',
        sidebarFooterDividerColor: 'rgba(113, 102, 93, 0.14)',
      };
    case 'xref':
      return {
        sidebarBg: 'linear-gradient(180deg, #f8faf8 0%, #e2f0df 100%)',
        sidebarBorder: '#b9d7b3',
        accent: '#4d7c5b',
        headerSubtitle: 'Поиск технических аналогов и КП',
        logoTextColor: '#365941',
        navGroupColor: '#4d7c5b',
        navLinkColor: '#334155',
        navLinkActiveBg: 'rgba(77, 124, 91, 0.12)',
        navLinkActiveColor: '#365941',
        sidebarFooterTitleColor: '#4d7c5b',
        sidebarFooterSubColor: '#64748b',
        logoDividerColor: 'rgba(77, 124, 91, 0.16)',
        sidebarFooterDividerColor: 'rgba(77, 124, 91, 0.14)',
      };
    case 'profitguard':
      return {
        sidebarBg: 'linear-gradient(180deg, #f7f8fb 0%, #dfe5ef 100%)',
        sidebarBorder: '#b9c4d4',
        accent: '#596b8f',
        headerSubtitle: 'Контроль чистой прибыли fashion retail',
        logoTextColor: '#344258',
        navGroupColor: '#596b8f',
        navLinkColor: '#3f4a5f',
        navLinkActiveBg: 'rgba(89, 107, 143, 0.13)',
        navLinkActiveColor: '#29354b',
        sidebarFooterTitleColor: '#596b8f',
        sidebarFooterSubColor: '#64748b',
        logoDividerColor: 'rgba(89, 107, 143, 0.16)',
        sidebarFooterDividerColor: 'rgba(89, 107, 143, 0.14)',
      };
    case 'shop':
      return {
        sidebarBg: 'linear-gradient(180deg, #f8fbfc 0%, #dceef5 100%)',
        sidebarBorder: '#b8d7e5',
        accent: '#3f7ea6',
        headerSubtitle: 'Карточки товаров · WB XLSX',
        logoTextColor: '#2c5875',
        navGroupColor: '#3f7ea6',
        navLinkColor: '#334155',
        navLinkActiveBg: 'rgba(63, 126, 166, 0.12)',
        navLinkActiveColor: '#2c5875',
        sidebarFooterTitleColor: '#475569',
        sidebarFooterSubColor: '#64748b',
        logoDividerColor: 'rgba(63, 126, 166, 0.16)',
        sidebarFooterDividerColor: 'rgba(63, 126, 166, 0.14)',
      };
    case 'b2b':
      return {
        sidebarBg: 'linear-gradient(180deg, #f8fafc 0%, #f1f5f9 100%)',
        sidebarBorder: '#94a3b8',
        accent: '#0f172a',
        headerSubtitle: 'B2B-портал · закупки и заявки',
        logoTextColor: '#0f172a',
        navGroupColor: '#64748b',
        navLinkColor: '#475569',
        navLinkActiveBg: 'rgba(15, 23, 42, 0.08)',
        navLinkActiveColor: '#0f172a',
        sidebarFooterTitleColor: '#64748b',
        sidebarFooterSubColor: '#94a3b8',
        logoDividerColor: '#e2e8f0',
        sidebarFooterDividerColor: '#e2e8f0',
      };
    case 'ops':
      return {
        sidebarBg: '#0f172a',
        sidebarBorder: '#1e293b',
        accent: '#38bdf8',
        headerSubtitle: 'Операционная панель · сеть и KPI',
        logoTextColor: '#f1f5f9',
        navGroupColor: '#94a3b8',
        navLinkColor: '#94a3b8',
        navLinkActiveBg: 'rgba(56, 189, 248, 0.22)',
        navLinkActiveColor: '#e0f2fe',
        sidebarFooterTitleColor: '#64748b',
        sidebarFooterSubColor: '#475569',
        logoDividerColor: 'rgba(255,255,255,0.08)',
        sidebarFooterDividerColor: 'rgba(255,255,255,0.06)',
      };
    case 'platform':
      return {
        sidebarBg: 'linear-gradient(180deg, #faf5ff 0%, #f3e8ff 100%)',
        sidebarBorder: '#c4b5fd',
        accent: '#7c3aed',
        headerSubtitle: 'Управление платформой · SaaS / White Label (демо)',
        logoTextColor: '#5b21b6',
        navGroupColor: '#7c3aed',
        navLinkColor: '#5b21b6',
        navLinkActiveBg: 'rgba(124, 58, 237, 0.12)',
        navLinkActiveColor: '#4c1d95',
        sidebarFooterTitleColor: '#6d28d9',
        sidebarFooterSubColor: '#7c3aed',
        logoDividerColor: 'rgba(124, 58, 237, 0.2)',
        sidebarFooterDividerColor: 'rgba(124, 58, 237, 0.15)',
      };
    case 'ai':
      return {
        sidebarBg: 'linear-gradient(180deg, #eef2ff 0%, #e0e7ff 100%)',
        sidebarBorder: '#a5b4fc',
        accent: '#4338ca',
        headerSubtitle: 'AI-инструменты · cross-zone',
        logoTextColor: '#312e81',
        navGroupColor: '#4338ca',
        navLinkColor: '#3730a3',
        navLinkActiveBg: 'rgba(67, 56, 202, 0.12)',
        navLinkActiveColor: '#312e81',
        sidebarFooterTitleColor: '#4f46e5',
        sidebarFooterSubColor: '#6366f1',
        logoDividerColor: 'rgba(67, 56, 202, 0.2)',
        sidebarFooterDividerColor: 'rgba(67, 56, 202, 0.15)',
      };
    default:
      return {
        sidebarBg: '#1e293b',
        sidebarBorder: '#334155',
        accent: '#2563eb',
        headerSubtitle: 'Retail-платформа',
        logoTextColor: '#f1f5f9',
        navGroupColor: '#64748b',
        navLinkColor: '#94a3b8',
        navLinkActiveBg: 'rgba(37, 99, 235, 0.25)',
        navLinkActiveColor: '#93c5fd',
        sidebarFooterTitleColor: '#64748b',
        sidebarFooterSubColor: '#475569',
        logoDividerColor: 'rgba(255,255,255,0.08)',
        sidebarFooterDividerColor: 'rgba(255,255,255,0.06)',
      };
  }
}

export type ZoneHeroTokens = {
  background: string;
  border: string;
  eyebrowColor: string;
  titleColor: string;
  subtitleColor: string;
  shadow: string;
};

export function zoneHeroTokens(zone: UiZone): ZoneHeroTokens {
  switch (zone) {
    case 'payguard':
      return {
        background: 'linear-gradient(135deg, #f6f3ef 0%, #ffffff 52%, #f8fafc 100%)',
        border: '1px solid #d7cdc2',
        eyebrowColor: '#71665d',
        titleColor: '#1f2937',
        subtitleColor: '#334155',
        shadow: '0 12px 36px rgba(113, 102, 93, 0.08)',
      };
    case 'xref':
      return {
        background: 'linear-gradient(135deg, #f3faf2 0%, #ffffff 52%, #f8fafc 100%)',
        border: '1px solid #cfe6c8',
        eyebrowColor: '#4d7c5b',
        titleColor: '#1f2937',
        subtitleColor: '#334155',
        shadow: '0 12px 36px rgba(77, 124, 91, 0.08)',
      };
    case 'profitguard':
      return {
        background: 'linear-gradient(135deg, #f4f6fb 0%, #ffffff 50%, #f8fafc 100%)',
        border: '1px solid #cbd4e3',
        eyebrowColor: '#596b8f',
        titleColor: '#1f2937',
        subtitleColor: '#374151',
        shadow: '0 12px 36px rgba(89, 107, 143, 0.08)',
      };
    case 'shop':
      return {
        background: 'linear-gradient(135deg, #edf7fb 0%, #f8fafc 48%, #ffffff 100%)',
        border: '1px solid #c7dfec',
        eyebrowColor: '#3f7ea6',
        titleColor: '#0f172a',
        subtitleColor: '#334155',
        shadow: '0 12px 36px rgba(63, 126, 166, 0.08)',
      };
    case 'b2b':
      return {
        background: 'linear-gradient(135deg, #f8fafc 0%, #e2e8f0 40%, #ffffff 100%)',
        border: '1px solid #cbd5e1',
        eyebrowColor: '#475569',
        titleColor: '#0f172a',
        subtitleColor: '#475569',
        shadow: '0 12px 36px rgba(15, 23, 42, 0.06)',
      };
    case 'ops':
      return {
        background: 'linear-gradient(135deg, #0f172a 0%, #1e293b 55%, #0b1220 100%)',
        border: '1px solid #334155',
        eyebrowColor: '#38bdf8',
        titleColor: '#f8fafc',
        subtitleColor: '#94a3b8',
        shadow: '0 16px 48px rgba(0, 0, 0, 0.35)',
      };
    case 'platform':
      return {
        background: 'linear-gradient(135deg, #faf5ff 0%, #ede9fe 45%, #ffffff 100%)',
        border: '1px solid #c4b5fd',
        eyebrowColor: '#6d28d9',
        titleColor: '#3b0764',
        subtitleColor: '#5b21b6',
        shadow: '0 12px 40px rgba(124, 58, 237, 0.12)',
      };
    case 'ai':
      return {
        background: 'linear-gradient(135deg, #eef2ff 0%, #e0e7ff 45%, #ffffff 100%)',
        border: '1px solid #a5b4fc',
        eyebrowColor: '#4338ca',
        titleColor: '#312e81',
        subtitleColor: '#4338ca',
        shadow: '0 12px 40px rgba(67, 56, 202, 0.12)',
      };
    default:
      return {
        background: 'linear-gradient(135deg, #f8fafc 0%, #ffffff 100%)',
        border: '1px solid #e2e8f0',
        eyebrowColor: '#64748b',
        titleColor: '#1e293b',
        subtitleColor: '#475569',
        shadow: '0 8px 24px rgba(0,0,0,0.06)',
      };
  }
}

export function zoneHeroShellStyle(zone: UiZone): CSSProperties {
  const h = zoneHeroTokens(zone);
  return {
    borderRadius: 16,
    padding: '22px 26px',
    marginBottom: 22,
    background: h.background,
    border: h.border,
    boxShadow: h.shadow,
  };
}
