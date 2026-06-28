import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import WishlistPage from '../pages/WishlistPage';

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn(),
    post: vi.fn(),
    patch: vi.fn(),
    delete: vi.fn(),
  },
}));

const makeItem = (overrides = {}) => ({
  id: 1,
  product: null as number | null,
  name: 'Test Item',
  url: '',
  price: '0',
  priority: 'MEDIUM' as const,
  priority_display: 'Средний',
  status: 'WANT' as const,
  status_display: 'Хочу',
  notes: '',
  ...overrides,
});

const makeWishlist = (items = [makeItem()]) => ({
  id: 1,
  items,
  items_count: items.length,
  total_price: '0',
  consent_aggregate_demand: true,
  consent_pending: false,
  gdpr_consent_given: true,
});

function renderPage() {
  return render(
    <MemoryRouter>
      <WishlistPage />
    </MemoryRouter>,
  );
}

describe('WishlistPage — badges', () => {
  beforeEach(async () => {
    vi.clearAllMocks();
    const apiModule = await import('../api/client');
    vi.mocked(apiModule.default.get).mockImplementation((url: string) => {
      if (url.includes('/me/')) return Promise.resolve({ data: { notify_wishlist_available: false } });
      if (url.includes('/wishlist/')) return Promise.resolve({ data: makeWishlist() });
      return Promise.resolve({ data: {} });
    });
  });

  afterEach(() => {
    cleanup();
  });

  it('shows "Свободный ввод" badge when product is null', async () => {
    const apiModule = await import('../api/client');
    vi.mocked(apiModule.default.get).mockImplementation((url: string) => {
      if (url.includes('/me/')) return Promise.resolve({ data: { notify_wishlist_available: false } });
      if (url.includes('/wishlist/')) return Promise.resolve({ data: makeWishlist([makeItem({ product: null })]) });
      return Promise.resolve({ data: {} });
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText('Свободный ввод')).toBeInTheDocument();
    });
    expect(screen.queryByText('Из каталога')).toBeNull();
  });

  it('shows "Из каталога" badge when product is set', async () => {
    const apiModule = await import('../api/client');
    vi.mocked(apiModule.default.get).mockImplementation((url: string) => {
      if (url.includes('/me/')) return Promise.resolve({ data: { notify_wishlist_available: false } });
      if (url.includes('/wishlist/')) return Promise.resolve({ data: makeWishlist([makeItem({ product: 42 })]) });
      return Promise.resolve({ data: {} });
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText('Из каталога')).toBeInTheDocument();
    });
    expect(screen.queryByText('Свободный ввод')).toBeNull();
  });

  it('shows "Привязать" button only for unlinked items', async () => {
    const apiModule = await import('../api/client');
    vi.mocked(apiModule.default.get).mockImplementation((url: string) => {
      if (url.includes('/me/')) return Promise.resolve({ data: { notify_wishlist_available: false } });
      if (url.includes('/wishlist/')) return Promise.resolve({
        data: makeWishlist([
          makeItem({ id: 1, name: 'Free Item', product: null }),
          makeItem({ id: 2, name: 'Linked Item', product: 5 }),
        ]),
      });
      return Promise.resolve({ data: {} });
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText('Free Item')).toBeInTheDocument();
      expect(screen.getByText('Linked Item')).toBeInTheDocument();
    });
    const linkBtns = screen.getAllByTitle('Привязать к товару каталога');
    expect(linkBtns).toHaveLength(1);
  });

  it('PATCH sends product id when linking', async () => {
    const apiModule = await import('../api/client');
    vi.mocked(apiModule.default.get).mockImplementation((url: string) => {
      if (url.includes('/me/')) return Promise.resolve({ data: { notify_wishlist_available: false } });
      if (url.includes('/products/')) return Promise.resolve({ data: { results: [{ id: 99, name: 'Catalog Product', sku: 'SKU-99' }] } });
      if (url.includes('/wishlist/')) return Promise.resolve({ data: makeWishlist([makeItem({ id: 7, product: null })]) });
      return Promise.resolve({ data: {} });
    });
    vi.mocked(apiModule.default.patch).mockResolvedValue({ data: {} });

    renderPage();

    await waitFor(() => {
      expect(screen.getByTitle('Привязать к товару каталога')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByTitle('Привязать к товару каталога'));

    await waitFor(() => {
      expect(screen.getByPlaceholderText('Поиск по названию или артикулу...')).toBeInTheDocument();
    });

    const searchInput = screen.getByPlaceholderText('Поиск по названию или артикулу...');
    fireEvent.change(searchInput, { target: { value: 'Catalog' } });
    fireEvent.click(screen.getByText('Найти'));

    await waitFor(() => {
      expect(screen.getByText('Catalog Product')).toBeInTheDocument();
    });

    fireEvent.click(screen.getByText('Выбрать'));

    await waitFor(() => {
      expect(apiModule.default.patch).toHaveBeenCalledWith(
        '/api/v1/wishlist/items/7/',
        { product: 99 },
      );
    });
  });

  it('does not show "Привязать" button for already linked items', async () => {
    const apiModule = await import('../api/client');
    vi.mocked(apiModule.default.get).mockImplementation((url: string) => {
      if (url.includes('/me/')) return Promise.resolve({ data: { notify_wishlist_available: false } });
      if (url.includes('/wishlist/')) return Promise.resolve({ data: makeWishlist([makeItem({ product: 10 })]) });
      return Promise.resolve({ data: {} });
    });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText('Test Item')).toBeInTheDocument();
    });
    expect(screen.queryByTitle('Привязать к товару каталога')).toBeNull();
  });
});
