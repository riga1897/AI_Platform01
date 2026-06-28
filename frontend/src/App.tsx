import { lazy, Suspense } from 'react';
import { Routes, Route, Navigate, useParams, generatePath } from 'react-router-dom';
import LoginPage from './auth/LoginPage';
import ProtectedRoute from './routes/ProtectedRoute';
import EmployeeRoute from './routes/EmployeeRoute';
import { CartProvider } from './shop/CartContext';
import PlatformAccess from './pages/platform/PlatformAccess';
import {
  B2BLayout,
  CrossReferenceLayout,
  OpsLayout,
  PayGuardLayout,
  PlatformLayout,
  PortalLayout,
  ProfitGuardLayout,
  SharedAiLayout,
  SharedLayout,
  ShopLayout,
} from './layouts/ZoneLayouts';
import { ZoneProvider } from './layouts/ZoneContext';

const Dashboard = lazy(() => import('./pages/Dashboard'));
const PortalPage = lazy(() => import('./pages/PortalPage'));
const AIPipelinePage = lazy(() => import('./pages/AIPipelinePage'));
const DemoSolutionsPage = lazy(() => import('./pages/DemoSolutionsPage'));
const PayGuardPage = lazy(() => import('./pages/PayGuardPage'));
const CrossReferencePage = lazy(() => import('./pages/CrossReferencePage'));
const ProfitGuardPage = lazy(() => import('./pages/ProfitGuardPage'));
const ComponentsDemo = lazy(() => import('./pages/ComponentsDemo'));
const AgentPage = lazy(() => import('./pages/AgentPage'));
const AgentHistoryPage = lazy(() => import('./pages/AgentHistoryPage'));
const WishlistPage = lazy(() => import('./pages/WishlistPage'));
const ProfilePage = lazy(() => import('./pages/ProfilePage'));
const OrgEmployeesPage = lazy(() => import('./pages/OrgEmployeesPage'));
const SupplierCatalogPage = lazy(() => import('./pages/SupplierCatalogPage'));
const SupplierProductDetailPage = lazy(() => import('./pages/SupplierProductDetailPage'));
const RFQPage = lazy(() => import('./pages/RFQPage'));
const B2BDashboardPage = lazy(() => import('./pages/B2BDashboardPage'));
const B2BClientsPage = lazy(() => import('./pages/B2BClientsPage'));
const FranchiseDashboardPage = lazy(() => import('./pages/FranchiseDashboardPage'));
const DemandSignalsPage = lazy(() => import('./pages/DemandSignalsPage'));
const MarketplacesPage = lazy(() => import('./pages/MarketplacesPage'));
const NetworkPage = lazy(() => import('./pages/NetworkPage'));
const EmployeeOrdersPage = lazy(() => import('./pages/employee/EmployeeOrdersPage'));
const EmployeeProductsPage = lazy(() => import('./pages/employee/EmployeeProductsPage'));
const EmployeeInventoryPage = lazy(() => import('./pages/employee/EmployeeInventoryPage'));
const EmployeeReturnsPage = lazy(() => import('./pages/employee/EmployeeReturnsPage'));
const CatalogPage = lazy(() => import('./pages/shop/CatalogPage'));
const ProductDetailPage = lazy(() => import('./pages/shop/ProductDetailPage'));
const CartPage = lazy(() => import('./pages/shop/CartPage'));
const CheckoutPage = lazy(() => import('./pages/shop/CheckoutPage'));
const MyOrdersPage = lazy(() => import('./pages/shop/MyOrdersPage'));
const OrderSuccessPage = lazy(() => import('./pages/shop/OrderSuccessPage'));
const PlatformHomePage = lazy(() => import('./pages/platform/PlatformHomePage'));
const PlatformTenantsPage = lazy(() => import('./pages/platform/PlatformTenantsPage'));
const PlatformModulesPage = lazy(() => import('./pages/platform/PlatformModulesPage'));
const PlatformBillingPage = lazy(() => import('./pages/platform/PlatformBillingPage'));
const PlatformBrandingPage = lazy(() => import('./pages/platform/PlatformBrandingPage'));
const PlatformUsagePage = lazy(() => import('./pages/platform/PlatformUsagePage'));

