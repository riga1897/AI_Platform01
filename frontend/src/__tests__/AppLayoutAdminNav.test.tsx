import { describe, it, expect, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import { isUserAdmin, buildNavGroups } from '../layouts/navHelpers';
import AppLayout from '../layouts/AppLayout';

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    user: { first_name: 'Test', last_name: 'User', email: 'test@example.com', is_staff: false },
    logout: vi.fn(),
  }),
}));
vi.mock('../shop/CartContext', () => ({
  useCart: () => ({ count: 1 }),
}));
vi.mock('../layouts/useRagEnabled', () => ({
  useRagEnabled: () => true,
}));
vi.mock('../components/BrokerHealthBanner', () => ({
  default: () => null,
}));
vi.mock('../components/AIChatWidgetWithProduct', () => ({
  AIChatWidgetWithProduct: () => null,
}));
vi.mock('../shop/ProductPageContext', () => ({
  ProductPageProvider: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

describe('isUserAdmin', () => {
  it('returns false for null user', () => {
    expect(isUserAdmin(null)).toBe(false);
  });

  it('returns false for regular CUSTOMER', () => {
    expect(isUserAdmin({ is_staff: false, account_type: 'CUSTOMER' })).toBe(false);
  });

  it('returns false for B2B and EMPLOYEE', () => {
    expect(isUserAdmin({ is_staff: false, account_type: 'B2B' })).toBe(false);
    expect(isUserAdmin({ is_staff: false, account_type: 'EMPLOYEE' })).toBe(false);
  });

  it('returns true when is_admin is true (server-derived)', () => {
    expect(isUserAdmin({ is_admin: true, account_type: 'CUSTOMER' })).toBe(true);
  });

  it('returns true when is_staff is true', () => {
    expect(isUserAdmin({ is_staff: true })).toBe(true);
  });

  it('returns true when account_type is ADMIN', () => {
    expect(isUserAdmin({ is_staff: false, account_type: 'ADMIN' })).toBe(true);
  });
});

describe('buildNavGroups', () => {
  it('does not include developer tooling for non-admins', () => {
    const groups = buildNavGroups({ is_staff: false, account_type: 'CUSTOMER' }, true, 'payguard');
    const allLabels = groups.flatMap((g) => g.items.map((i: any) => i.label));
    expect(allLabels).not.toContain('API Root');
    expect(allLabels).not.toContain('Swagger UI');
  });

  it('does not include developer tooling for null user', () => {
    const groups = buildNavGroups(null, true, 'payguard');
    const allLabels = groups.flatMap((g) => g.items.map((i: any) => i.label));
    expect(allLabels).not.toContain('API Root');
    expect(allLabels).not.toContain('Swagger UI');
  });

  it('adds developer tooling for account_type=ADMIN', () => {
    const groups = buildNavGroups({ is_staff: false, account_type: 'ADMIN' }, true, 'payguard');
    const dev = groups.find((g) => g.title === 'Разработчику')!;
    const labels = dev.items.map((i: any) => i.label);
    expect(labels).toContain('AI-пайплайн');
    expect(labels).toContain('API Root');
    expect(labels).toContain('Swagger UI');
    expect(labels).not.toContain('База знаний');
  });

  it('does not mutate the base nav groups (idempotent calls)', () => {
    const a = buildNavGroups({ is_staff: true }, true, 'payguard');
    const b = buildNavGroups({ is_staff: false, account_type: 'CUSTOMER' }, true, 'payguard');
    expect(a.some((g) => g.title === 'Разработчику')).toBe(true);
    expect(b.some((g) => g.title === 'Разработчику')).toBe(false);
  });
});

describe('AppLayout solution switcher', () => {
  function LocationProbe() {
    const location = useLocation();
    return <div data-testid="location">{location.pathname}</div>;
  }

  function renderAt(pathname: string) {
    cleanup();
    render(
      <MemoryRouter initialEntries={[pathname]}>
        <Routes>
          <Route element={<AppLayout />}>
            <Route index element={<div>page</div>} />
            <Route path="*" element={<div>page</div>} />
          </Route>
        </Routes>
        <LocationProbe />
      </MemoryRouter>,
    );
  }

  it('keeps canonical path for PayGuard', () => {
    renderAt('/payguard');
    const payguardLink = document.querySelector(
      '[data-nav-zone="solutions"] a[href="/payguard"]',
    ) as HTMLAnchorElement;
    expect(payguardLink).toHaveAttribute('href', '/payguard');
  });

  it('keeps canonical path for AI-инженер аналогов', () => {
    renderAt('/cross-reference');
    const xrefLink = document.querySelector(
      '[data-nav-zone="solutions"] a[href="/cross-reference"]',
    ) as HTMLAnchorElement;
    expect(xrefLink).toHaveAttribute('href', '/cross-reference');
  });

  it('marks solution item active according to current pathname', () => {
    renderAt('/profitguard');
    const activeZoneContainer = document.querySelector('[data-nav-zone="solutions"]')?.closest('nav');
    expect(activeZoneContainer).toHaveAttribute('data-active-zone', 'profitguard');
  });

  it('navigates to /cross-reference after clicking solution from /payguard', async () => {
    renderAt('/payguard');
    const xrefLink = document.querySelector(
      '[data-nav-zone="solutions"] a[href="/cross-reference"]',
    ) as HTMLAnchorElement;
    fireEvent.click(xrefLink);
    expect(screen.getByTestId('location')).toHaveTextContent('/cross-reference');
    const appLayout = document.querySelector('[data-zone]') as HTMLElement;
    expect(appLayout).toHaveAttribute('data-active-zone', 'xref');
  });
});
