import type { NavGroup } from './types';

export const SHOP_NAVIGATION: NavGroup[] = [
  {
    title: 'Карточки товаров',
    items: [
      { to: '/shop', label: 'Карточки', icon: '📋' },
      { to: '/shop/quality', label: 'Проверка качества', icon: '✓' },
      { to: '/shop/drafts', label: 'Черновики', icon: '📝' },
      { to: '/shop/ready', label: 'Готово к выгрузке', icon: '📤' },
    ],
  },
];
