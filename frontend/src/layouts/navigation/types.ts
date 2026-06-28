export interface NavItem {
  to: string;
  label: string;
  icon: string;
}

export interface NavGroup {
  title: string;
  items: NavItem[];
}

export interface NavItemExternal {
  href: string;
  label: string;
  icon: string;
  external: true;
}

export type AnyNavItem = NavItem | NavItemExternal;

export interface NavGroupAny {
  title: string;
  items: AnyNavItem[];
}