function LegacyProductRedirect() {
  const { id } = useParams();
  if (!id) return <Navigate to="/shop" replace />;
  return <Navigate to={`/shop/products/${id}`} replace />;
}

function RedirectWithParams({ to }: { to: string }) {
  const params = useParams();
  return <Navigate to={generatePath(to, params as Record<string, string>)} replace />;
}

export default function App() {
  return (
    <ZoneProvider>
    <CartProvider>
      <Suspense fallback={null}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <ProtectedRoute>
                <PortalLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<PortalPage />} />
          </Route>

          <Route
            path="/ai-pipeline"
            element={
              <ProtectedRoute>
                <PortalLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<AIPipelinePage />} />
          </Route>

          <Route
            path="/demo"
            element={
              <ProtectedRoute>
                <PortalLayout />
              </ProtectedRoute>
            }
          >
            <Route path="solutions" element={<DemoSolutionsPage />} />
          </Route>

          <Route
            path="/payguard"
            element={
              <ProtectedRoute>
                <PayGuardLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<PayGuardPage />} />
          </Route>

          <Route
            path="/cross-reference"
            element={
              <ProtectedRoute>
                <CrossReferenceLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<CrossReferencePage />} />
          </Route>

          <Route
            path="/profitguard"
            element={
              <ProtectedRoute>
                <ProfitGuardLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<ProfitGuardPage />} />
          </Route>

          <Route
            path="/shop"
            element={
              <ProtectedRoute>
                <ShopLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<CatalogPage view="cards" />} />
            <Route path="quality" element={<CatalogPage view="quality" />} />
            <Route path="drafts" element={<CatalogPage view="drafts" />} />
            <Route path="ready" element={<CatalogPage view="ready" />} />
            <Route path="catalog" element={<Navigate to="/shop" replace />} />
            <Route path="account" element={<Navigate to="/profile" replace />} />
            <Route path="products/:id" element={<ProductDetailPage />} />
            <Route path="cart" element={<CartPage />} />
            <Route path="checkout" element={<CheckoutPage />} />
            <Route path="orders" element={<MyOrdersPage />} />
            <Route path="wishlist" element={<WishlistPage />} />
            <Route path="order-success/:id" element={<OrderSuccessPage />} />
          </Route>

          <Route
            path="/b2b"
            element={
              <ProtectedRoute>
                <B2BLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<B2BDashboardPage />} />
            <Route path="catalog" element={<SupplierCatalogPage />} />
            <Route path="catalog/:id" element={<SupplierProductDetailPage />} />
            <Route path="rfq" element={<RFQPage />} />
            <Route path="organization" element={<B2BDashboardPage />} />
            <Route path="employees" element={<OrgEmployeesPage />} />
            <Route
              path="clients"
              element={
                <EmployeeRoute>
                  <B2BClientsPage />
                </EmployeeRoute>
              }
            />
          </Route>

          <Route
            path="/ops"
            element={
              <ProtectedRoute>
                <OpsLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<Navigate to="/ops/dashboard" replace />} />
            <Route path="dashboard" element={<Dashboard />} />
            <Route path="network" element={<NetworkPage />} />
            <Route path="franchise" element={<FranchiseDashboardPage />} />
            <Route
              path="products"
              element={
                <EmployeeRoute>
                  <EmployeeProductsPage />
                </EmployeeRoute>
              }
            />
            <Route
              path="orders"
              element={
                <EmployeeRoute>
                  <EmployeeOrdersPage />
                </EmployeeRoute>
              }
            />
            <Route
              path="inventory"
              element={
                <EmployeeRoute>
                  <EmployeeInventoryPage />
                </EmployeeRoute>
              }
            />
            <Route
              path="returns"
              element={
                <EmployeeRoute>
                  <EmployeeReturnsPage />
                </EmployeeRoute>
              }
            />
            <Route
              path="demand"
              element={
                <EmployeeRoute>
                  <DemandSignalsPage />
                </EmployeeRoute>
              }
            />
            <Route
              path="marketplaces"
              element={
                <EmployeeRoute>
                  <MarketplacesPage />
                </EmployeeRoute>
              }
            />
          </Route>

          <Route
            path="/platform"
            element={
              <ProtectedRoute>
                <PlatformLayout />
              </ProtectedRoute>
            }
          >
            <Route element={<PlatformAccess />}>
              <Route index element={<PlatformHomePage />} />
              <Route path="tenants" element={<PlatformTenantsPage />} />
              <Route path="modules" element={<PlatformModulesPage />} />
              <Route path="billing" element={<PlatformBillingPage />} />
              <Route path="branding" element={<PlatformBrandingPage />} />
              <Route path="usage" element={<PlatformUsagePage />} />
            </Route>
          </Route>

          <Route
            path="/agent-studio"
            element={
              <ProtectedRoute>
                <SharedAiLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<AgentPage />} />
          </Route>
          <Route
            path="/agent-history"
            element={
              <ProtectedRoute>
                <SharedAiLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<AgentHistoryPage />} />
          </Route>
          <Route
            path="/components"
            element={
              <ProtectedRoute>
                <SharedLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<ComponentsDemo />} />
          </Route>
          <Route
            path="/profile"
            element={
              <ProtectedRoute>
                <SharedLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<ProfilePage />} />
          </Route>

          <Route path="/agent" element={<Navigate to="/agent-studio" replace />} />

          {/* Старые адреса для обратной совместимости */}
          <Route path="/cart" element={<Navigate to="/shop/cart" replace />} />
          <Route path="/checkout" element={<Navigate to="/shop/checkout" replace />} />
          <Route path="/orders" element={<Navigate to="/shop/orders" replace />} />
          <Route path="/wishlist" element={<Navigate to="/shop/wishlist" replace />} />
          <Route path="/products" element={<Navigate to="/shop" replace />} />
          <Route path="/product/:id" element={<LegacyProductRedirect />} />
          <Route path="/order-success/:id" element={<RedirectWithParams to="/shop/order-success/:id" />} />

          <Route path="/rfq" element={<Navigate to="/b2b/rfq" replace />} />
          <Route path="/org-employees" element={<Navigate to="/b2b/employees" replace />} />
          <Route path="/b2b-clients" element={<Navigate to="/b2b/clients" replace />} />
          <Route path="/supplier-catalog" element={<Navigate to="/b2b/catalog" replace />} />
          <Route path="/supplier-catalog/:id" element={<RedirectWithParams to="/b2b/catalog/:id" />} />
          <Route path="/organization" element={<Navigate to="/b2b/organization" replace />} />

          <Route path="/dashboard" element={<Navigate to="/ops/dashboard" replace />} />
          <Route path="/network" element={<Navigate to="/ops/network" replace />} />
          <Route path="/franchise" element={<Navigate to="/ops/franchise" replace />} />
          <Route path="/employee/products" element={<Navigate to="/ops/products" replace />} />
          <Route path="/employee/orders" element={<Navigate to="/ops/orders" replace />} />
          <Route path="/employee/inventory" element={<Navigate to="/ops/inventory" replace />} />
          <Route path="/employee/returns" element={<Navigate to="/ops/returns" replace />} />
          <Route path="/admin/demand" element={<Navigate to="/ops/demand" replace />} />
          <Route path="/marketplaces" element={<Navigate to="/ops/marketplaces" replace />} />

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </CartProvider>
    </ZoneProvider>
  );
}
