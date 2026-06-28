import { describe, expect, it, vi } from 'vitest';
import { MemoryRouter, Outlet, useLocation } from 'react-router-dom';
import { cleanup, render, screen, waitFor } from '@testing-library/react';
import App from '../App';

vi.mock('../routes/ProtectedRoute', () => ({
  default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));
vi.mock('../routes/EmployeeRoute', () => ({
  default: ({ children }: { children: React.ReactNode }) => <>{children}</>,
}));
vi.mock('../layouts/ZoneLayouts', () => ({
  ShopLayout: () => <div data-zone="shop">shop-shell<Outlet /></div>,
  B2BLayout: () => <div data-zone="b2b">b2b-shell<Outlet /></div>,
  OpsLayout: () => <div data-zone="ops">ops-shell<Outlet /></div>,
  PlatformLayout: () => <div data-zone="platform">platform-shell<Outlet /></div>,
  PortalLayout: () => <div data-zone="default">portal-shell<Outlet /></div>,
  PayGuardLayout: () => <div data-zone="payguard">payguard-shell<Outlet /></div>,
  CrossReferenceLayout: () => <div data-zone="xref">xref-shell<Outlet /></div>,
  ProfitGuardLayout: () => <div data-zone="profitguard">profitguard-shell<Outlet /></div>,
  SharedAiLayout: () => <div data-zone="ai">ai-shell<Outlet /></div>,
  SharedLayout: () => <div data-zone="shared">shared-shell<Outlet /></div>,
}));
vi.mock('../pages/platform/PlatformAccess', () => ({
  default: () => <Outlet />,
}));
vi.mock('../auth/LoginPage', () => ({ default: () => <div>LoginPage</div> }));

vi.mock('../pages/Dashboard', () => ({ default: () => <div>DashboardPage</div> }));
vi.mock('../pages/PortalPage', () => ({ default: () => <div>PortalPage</div> }));
vi.mock('../pages/DemoSolutionsPage', () => ({ default: () => <div>DemoSolutionsPage</div> }));
vi.mock('../pages/PayGuardPage', () => ({ default: () => <div>PayGuardPage</div> }));
vi.mock('../pages/CrossReferencePage', () => ({ default: () => <div>CrossReferencePage</div> }));
vi.mock('../pages/ProfitGuardPage', () => ({ default: () => <div>ProfitGuardPage</div> }));
vi.mock('../pages/ComponentsDemo', () => ({ default: () => <div>ComponentsDemoPage</div> }));
vi.mock('../pages/AgentPage', () => ({ default: () => <div>AgentPage</div> }));
vi.mock('../pages/AgentHistoryPage', () => ({ default: () => <div>AgentHistoryPage</div> }));
vi.mock('../pages/WishlistPage', () => ({ default: () => <div>WishlistPage</div> }));
vi.mock('../pages/ProfilePage', () => ({ default: () => <div>ProfilePage</div> }));
vi.mock('../pages/OrgEmployeesPage', () => ({ default: () => <div>OrgEmployeesPage</div> }));
vi.mock('../pages/SupplierCatalogPage', () => ({ default: () => <div>SupplierCatalogPage</div> }));
vi.mock('../pages/SupplierProductDetailPage', () => ({ default: () => <div>SupplierProductDetailPage</div> }));
vi.mock('../pages/RFQPage', () => ({ default: () => <div>RFQPage</div> }));
vi.mock('../pages/B2BDashboardPage', () => ({ default: () => <div>B2BDashboardPage</div> }));
vi.mock('../pages/B2BClientsPage', () => ({ default: () => <div>B2BClientsPage</div> }));
vi.mock('../pages/FranchiseDashboardPage', () => ({ default: () => <div>FranchiseDashboardPage</div> }));
vi.mock('../pages/DemandSignalsPage', () => ({ default: () => <div>DemandSignalsPage</div> }));
vi.mock('../pages/MarketplacesPage', () => ({ default: () => <div>MarketplacesPage</div> }));
vi.mock('../pages/NetworkPage', () => ({ default: () => <div>NetworkPage</div> }));
vi.mock('../pages/employee/EmployeeOrdersPage', () => ({ default: () => <div>EmployeeOrdersPage</div> }));
vi.mock('../pages/employee/EmployeeProductsPage', () => ({ default: () => <div>EmployeeProductsPage</div> }));
vi.mock('../pages/employee/EmployeeInventoryPage', () => ({ default: () => <div>EmployeeInventoryPage</div> }));
vi.mock('../pages/employee/EmployeeReturnsPage', () => ({ default: () => <div>EmployeeReturnsPage</div> }));
vi.mock('../pages/shop/CatalogPage', () => ({ default: () => <div>CatalogPage</div> }));
vi.mock('../pages/shop/ProductDetailPage', () => ({ default: () => <div>ProductDetailPage</div> }));
vi.mock('../pages/shop/CartPage', () => ({ default: () => <div>CartPage</div> }));
vi.mock('../pages/shop/CheckoutPage', () => ({ default: () => <div>CheckoutPage</div> }));
vi.mock('../pages/shop/MyOrdersPage', () => ({ default: () => <div>MyOrdersPage</div> }));
vi.mock('../pages/shop/OrderSuccessPage', () => ({ default: () => <div>OrderSuccessPage</div> }));
vi.mock('../pages/platform/PlatformHomePage', () => ({ default: () => <div>PlatformHomePage</div> }));
vi.mock('../pages/platform/PlatformTenantsPage', () => ({ default: () => <div>PlatformTenantsPage</div> }));
vi.mock('../pages/platform/PlatformModulesPage', () => ({ default: () => <div>PlatformModulesPage</div> }));
vi.mock('../pages/platform/PlatformBillingPage', () => ({ default: () => <div>PlatformBillingPage</div> }));
vi.mock('../pages/platform/PlatformBrandingPage', () => ({ default: () => <div>PlatformBrandingPage</div> }));
vi.mock('../pages/platform/PlatformUsagePage', () => ({ default: () => <div>PlatformUsagePage</div> }));

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{location.pathname}</div>;
}

