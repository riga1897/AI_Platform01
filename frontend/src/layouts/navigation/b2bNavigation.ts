import type { NavGroup } from './types';

export const B2B_NAVIGATION: NavGroup[] = [
  {
    title: 'B2B-портал',
    items: [
      { to: '/b2b', label: 'Кабинет B2B', icon: '🏢' },
      { to: '/b2b/catalog', label: 'Каталог поставщиков', icon: '📦' },
      { to: '/b2b/rfq', label: 'Заявки на поставку', icon: '📝' },
      { to: '/b2b/organization', label: 'Организация', icon: '🏛️' },
      { to: '/b2b/employees', label: 'Сотрудники организации', icon: '👥' },
      { to: '/b2b/clients', label: 'B2B-клиенты', icon: '💼' },
    ],
  },
];
