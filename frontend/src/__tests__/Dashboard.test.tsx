import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import Dashboard from '../pages/Dashboard';

const mockOrdersByMonth = [
  { month: '2026-01', count: 5, revenue: 12500.0 },
  { month: '2026-02', count: 8, revenue: 20000.0 },
];

const mockTopCities = [
  { city: 'Москва', count: 10 },
  { city: 'Санкт-Петербург', count: 6 },
];

const mockSummary = {
  users_total: 42,
  orders_total: 7,
  suppliers_total: 3,
  products_total: 128,
  orders_by_month: mockOrdersByMonth,
  top_cities: mockTopCities,
};

vi.mock('recharts', async () => {
  const actual = await vi.importActual<typeof import('recharts')>('recharts');
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
      <div data-testid="responsive-container">{children}</div>
    ),
  };
});

vi.mock('../hooks/useMarketplaceStatusPolling', () => ({
  useMarketplaceStatusPolling: () => [],
}));

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn((url: string) => {
      if (url.includes('dashboard-summary')) {
        return Promise.resolve({ data: mockSummary });
      }
      return Promise.resolve({ data: {} });
    }),
  },
}));

function renderDashboard() {
  return render(
    <MemoryRouter>
      <Dashboard />
    </MemoryRouter>,
  );
}

describe('Dashboard', () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it('renders heading', () => {
    renderDashboard();
    expect(screen.getByText('Дашборд')).toBeInTheDocument();
  });

  it('shows real counts from API', async () => {
    renderDashboard();
    await waitFor(() => {
      expect(screen.getByText('42')).toBeInTheDocument();
      expect(screen.getByText('7')).toBeInTheDocument();
      expect(screen.getByText('3')).toBeInTheDocument();
      expect(screen.getByText('128')).toBeInTheDocument();
    });
  });

  it('shows card labels in Russian', async () => {
    renderDashboard();
    expect(screen.getByText('Пользователей')).toBeInTheDocument();
    expect(screen.getByText('Заказов')).toBeInTheDocument();
    expect(screen.getByText('Поставщиков')).toBeInTheDocument();
    expect(screen.getByText('Товаров')).toBeInTheDocument();
  });

  it('shows loading dash before data arrives', () => {
    renderDashboard();
    const dashes = screen.getAllByText('—');
    expect(dashes.length).toBeGreaterThanOrEqual(4);
  });

  it('contains no hardcoded mock numbers', () => {
    const { container } = renderDashboard();
    const text = container.textContent ?? '';
    expect(text).not.toContain('213');
    expect(text).not.toContain('91');
    expect(text).not.toContain('2.5М');
    expect(text).not.toContain('12%');
    expect(text).not.toContain('8.3%');
    expect(text).not.toContain('47');
  });

  it('shows error toast when API fails', async () => {
    const apiModule = await import('../api/client');
    vi.mocked(apiModule.default.get).mockRejectedValueOnce(new Error('fail'));
    const { default: toast } = await import('react-hot-toast');
    const errorSpy = vi.spyOn(toast, 'error').mockImplementation(() => 'toast-id');
    renderDashboard();
    await waitFor(() => {
      expect(errorSpy).toHaveBeenCalled();
    });
    errorSpy.mockRestore();
  });

  it('uses suppliers_total not nodes_total for supplier card', async () => {
    const apiModule = await import('../api/client');
    vi.mocked(apiModule.default.get).mockImplementationOnce(() =>
      Promise.resolve({
        data: {
          users_total: 1,
          orders_total: 2,
          suppliers_total: 99,
          products_total: 4,
          orders_by_month: [],
          top_cities: [],
        },
      })
    );
    renderDashboard();
    await waitFor(() => {
      expect(screen.getByText('99')).toBeInTheDocument();
    });
    expect(screen.getByText('Поставщиков')).toBeInTheDocument();
  });
});

describe('Dashboard — графики', () => {
  afterEach(() => {
    cleanup();
    vi.clearAllMocks();
  });

  it('renders orders chart card title', async () => {
    renderDashboard();
    await waitFor(() => {
      expect(screen.getByText('Заказы и выручка за 6 месяцев')).toBeInTheDocument();
    });
  });

  it('renders top cities chart card title', async () => {
    renderDashboard();
    await waitFor(() => {
      expect(screen.getByText('Топ городов по заказам')).toBeInTheDocument();
    });
  });

  it('renders ResponsiveContainer elements from recharts', async () => {
    renderDashboard();
    await waitFor(() => {
      const containers = screen.getAllByTestId('responsive-container');
      expect(containers.length).toBeGreaterThanOrEqual(2);
    });
  });

  it('shows empty state message when orders_by_month is empty', async () => {
    const apiModule = await import('../api/client');
    vi.mocked(apiModule.default.get).mockImplementation((url: string) => {
      if (url.includes('dashboard-summary')) {
        return Promise.resolve({
          data: {
            users_total: 0,
            orders_total: 0,
            suppliers_total: 0,
            products_total: 0,
            orders_by_month: [],
            top_cities: [],
          },
        });
      }
      return Promise.resolve({ data: {} });
    });
    renderDashboard();
    await waitFor(() => {
      expect(screen.getByText('Нет данных за последние 6 месяцев')).toBeInTheDocument();
      expect(screen.getByText('Нет данных по городам')).toBeInTheDocument();
    });
  });

  it('renders chart subtitles', async () => {
    renderDashboard();
    await waitFor(() => {
      expect(
        screen.getByText('По месяцам — количество заказов и выручка'),
      ).toBeInTheDocument();
      expect(
        screen.getByText('5 городов с наибольшим числом заказов'),
      ).toBeInTheDocument();
    });
  });
});
