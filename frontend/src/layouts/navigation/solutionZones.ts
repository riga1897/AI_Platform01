import type { UiZone } from '../zoneTheme';
import type { NavGroup } from './types';

export type SolutionZoneId = Extract<UiZone, 'payguard' | 'xref' | 'profitguard' | 'shop'>;

export const SOLUTION_ZONES: ReadonlyArray<{
  id: SolutionZoneId;
  label: string;
  path: string;
  icon: string;
}> = [
  { id: 'payguard', label: 'Контроль закупочных рисков', path: '/payguard', icon: 'PG' },
  { id: 'xref', label: 'Инженер аналогов', path: '/cross-reference', icon: 'IA' },
  { id: 'profitguard', label: 'Контроль прибыли', path: '/profitguard', icon: 'KP' },
  { id: 'shop', label: 'Карточки товаров', path: '/shop', icon: 'KT' },
] as const;

/** @deprecated Use MVP_PRODUCTS_NAVIGATION_GROUP */
export const SOLUTIONS_NAVIGATION_GROUP: NavGroup = {
  title: 'Решения',
  items: SOLUTION_ZONES.map((zone) => ({ to: zone.path, label: zone.label, icon: zone.icon })),
};

export const MVP_PRODUCTS_NAVIGATION_GROUP: NavGroup = {
  title: 'Продукты',
  items: SOLUTION_ZONES.map((zone) => ({ to: zone.path, label: zone.label, icon: zone.icon })),
};

export const PORTAL_NAVIGATION_GROUP: NavGroup = {
  title: 'Обзор',
  items: [{ to: '/', label: 'Портал', icon: 'P' }],
};
