import type { NavGroup } from './types';

export const OPS_NAVIGATION: NavGroup[] = [
  {
    title: 'Операционная панель',
    items: [
      { to: '/ops/dashboard', label: 'Панель управления', icon: '📊' },
      { to: '/ops/network', label: 'Торговая сеть', icon: '🌐' },
      { to: '/ops/franchise', label: 'Франшиза', icon: '🏬' },
      { to: '/ops/orders', label: 'Заказы', icon: '📋' },
      { to: '/ops/products', label: 'Товары', icon: '📦' },
      { to: '/ops/inventory', label: 'Склад', icon: '🏷️' },
      { to: '/ops/returns', label: 'Возвраты', icon: '↩️' },
      { to: '/ops/demand', label: 'Прогноз спроса', icon: '📈' },
      { to: '/ops/marketplaces', label: 'Маркетплейсы', icon: '🛍️' },
    ],
  },
];
