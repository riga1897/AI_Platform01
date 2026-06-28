import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import SupplierProductDetailPage from '../pages/SupplierProductDetailPage';
import api from '../api/client';

vi.mock('../api/client', () => ({
  default: { get: vi.fn(), post: vi.fn(), patch: vi.fn() },
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ user: { account_type: 'B2B', is_staff: false }, isLoading: false }),
}));

vi.mock('../components/ProductImage', () => ({
  ProductImage: ({ alt }: { alt: string }) => <img alt={alt} />,
}));

const mockGet = vi.mocked(api.get);

const product = {
  id: 7,
  name: 'Ноутбук Test',
  model: 'X200',
  brand: 'TestBrand',
  description: 'Описание товара',
  price: '50000.00',
  currency: 'RUB',
  stock: 10,
  category: 1,
  category_name: 'Электроника',
  image_url: '',
  supplier: {
    id: 3,
    name: 'Завод Тест',
    node_type: 'FACTORY',
    node_type_display: 'Завод',
    city: 'Москва',
    country: 'RU',
  },
};

function renderPage(id = '7') {
  return render(
    <MemoryRouter initialEntries={[`/supplier-catalog/${id}`]}>
      <Routes>
        <Route path="/supplier-catalog/:id" element={<SupplierProductDetailPage />} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('SupplierProductDetailPage', () => {
  it('renders product name after load', async () => {
    mockGet.mockResolvedValue({ data: product });
    renderPage();
    await waitFor(() => expect(screen.getByText('Ноутбук Test')).toBeInTheDocument());
  });

  it('renders brand, category, and supplier name', async () => {
    mockGet.mockResolvedValue({ data: product });
    renderPage();
    await waitFor(() => expect(screen.getByText('TestBrand')).toBeInTheDocument());
    expect(screen.getByText(/Электроника/i)).toBeInTheDocument();
    expect(screen.getByText(/Завод Тест/i)).toBeInTheDocument();
  });

  it('opens RfqModal when "Создать заявку" button is clicked', async () => {
    mockGet.mockResolvedValue({ data: product });
    renderPage();
    await waitFor(() => expect(screen.getByText('Ноутбук Test')).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Создать заявку/i));
    await waitFor(() =>
      expect(screen.getByText('Заявка на закупку')).toBeInTheDocument(),
    );
  });

  it('shows "Товар не найден" on 404', async () => {
    mockGet.mockRejectedValue({ response: { status: 404 } });
    renderPage('999');
    await waitFor(() =>
      expect(screen.getByText('Товар не найден')).toBeInTheDocument(),
    );
  });

  it('does not show "Товар не найден" when product loads successfully', async () => {
    mockGet.mockResolvedValue({ data: product });
    renderPage();
    await waitFor(() => expect(screen.getByText('Ноутбук Test')).toBeInTheDocument());
    expect(screen.queryByText('Товар не найден')).not.toBeInTheDocument();
  });
});
