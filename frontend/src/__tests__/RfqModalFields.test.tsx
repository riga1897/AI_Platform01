import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, fireEvent, waitFor, cleanup } from '@testing-library/react';
import { RfqModal } from '../components/RfqModal';
import api from '../api/client';

vi.mock('../api/client', () => ({
  default: { get: vi.fn(), post: vi.fn() },
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const mockGet = vi.mocked(api.get);
const mockPost = vi.mocked(api.post);

const product = {
  id: 42,
  name: 'Ноутбук Pro',
  price: '99000.00',
  supplier: { id: 5, name: 'Завод Электроника' },
};

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('RfqModal field contract', () => {
  it('renders modal with supplier name', () => {
    mockGet.mockResolvedValue({ data: { recommended_supplier: null } });
    render(<RfqModal product={product} onClose={vi.fn()} />);
    expect(screen.getByText(/Завод Электроника/i)).toBeInTheDocument();
  });

  it('sends `note`, `items[].product` PK, and product.supplier.id when no recommendation', async () => {
    mockGet.mockResolvedValue({ data: { recommended_supplier: null } });
    mockPost.mockResolvedValue({ data: {} });

    render(<RfqModal product={product} onClose={vi.fn()} onCreated={vi.fn()} />);

    fireEvent.change(screen.getByPlaceholderText(/Требования/i), {
      target: { value: 'Срочно' },
    });
    fireEvent.click(screen.getByText(/Отправить заявку/i));

    await waitFor(() => {
      expect(mockPost).toHaveBeenCalledWith(
        '/api/v1/rfq/',
        expect.objectContaining({
          note: 'Срочно',
          supplier_node: 5,
          items: expect.arrayContaining([
            expect.objectContaining({ product: 42, quantity: 1 }),
          ]),
        }),
      );
    });
  });

  it('uses recommended supplier id as supplier_node when recommendation is present', async () => {
    mockGet.mockResolvedValue({
      data: {
        recommended_supplier: { id: 7, name: 'Склад Центральный', quantity_available: 30, explanation: 'Ближайший' },
      },
    });
    mockPost.mockResolvedValue({ data: {} });

    render(<RfqModal product={product} onClose={vi.fn()} onCreated={vi.fn()} />);

    await waitFor(() => expect(screen.getByText(/Рекомендован/i)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Отправить заявку/i));

    await waitFor(() => {
      expect(mockPost).toHaveBeenCalledWith(
        '/api/v1/rfq/',
        expect.objectContaining({ supplier_node: 7 }),
      );
    });
  });

  it('does NOT send `notes` or `product_name` fields', async () => {
    mockGet.mockResolvedValue({ data: { recommended_supplier: null } });
    mockPost.mockResolvedValue({ data: {} });

    render(<RfqModal product={product} onClose={vi.fn()} />);
    fireEvent.click(screen.getByText(/Отправить заявку/i));

    await waitFor(() => expect(mockPost).toHaveBeenCalled());

    const payload = mockPost.mock.calls[0][1] as Record<string, unknown>;
    expect(payload).not.toHaveProperty('notes');
    expect((payload.items as Record<string, unknown>[])[0]).not.toHaveProperty('product_name');
  });

  it('fetches recommendation for the product on mount', async () => {
    mockGet.mockResolvedValue({ data: { recommended_supplier: null } });

    render(<RfqModal product={product} onClose={vi.fn()} />);

    await waitFor(() =>
      expect(mockGet).toHaveBeenCalledWith(
        expect.stringContaining(`product_id=${product.id}`),
      ),
    );
  });

  it('shows recommendation block when API returns a supplier', async () => {
    mockGet.mockResolvedValue({
      data: {
        recommended_supplier: {
          id: 7,
          name: 'Склад Центральный',
          quantity_available: 30,
          explanation: 'Ближайший склад с остатком 30 ед.',
        },
      },
    });

    render(<RfqModal product={product} onClose={vi.fn()} />);

    await waitFor(() =>
      expect(screen.getByText(/Рекомендован/i)).toBeInTheDocument(),
    );
    expect(screen.getAllByText(/Склад Центральный/i).length).toBeGreaterThan(0);
  });

  it('does not show recommendation block when API returns null', async () => {
    mockGet.mockResolvedValue({ data: { recommended_supplier: null } });

    render(<RfqModal product={product} onClose={vi.fn()} />);

    await waitFor(() => expect(mockGet).toHaveBeenCalled());
    expect(screen.queryByText(/Рекомендован/i)).not.toBeInTheDocument();
  });
});
