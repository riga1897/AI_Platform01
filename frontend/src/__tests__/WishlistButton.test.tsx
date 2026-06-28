import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.restoreAllMocks();
  vi.useRealTimers();
});

const mockGet = vi.fn();

vi.mock('../api/client', () => ({
  default: {
    get: (...args: unknown[]) => mockGet(...args),
    post: vi.fn(),
  },
}));

vi.mock('react-hot-toast', () => ({
  default: { success: vi.fn(), error: vi.fn() },
}));

vi.mock('../components/ProductImage', () => ({
  ProductImage: ({ alt }: { alt: string }) => <img alt={alt} />,
}));

vi.mock('../components/AIChatWidget', () => ({
  default: () => null,
}));

import toast from 'react-hot-toast';

const PRODUCT = {
  id: 7,
  name: 'Ноутбук Про',
  model: 'NB-7',
  sku: null,
  brand: 'LaptopCo',
  category: 2,
  category_name: 'Ноутбуки',
  description: 'Мощный ноутбук',
  price: '79990.00',
  currency: 'RUB',
  price_display: '79 990 ₽',
  stock: 3,
  image_url: '',
  release_date: '2024-01-01',
  network_node: 1,
};

vi.mock('../shop/ProductPageContext', () => ({
  useProductPage: () => ({ setCurrentProduct: vi.fn() }),
}));

describe('ProductDetailPage — принять правки AI', () => {
  beforeEach(() => {
    mockGet.mockResolvedValue({ data: PRODUCT });
  });

  it('показывает toast при принятии правок AI', async () => {
    const { default: ProductDetailPage } = await import('../pages/shop/ProductDetailPage');
    render(
      <MemoryRouter initialEntries={['/shop/products/7']}>
        <Routes>
          <Route path="/shop/products/:id" element={<ProductDetailPage />} />
        </Routes>
      </MemoryRouter>,
    );

    await waitFor(() => expect(screen.getByText('Ноутбук Про')).toBeInTheDocument());
    fireEvent.click(screen.getByTestId('wishlist-btn'));

    await waitFor(() =>
      expect(toast.success).toHaveBeenCalledWith('Демо: правки AI по «Ноутбук Про» приняты'),
    );
  });
});
