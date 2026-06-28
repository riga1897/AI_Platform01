import { describe, it, expect, afterEach, vi, beforeEach } from 'vitest';
import { render, screen, cleanup, waitFor, fireEvent } from '@testing-library/react';
import { MemoryRouter, Routes, Route } from 'react-router-dom';
import { isUserAdminOrEmployee, buildNavGroups } from '../layouts/navHelpers';

vi.mock('../api/client', () => {
  const get = vi.fn();
  return {
    default: { get, post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
    tokenStorage: {
      getAccess: () => localStorage.getItem('en_access'),
      getRefresh: () => localStorage.getItem('en_refresh'),
      set: (a: string, r: string) => {
        localStorage.setItem('en_access', a);
        localStorage.setItem('en_refresh', r);
      },
      clear: () => {
        localStorage.removeItem('en_access');
        localStorage.removeItem('en_refresh');
      },
    },
  };
});

vi.mock('react-hot-toast', () => ({
  default: { success: vi.fn(), error: vi.fn() },
}));

import api from '../api/client';
import DemandSignalsPage from '../pages/DemandSignalsPage';
import EmployeeRoute from '../routes/EmployeeRoute';
import { AuthProvider } from '../auth/AuthContext';

const mockedGet = api.get as unknown as ReturnType<typeof vi.fn>;

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  localStorage.clear();
});

describe('isUserAdminOrEmployee', () => {
  it('false for null and CUSTOMER', () => {
    expect(isUserAdminOrEmployee(null)).toBe(false);
    expect(isUserAdminOrEmployee({ account_type: 'CUSTOMER' })).toBe(false);
    expect(isUserAdminOrEmployee({ account_type: 'B2B' })).toBe(false);
  });

  it('true for EMPLOYEE / ADMIN / is_staff / is_admin', () => {
    expect(isUserAdminOrEmployee({ account_type: 'EMPLOYEE' })).toBe(true);
    expect(isUserAdminOrEmployee({ account_type: 'ADMIN' })).toBe(true);
    expect(isUserAdminOrEmployee({ is_staff: true })).toBe(true);
    expect(isUserAdminOrEmployee({ is_admin: true })).toBe(true);
  });
});

/** Пункт ведёт на DemandSignalsPage; canonical ops-path — /ops/demand. */
const DEMAND_NAV_LABEL = 'Прогноз спроса';

describe('buildNavGroups — прогноз спроса (/ops/demand)', () => {
  it('hides demand nav item for CUSTOMER', () => {
    const labels = buildNavGroups({ account_type: 'CUSTOMER' }, true, 'ops')
      .flatMap((g) => g.items.map((i: any) => i.label));
    expect(labels).not.toContain(DEMAND_NAV_LABEL);
  });

  it('hides demand nav item for null user', () => {
    const labels = buildNavGroups(null, true, 'ops').flatMap((g) => g.items.map((i: any) => i.label));
    expect(labels).not.toContain(DEMAND_NAV_LABEL);
  });

  it('shows demand nav item for EMPLOYEE', () => {
    const groups = buildNavGroups({ account_type: 'EMPLOYEE' }, true, 'ops');
    const ops = groups.find((g) => g.title === 'Операционная панель');
    expect(ops).toBeDefined();
    const item = ops!.items.find((i: any) => i.label === DEMAND_NAV_LABEL) as any;
    expect(item).toBeDefined();
    expect(item.to).toBe('/ops/demand');
  });

  it('shows demand nav item for is_staff admin', () => {
    const labels = buildNavGroups({ is_staff: true }, true, 'ops').flatMap((g) =>
      g.items.map((i: any) => i.label),
    );
    expect(labels).toContain(DEMAND_NAV_LABEL);
  });
});

const SAMPLE_RESPONSE = {
  results: [
    {
      product_id: 1,
      product_name: 'iPhone 16',
      matched_users: 7,
      high_priority_share: 0.5,
      avg_target_price: 100000,
      currency: 'RUB',
      cities: ['Москва', 'Казань'],
      window_days: 30,
    },
  ],
  total: 1,
  window_days: 30,
  min_count: 5,
  unmatched_items_count: 3,
};

