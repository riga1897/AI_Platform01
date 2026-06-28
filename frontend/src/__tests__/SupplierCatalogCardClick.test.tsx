import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, waitFor, cleanup } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import SupplierCatalogPage from '../pages/SupplierCatalogPage';
import api from '../api/client';

vi.mock('../api/client', () => ({
  default: { get: vi.fn(), post: vi.fn() },
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ user: { account_type: 'B2B', is_staff: false }, isLoading: false }),
}));

vi.mock('../components/network/NodeBadge', () => ({
  NodeTypeBadge: () => null,
  LevelBadge: () => null,
  SupplierChain: () => null,
}));

const mockGet = vi.mocked(api.get);

const products = [
  {
    id: 42,
    name: 'Товар Один',
    model: 'M1',
    brand: 'Бренд А',
    description: '',
    price: '1000.00',
    b2b_price: null,
    currency: 'RUB',
    stock: 5,
    category: 1,
    category_name: 'Электроника',
    image_url: '',
    supplier: {
      id: 1,
      name: 'Поставщик Тест',
      node_type: 'FACTORY',
      node_type_display: 'Завод',
      hierarchy_level: 0,
      city: 'Москва',
      country: 'RU',
      supplier_chain: [],
    },
  },
  {
    id: 55,
    name: 'Товар Два',
    model: 'M2',
    brand: 'Бренд Б',
    description: '',
    price: '2000.00',
    b2b_price: null,
    currency: 'RUB',
    stock: 3,
    category: 1,
    category_name: 'Электроника',
    image_url: '',
    supplier: null,
  },
];

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('SupplierCatalogPage card navigation', () => {
  it('each product card contains a link to /b2b/catalog/:id', async () => {
    mockGet.mockResolvedValue({ data: products });
    render(
      <MemoryRouter initialEntries={['/b2b/catalog']}>
        <Routes>
          <Route path="/b2b/catalog" element={<SupplierCatalogPage />} />
          <Route path="/b2b/catalog/:id" element={<div>Детальная страница</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await waitFor(() => expect(screen.getByText('Товар Один')).toBeInTheDocument());

    const links = screen.getAllByRole('link');
    const productLinks = links.filter(
      (l) => l.getAttribute('href') === '/b2b/catalog/42',
    );
    expect(productLinks.length).toBeGreaterThan(0);
  });

  it('second product card also has the correct href', async () => {
    mockGet.mockResolvedValue({ data: products });
    render(
      <MemoryRouter initialEntries={['/b2b/catalog']}>
        <Routes>
          <Route path="/b2b/catalog" element={<SupplierCatalogPage />} />
          <Route path="/b2b/catalog/:id" element={<div>Детальная страница</div>} />
        </Routes>
      </MemoryRouter>,
    );

    await waitFor(() => expect(screen.getByText('Товар Два')).toBeInTheDocument());

    const links = screen.getAllByRole('link');
    const productLinks = links.filter(
      (l) => l.getAttribute('href') === '/b2b/catalog/55',
    );
    expect(productLinks.length).toBeGreaterThan(0);
  });
});
