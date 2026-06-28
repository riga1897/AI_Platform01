import { describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, useLocation } from 'react-router-dom';
import type React from 'react';
import App from '../App';

vi.mock('../routes/ProtectedRoute', () => ({
  default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));
vi.mock('../routes/EmployeeRoute', () => ({
  default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    user: { first_name: 'Flow', last_name: 'User', email: 'flow@example.com', is_staff: true, account_type: 'ADMIN' },
    logout: vi.fn(),
  }),
}));
vi.mock('../layouts/useRagEnabled', () => ({ useRagEnabled: () => true }));
vi.mock('../components/BrokerHealthBanner', () => ({ default: () => null }));
vi.mock('../components/AIChatWidgetWithProduct', () => ({ AIChatWidgetWithProduct: () => null }));

vi.mock('../pages/PortalPage', () => ({ default: () => <div>PortalPage</div> }));
vi.mock('../pages/PayGuardPage', () => ({ default: () => <div>PayGuardPage</div> }));
vi.mock('../pages/CrossReferencePage', () => ({ default: () => <div>CrossReferencePage</div> }));
vi.mock('../pages/ProfitGuardPage', () => ({ default: () => <div>ProfitGuardPage</div> }));

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{location.pathname}</div>;
}

describe('App product navigation flow', () => {
  it('clicking AI-инженер аналогов from PayGuard opens canonical product route', async () => {
    cleanup();
    render(
      <MemoryRouter initialEntries={['/payguard']}>
        <App />
        <LocationProbe />
      </MemoryRouter>,
    );

    expect(await screen.findByText('PayGuardPage')).toBeInTheDocument();
    const xrefLink = document.querySelector(
      '[data-nav-zone="solutions"] a[href="/cross-reference"]',
    ) as HTMLAnchorElement;
    fireEvent.click(xrefLink);

    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/cross-reference'));
    expect(await screen.findByText('CrossReferencePage')).toBeInTheDocument();
  });

  it('clicking Контроль прибыли from AI-инженер аналогов opens ProfitGuard', async () => {
    cleanup();
    render(
      <MemoryRouter initialEntries={['/cross-reference']}>
        <App />
        <LocationProbe />
      </MemoryRouter>,
    );

    expect(await screen.findByText('CrossReferencePage')).toBeInTheDocument();
    const profitLink = document.querySelector(
      '[data-nav-zone="solutions"] a[href="/profitguard"]',
    ) as HTMLAnchorElement;
    fireEvent.click(profitLink);

    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/profitguard'));
    expect(await screen.findByText('ProfitGuardPage')).toBeInTheDocument();
  });

  it('clicking Portal from product route returns to portal root', async () => {
    cleanup();
    render(
      <MemoryRouter initialEntries={['/profitguard']}>
        <App />
        <LocationProbe />
      </MemoryRouter>,
    );

    expect(await screen.findByText('ProfitGuardPage')).toBeInTheDocument();
    const portalLink = document.querySelector('a[href="/"]') as HTMLAnchorElement;
    fireEvent.click(portalLink);

    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/'));
    expect(await screen.findByText('PortalPage')).toBeInTheDocument();
  });
});