describe('DemandSignalsPage', () => {
  beforeEach(() => {
    mockedGet.mockReset();
  });

  it('загружает и отображает таблицу', async () => {
    mockedGet.mockResolvedValue({ data: SAMPLE_RESPONSE });
    render(
      <MemoryRouter>
        <DemandSignalsPage />
      </MemoryRouter>,
    );
    await waitFor(() => expect(screen.getByText('iPhone 16')).toBeInTheDocument());
    expect(screen.getByText('7')).toBeInTheDocument();
    expect(screen.getByText('50%')).toBeInTheDocument();
    expect(screen.getByText(/3 позиций без привязки/)).toBeInTheDocument();
  });

  it('показывает сообщение при ошибке', async () => {
    mockedGet.mockRejectedValue(new Error('boom'));
    render(
      <MemoryRouter>
        <DemandSignalsPage />
      </MemoryRouter>,
    );
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('Не удалось загрузить'),
    );
  });

  it('пустое состояние подсказывает про k-anonymity', async () => {
    mockedGet.mockResolvedValue({
      data: { ...SAMPLE_RESPONSE, results: [], total: 0, unmatched_items_count: 0 },
    });
    render(
      <MemoryRouter>
        <DemandSignalsPage />
      </MemoryRouter>,
    );
    await waitFor(() =>
      expect(screen.getByText(/Пока нет агрегатов/)).toBeInTheDocument(),
    );
    expect(screen.getByText(/≥5 пользователей/)).toBeInTheDocument();
  });

  it('смена окна перезапрашивает API с новым window_days', async () => {
    mockedGet.mockResolvedValue({ data: SAMPLE_RESPONSE });
    render(
      <MemoryRouter>
        <DemandSignalsPage />
      </MemoryRouter>,
    );
    await waitFor(() => expect(mockedGet).toHaveBeenCalledTimes(1));
    expect(mockedGet).toHaveBeenLastCalledWith(
      '/api/v1/analytics/demand-signals/',
      { params: { window_days: 30 } },
    );

    const select = screen.getByLabelText('Окно агрегации') as HTMLSelectElement;
    fireEvent.change(select, { target: { value: '90' } });

    await waitFor(() => expect(mockedGet).toHaveBeenCalledTimes(2));
    expect(mockedGet).toHaveBeenLastCalledWith(
      '/api/v1/analytics/demand-signals/',
      { params: { window_days: 90 } },
    );
  });
});

describe('EmployeeRoute guard', () => {
  function renderWithUser(userResponse: any | null) {
    if (userResponse) {
      localStorage.setItem('en_access', 'fake-token');
      mockedGet.mockImplementation((url: string) => {
        if (url === '/auth/user/') return Promise.resolve({ data: userResponse });
        return Promise.resolve({ data: SAMPLE_RESPONSE });
      });
    } else {
      mockedGet.mockResolvedValue({ data: SAMPLE_RESPONSE });
    }
    return render(
      <AuthProvider>
        <MemoryRouter initialEntries={['/admin/demand']}>
          <Routes>
            <Route
              path="/admin/demand"
              element={
                <EmployeeRoute>
                  <div>SECRET_DEMAND_PAGE</div>
                </EmployeeRoute>
              }
            />
            <Route path="/login" element={<div>LOGIN_PAGE</div>} />
          </Routes>
        </MemoryRouter>
      </AuthProvider>,
    );
  }

  it('CUSTOMER получает 403 на прямом переходе /admin/demand', async () => {
    renderWithUser({ pk: 1, email: 'c@x', account_type: 'CUSTOMER' });
    await waitFor(() =>
      expect(screen.getByRole('alert')).toHaveTextContent('403'),
    );
    expect(screen.queryByText('SECRET_DEMAND_PAGE')).not.toBeInTheDocument();
  });

  it('EMPLOYEE получает доступ к защищённому контенту', async () => {
    renderWithUser({ pk: 1, email: 'e@x', account_type: 'EMPLOYEE' });
    await waitFor(() =>
      expect(screen.getByText('SECRET_DEMAND_PAGE')).toBeInTheDocument(),
    );
  });

  it('Аноним редиректится на /login', async () => {
    renderWithUser(null);
    await waitFor(() => expect(screen.getByText('LOGIN_PAGE')).toBeInTheDocument());
  });
});
