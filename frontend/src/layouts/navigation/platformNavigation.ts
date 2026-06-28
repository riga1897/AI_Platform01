import type { NavGroup } from './types';

export const PLATFORM_NAVIGATION: NavGroup[] = [
  {
    title: 'Управление платформой',
    items: [
      { to: '/platform', label: 'SaaS-консоль', icon: '⚙️' },
      { to: '/platform/tenants', label: 'Клиенты платформы', icon: '🏢' },
      { to: '/platform/modules', label: 'Модули и тарифы', icon: '🧩' },
      { to: '/platform/billing', label: 'Оплата и тарифы', icon: '💳' },
      { to: '/platform/branding', label: 'Брендирование', icon: '🎨' },
      { to: '/platform/usage', label: 'Использование', icon: '📡' },
    ],
  },
];
