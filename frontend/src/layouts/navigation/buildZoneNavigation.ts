import { featureFlags } from '../../config/featureFlags';
import type { UiZone } from '../zoneTheme';
import { B2B_NAVIGATION } from './b2bNavigation';
import { OPS_NAVIGATION } from './opsNavigation';
import { PLATFORM_NAVIGATION } from './platformNavigation';
import { SHARED_ACCOUNT_NAVIGATION, SHARED_AI_NAVIGATION } from './sharedNavigation';
import { MVP_PRODUCTS_NAVIGATION_GROUP, PORTAL_NAVIGATION_GROUP } from './solutionZones';
import type { AnyNavItem, NavGroupAny } from './types';

type UserLike = { is_admin?: boolean; is_staff?: boolean; account_type?: string | null } | null;

export function isMvpZone(zone: UiZone): boolean {
  return (
    zone === 'default' ||
    zone === 'payguard' ||
    zone === 'xref' ||
    zone === 'profitguard' ||
    zone === 'shop'
  );
}

function isUserAdmin(user: UserLike): boolean {
  if (!user) return false;
  if (user.is_admin === true) return true;
  if (user.is_staff === true) return true;
  return user.account_type === 'ADMIN';
}

function isUserAdminOrEmployee(user: UserLike): boolean {
  if (isUserAdmin(user)) return true;
  return user?.account_type === 'EMPLOYEE';
}

function cloneGroups(groups: { title: string; items: AnyNavItem[] }[]): NavGroupAny[] {
  return groups.map((g) => ({ title: g.title, items: [...g.items] }));
}

function buildMvpBaseGroups(): NavGroupAny[] {
  return cloneGroups([PORTAL_NAVIGATION_GROUP, MVP_PRODUCTS_NAVIGATION_GROUP]);
}

function buildAdminDevGroup(): NavGroupAny {
  const items: AnyNavItem[] = [
    { to: '/ai-pipeline', label: 'AI-пайплайн', icon: 'AI' },
    { href: '/api/v1/', label: 'API Root', icon: '🔌', external: true },
    { href: '/api/docs/', label: 'Swagger UI', icon: '📖', external: true },
    { href: '/api/redoc/', label: 'ReDoc', icon: '📋', external: true },
  ];
  return { title: 'Разработчику', items };
}

function appendAccountAndAdmin(groups: NavGroupAny[], user: UserLike): NavGroupAny[] {
  groups.push(...cloneGroups([SHARED_ACCOUNT_NAVIGATION]));
  if (isUserAdmin(user)) groups.push(buildAdminDevGroup());
  return groups;
}

export function buildZoneNavigation(
  zone: UiZone,
  user: UserLike,
  _ragEnabled: boolean,
): NavGroupAny[] {
  const includePlatformNav =
    zone === 'platform' || featureFlags.platformAdmin || featureFlags.saasModules || featureFlags.demoMode;

  if (isMvpZone(zone)) {
    const groups = buildMvpBaseGroups();
    return appendAccountAndAdmin(groups, user);
  }

  const groups = buildMvpBaseGroups();

  if (zone === 'b2b') {
    const b2b = cloneGroups(B2B_NAVIGATION)[0];
    b2b.items = b2b.items.filter(
      (item) => !('to' in item) || item.to !== '/b2b/clients' || isUserAdminOrEmployee(user),
    );
    groups.push(b2b);
    return appendAccountAndAdmin(groups, user);
  }

  if (zone === 'ops') {
    const ops = cloneGroups(OPS_NAVIGATION)[0];
    ops.items = ops.items.filter(
      (item) =>
        !('to' in item) ||
        ![
          '/ops/products',
          '/ops/orders',
          '/ops/inventory',
          '/ops/returns',
          '/ops/demand',
          '/ops/marketplaces',
        ].includes(item.to) ||
        isUserAdminOrEmployee(user),
    );
    groups.push(ops);
    return appendAccountAndAdmin(groups, user);
  }

  if (zone === 'platform' && includePlatformNav) {
    groups.push(...cloneGroups(PLATFORM_NAVIGATION));
    return appendAccountAndAdmin(groups, user);
  }

  if (zone === 'ai') {
    groups.push(...cloneGroups([SHARED_AI_NAVIGATION]));
    return appendAccountAndAdmin(groups, user);
  }

  return appendAccountAndAdmin(groups, user);
}

export { isUserAdmin, isUserAdminOrEmployee };
