import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, waitFor, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import B2BDashboardPage from '../pages/B2BDashboardPage';
import api from '../api/client';

vi.mock('../api/client', () => ({
  default: { get: vi.fn() },
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const mockGet = vi.mocked(api.get);

const baseDashboard = {
  organization: { id: 1, name: 'ООО Тест', price_tier: 'GOLD', price_tier_display: 'Золотой' },
  rfqs_summary: { total: 5, pending: 2, accepted: 2, rejected: 1 },
  savings_total: '12345.00',
  recent_rfqs: [
    {
      id: 101,
      supplier_node: 3,
      supplier_node_name: 'Завод А',
      status: 'ACCEPTED',
      status_display: 'Принята',
      items_count: 3,
      created_at: '2026-05-01T10:00:00Z',
    },
  ],
  recommended_supplier: {
    id: 7,
    name: 'Склад Центральный',
    node_type: 'RETAIL_NETWORK',
    node_type_display: 'Розничная сеть',
    hierarchy_level: 1,
    city: 'Москва',
    country: 'RU',
    quantity_available: 50,
    explanation: 'Ближайший склад с остатком 50 ед. для «Ноутбук X»',
    for_product: 'Ноутбук X',
    for_rfq_id: 102,
  },
};

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('B2BDashboardPage', () => {
  it('renders loading state initially', () => {
    mockGet.mockReturnValue(new Promise(() => {}));
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    expect(screen.getByText(/Загрузка дашборда/i)).toBeInTheDocument();
  });

  it('renders organization name and tier after load', async () => {
    mockGet.mockResolvedValue({ data: baseDashboard });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('B2B-кабинет')).toBeInTheDocument());
    expect(screen.getByText('ООО Тест')).toBeInTheDocument();
    expect(screen.getByText('Золотой')).toBeInTheDocument();
  });

  it('shows total RFQ count', async () => {
    mockGet.mockResolvedValue({ data: baseDashboard });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('5')).toBeInTheDocument());
  });

  it('shows savings badge when savings > 0', async () => {
    mockGet.mockResolvedValue({ data: baseDashboard });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getAllByText(/Экономия/i).length).toBeGreaterThan(0));
  });

  it('shows recommended supplier block when present', async () => {
    mockGet.mockResolvedValue({ data: baseDashboard });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() =>
      expect(screen.getByText(/Рекомендованный поставщик/i)).toBeInTheDocument(),
    );
    expect(screen.getByText('Склад Центральный')).toBeInTheDocument();
    expect(screen.getAllByText(/Ноутбук X/).length).toBeGreaterThan(0);
  });

  it('hides recommended supplier block when null', async () => {
    mockGet.mockResolvedValue({ data: { ...baseDashboard, recommended_supplier: null } });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('B2B-кабинет')).toBeInTheDocument());
    expect(screen.queryByText(/Рекомендованный поставщик/i)).not.toBeInTheDocument();
  });

  it('shows recent RFQ list', async () => {
    mockGet.mockResolvedValue({ data: baseDashboard });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('RFQ #101')).toBeInTheDocument());
    expect(screen.getByText('Завод А')).toBeInTheDocument();
  });

  it('shows empty state silently on 403 (no toast)', async () => {
    const toast = await import('react-hot-toast');
    mockGet.mockRejectedValue({ response: { status: 403 } });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Нет данных/i)).toBeInTheDocument());
    expect(toast.default.error).not.toHaveBeenCalled();
  });
});