async function assertRoute(initialPath: string, expectedPageText: string, expectedPath: string) {
  cleanup();
  render(
    <MemoryRouter initialEntries={[initialPath]}>
      <App />
      <LocationProbe />
    </MemoryRouter>,
  );
  expect(await screen.findByText(expectedPageText)).toBeInTheDocument();
  await waitFor(() => {
    expect(screen.getByTestId('location')).toHaveTextContent(expectedPath);
  });
}

describe('canonical frontend routes', () => {
  it('renders canonical pages', async () => {
    await assertRoute('/shop', 'CatalogPage', '/shop');
    expect(screen.getByTestId('location')).toHaveTextContent('/shop');
    expect(screen.getByText('shop-shell')).toBeInTheDocument();
    await assertRoute('/shop/catalog', 'CatalogPage', '/shop');
    await assertRoute('/shop/quality', 'CatalogPage', '/shop/quality');
    await assertRoute('/shop/drafts', 'CatalogPage', '/shop/drafts');
    await assertRoute('/shop/ready', 'CatalogPage', '/shop/ready');
    await assertRoute('/shop/account', 'ProfilePage', '/profile');
    await assertRoute('/shop/cart', 'CartPage', '/shop/cart');
    await assertRoute('/b2b', 'B2BDashboardPage', '/b2b');
    expect(screen.getByText('b2b-shell')).toBeInTheDocument();
    await assertRoute('/b2b/catalog', 'SupplierCatalogPage', '/b2b/catalog');
    await assertRoute('/ops', 'DashboardPage', '/ops/dashboard');
    await assertRoute('/ops/dashboard', 'DashboardPage', '/ops/dashboard');
    expect(screen.getByText('ops-shell')).toBeInTheDocument();
    await assertRoute('/platform', 'PlatformHomePage', '/platform');
    expect(screen.getByText('platform-shell')).toBeInTheDocument();
    await assertRoute('/platform/tenants', 'PlatformTenantsPage', '/platform/tenants');
    expect(screen.getByText('platform-shell')).toBeInTheDocument();
    await assertRoute('/demo/solutions', 'DemoSolutionsPage', '/demo/solutions');
    expect(screen.getByText('portal-shell')).toBeInTheDocument();
    await assertRoute('/payguard', 'PayGuardPage', '/payguard');
    expect(screen.getByText('payguard-shell')).toBeInTheDocument();
    await assertRoute('/cross-reference', 'CrossReferencePage', '/cross-reference');
    expect(screen.getByText('xref-shell')).toBeInTheDocument();
    await assertRoute('/profitguard', 'ProfitGuardPage', '/profitguard');
    expect(screen.getByText('profitguard-shell')).toBeInTheDocument();
  });
});

describe('legacy aliases redirect to canonical routes', () => {
  it('handles static aliases', async () => {
    await assertRoute('/cart', 'CartPage', '/shop/cart');
    await assertRoute('/checkout', 'CheckoutPage', '/shop/checkout');
    await assertRoute('/orders', 'MyOrdersPage', '/shop/orders');
    await assertRoute('/wishlist', 'WishlistPage', '/shop/wishlist');
    await assertRoute('/rfq', 'RFQPage', '/b2b/rfq');
    await assertRoute('/supplier-catalog', 'SupplierCatalogPage', '/b2b/catalog');
    await assertRoute('/dashboard', 'DashboardPage', '/ops/dashboard');
    await assertRoute('/employee/products', 'EmployeeProductsPage', '/ops/products');
    await assertRoute('/marketplaces', 'MarketplacesPage', '/ops/marketplaces');
  });

  it('preserves params for dynamic aliases', async () => {
    await assertRoute('/product/42', 'ProductDetailPage', '/shop/products/42');
    await assertRoute('/supplier-catalog/33', 'SupplierProductDetailPage', '/b2b/catalog/33');
  });

  it('falls back unknown routes to portal root', async () => {
    await assertRoute('/random-404-route', 'PortalPage', '/');
  });
});
