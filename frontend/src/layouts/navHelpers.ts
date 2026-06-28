import type { UiZone } from './zoneTheme';
import { buildZoneNavigation, isUserAdmin, isUserAdminOrEmployee } from './navigation/buildZoneNavigation';
import type { AnyNavItem, NavGroup, NavGroupAny, NavItem, NavItemExternal } from './navigation/types';

export type { NavItem, NavGroup, NavItemExternal, AnyNavItem, NavGroupAny };
export { isUserAdmin, isUserAdminOrEmployee };

export function buildNavGroups(
  user: { is_admin?: boolean; is_staff?: boolean; account_type?: string | null } | null,
  ragEnabled: boolean = true,
  zone: UiZone = 'default',
): NavGroupAny[] {
  return buildZoneNavigation(zone, user, ragEnabled);
}