describe('B2BDashboardPage — tier history panel', () => {
  it('shows tier history loading spinner while tier history fetch is in flight', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockReturnValueOnce(new Promise(() => {}));
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('B2B-кабинет')).toBeInTheDocument());
    expect(screen.getByText(/Загрузка истории/i)).toBeInTheDocument();
  });

  it('renders the tier history section heading', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockResolvedValueOnce({ data: { results: [] } });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() =>
      expect(screen.getByText(/История изменений тира/i)).toBeInTheDocument(),
    );
  });

  it('shows empty history message when tier history results are empty', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockResolvedValueOnce({ data: { results: [] } });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() =>
      expect(
        screen.getByText(/История изменений ценового тира пока пуста/i),
      ).toBeInTheDocument(),
    );
  });

  it('renders old and new tier badge labels for each history entry', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockResolvedValueOnce({
        data: {
          results: [
            {
              id: 10,
              old_tier: 'RETAIL',
              old_tier_display: 'Розничный',
              new_tier: 'BRONZE',
              new_tier_display: 'Бронзовый',
              changed_by: 'admin',
              changed_at: '2026-04-01T12:00:00Z',
            },
          ],
        },
      });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Розничный/i)).toBeInTheDocument());
    expect(screen.getByText(/Бронзовый/i)).toBeInTheDocument();
  });

  it('renders the arrow separator between old and new tier badges', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockResolvedValueOnce({
        data: {
          results: [
            {
              id: 11,
              old_tier: 'BRONZE',
              old_tier_display: 'Бронзовый',
              new_tier: 'SILVER',
              new_tier_display: 'Серебряный',
              changed_by: null,
              changed_at: '2026-04-05T08:00:00Z',
            },
          ],
        },
      });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Серебряный/i)).toBeInTheDocument());
    expect(document.body.textContent).toContain('→');
  });

  it('displays the employee name (changed_by) in a history entry', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockResolvedValueOnce({
        data: {
          results: [
            {
              id: 12,
              old_tier: 'BRONZE',
              old_tier_display: 'Бронзовый',
              new_tier: 'GOLD',
              new_tier_display: 'Золотой тест',
              changed_by: 'manager_ivan',
              changed_at: '2026-04-10T09:00:00Z',
            },
          ],
        },
      });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/manager_ivan/i)).toBeInTheDocument());
  });

  it('omits the employee label when changed_by is null', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockResolvedValueOnce({
        data: {
          results: [
            {
              id: 13,
              old_tier: 'RETAIL',
              old_tier_display: 'Розничный',
              new_tier: 'SILVER',
              new_tier_display: 'Серебряный',
              changed_by: null,
              changed_at: '2026-02-20T10:00:00Z',
            },
          ],
        },
      });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Серебряный/i)).toBeInTheDocument());
    expect(document.body.textContent).not.toContain('👤');
  });

  it('shows a formatted date for each tier history entry', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockResolvedValueOnce({
        data: {
          results: [
            {
              id: 14,
              old_tier: 'SILVER',
              old_tier_display: 'Серебряный',
              new_tier: 'GOLD',
              new_tier_display: 'Золотой тест',
              changed_by: null,
              changed_at: '2026-03-15T08:00:00Z',
            },
          ],
        },
      });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Золотой тест/i)).toBeInTheDocument());
    expect(document.body.textContent).toMatch(/2026/);
  });

  it('renders multiple tier history entries', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockResolvedValueOnce({
        data: {
          results: [
            {
              id: 20,
              old_tier: 'RETAIL',
              old_tier_display: 'Розничный',
              new_tier: 'BRONZE',
              new_tier_display: 'Бронзовый',
              changed_by: 'admin',
              changed_at: '2026-01-10T10:00:00Z',
            },
            {
              id: 21,
              old_tier: 'BRONZE',
              old_tier_display: 'Бронзовый',
              new_tier: 'SILVER',
              new_tier_display: 'Серебряный',
              changed_by: 'supervisor',
              changed_at: '2026-02-15T11:00:00Z',
            },
          ],
        },
      });
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/admin/i)).toBeInTheDocument());
    expect(screen.getByText(/supervisor/i)).toBeInTheDocument();
  });

  it('dashboard still renders when tier history API fails', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockRejectedValueOnce(new Error('Network error'));
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('B2B-кабинет')).toBeInTheDocument());
    expect(screen.getByText('ООО Тест')).toBeInTheDocument();
  });

  it('shows empty tier history state when tier history API fails', async () => {
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockRejectedValueOnce(new Error('Network error'));
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() =>
      expect(
        screen.getByText(/История изменений ценового тира пока пуста/i),
      ).toBeInTheDocument(),
    );
  });

  it('does not call toast.error when tier history API fails', async () => {
    const toast = await import('react-hot-toast');
    mockGet
      .mockResolvedValueOnce({ data: baseDashboard })
      .mockRejectedValueOnce(new Error('Network error'));
    render(<MemoryRouter><B2BDashboardPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('B2B-кабинет')).toBeInTheDocument());
    expect(toast.default.error).not.toHaveBeenCalled();
  });
});
