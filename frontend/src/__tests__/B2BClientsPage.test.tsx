import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup, act } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import B2BClientsPage from '../pages/B2BClientsPage';
import api from '../api/client';

vi.mock('../api/client', () => ({
  default: { get: vi.fn(), patch: vi.fn() },
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const mockGet = vi.mocked(api.get);

const makeClient = (overrides = {}) => ({
  id: 1,
  name: 'ООО Тест',
  inn: '1234567890',
  price_tier: 'GOLD',
  price_tier_display: 'Золото (−15%)',
  discount_percent: 15,
  members_count: 3,
  is_active: true,
  ...overrides,
});

const emptyPage = { data: { results: [], count: 0 } };
const onePage = (clients: ReturnType<typeof makeClient>[]) => ({ data: { results: clients, count: clients.length } });

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.useRealTimers();
});

describe('B2BClientsPage — filter UI', () => {
  it('renders search input with correct placeholder', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    expect(screen.getByPlaceholderText(/Поиск по названию/i)).toBeInTheDocument();
  });

  it('renders all tier filter pills', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    expect(screen.getByRole('button', { name: 'Все тиры' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Розничный' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Бронза' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Серебро' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Золото' })).toBeInTheDocument();
  });

  it('renders all activity filter pills', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    expect(screen.getByRole('button', { name: 'Все' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Активные' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Неактивные' })).toBeInTheDocument();
  });

  it('renders client list after load', async () => {
    mockGet.mockResolvedValue(onePage([makeClient()]));
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('ООО Тест')).toBeInTheDocument());
  });

  it('shows loading state initially', () => {
    mockGet.mockReturnValue(new Promise(() => {}));
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    expect(screen.getByText(/Загрузка клиентов/i)).toBeInTheDocument();
  });

  it('shows empty state when no clients match filters', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    await waitFor(() =>
      expect(screen.getByText(/B2B-организации появятся здесь/i)).toBeInTheDocument(),
    );
  });
});

describe('B2BClientsPage — search input updates URL and triggers API call', () => {
  beforeEach(() => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
  });

  it('typing in search box calls API with ?search= after debounce', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);

    const input = screen.getByPlaceholderText(/Поиск по названию/i);

    act(() => {
      fireEvent.change(input, { target: { value: 'Акме' } });
      vi.advanceTimersByTime(300);
    });

    await act(async () => {});

    const calls = mockGet.mock.calls;
    const searchCall = calls.find(
      ([url, config]) =>
        url === '/api/v1/b2b/clients/' &&
        (config as { params: Record<string, string> })?.params?.search === 'Акме',
    );
    expect(searchCall).toBeDefined();
  });

  it('clears search param when input is cleared', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);

    const input = screen.getByPlaceholderText(/Поиск по названию/i);

    act(() => {
      fireEvent.change(input, { target: { value: 'Акме' } });
      vi.advanceTimersByTime(300);
    });
    await act(async () => {});

    act(() => {
      fireEvent.change(input, { target: { value: '' } });
      vi.advanceTimersByTime(300);
    });
    await act(async () => {});

    const calls = mockGet.mock.calls;
    const clearCall = calls.find(([url, config]) => {
      const params = (config as { params?: Record<string, string> })?.params ?? {};
      return url === '/api/v1/b2b/clients/' && !params.search;
    });
    expect(clearCall).toBeDefined();
  });
});

describe('B2BClientsPage — tier pill sets ?price_tier= and re-fetches', () => {
  it('clicking Бронза pill triggers API call with price_tier=BRONZE', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: 'Бронза' }));

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const tierCall = calls.find(
        ([url, config]) =>
          url === '/api/v1/b2b/clients/' &&
          (config as { params: Record<string, string> })?.params?.price_tier === 'BRONZE',
      );
      expect(tierCall).toBeDefined();
    });
  });

  it('clicking Серебро pill triggers API call with price_tier=SILVER', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: 'Серебро' }));

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const tierCall = calls.find(
        ([url, config]) =>
          url === '/api/v1/b2b/clients/' &&
          (config as { params: Record<string, string> })?.params?.price_tier === 'SILVER',
      );
      expect(tierCall).toBeDefined();
    });
  });

  it('clicking Золото pill triggers API call with price_tier=GOLD', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: 'Золото' }));

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const tierCall = calls.find(
        ([url, config]) =>
          url === '/api/v1/b2b/clients/' &&
          (config as { params: Record<string, string> })?.params?.price_tier === 'GOLD',
      );
      expect(tierCall).toBeDefined();
    });
  });

  it('clicking Все тиры pill removes price_tier from API call', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(
      <MemoryRouter initialEntries={['/?price_tier=BRONZE']}>
        <B2BClientsPage />
      </MemoryRouter>,
    );
    await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: 'Все тиры' }));

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const clearCall = calls.find(([url, config]) => {
        const params = (config as { params?: Record<string, string> })?.params ?? {};
        return url === '/api/v1/b2b/clients/' && !params.price_tier;
      });
      expect(clearCall).toBeDefined();
    });
  });
});

describe('B2BClientsPage — activity pill sets ?is_active= and re-fetches', () => {
  it('clicking Активные pill triggers API call with is_active=true', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: 'Активные' }));

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const activeCall = calls.find(
        ([url, config]) =>
          url === '/api/v1/b2b/clients/' &&
          (config as { params: Record<string, string> })?.params?.is_active === 'true',
      );
      expect(activeCall).toBeDefined();
    });
  });

  it('clicking Неактивные pill triggers API call with is_active=false', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(<MemoryRouter><B2BClientsPage /></MemoryRouter>);
    await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: 'Неактивные' }));

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const inactiveCall = calls.find(
        ([url, config]) =>
          url === '/api/v1/b2b/clients/' &&
          (config as { params: Record<string, string> })?.params?.is_active === 'false',
      );
      expect(inactiveCall).toBeDefined();
    });
  });

  it('clicking Все activity pill removes is_active from API call', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(
      <MemoryRouter initialEntries={['/?is_active=true']}>
        <B2BClientsPage />
      </MemoryRouter>,
    );
    await waitFor(() => expect(mockGet).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: 'Все' }));

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const clearCall = calls.find(([url, config]) => {
        const params = (config as { params?: Record<string, string> })?.params ?? {};
        return url === '/api/v1/b2b/clients/' && !params.is_active;
      });
      expect(clearCall).toBeDefined();
    });
  });
});

describe('B2BClientsPage — URL params pre-populate filter state on mount', () => {
  it('reads ?search= from URL and calls API with that search param', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(
      <MemoryRouter initialEntries={['/?search=Рога']}>
        <B2BClientsPage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const matched = calls.find(
        ([url, config]) =>
          url === '/api/v1/b2b/clients/' &&
          (config as { params: Record<string, string> })?.params?.search === 'Рога',
      );
      expect(matched).toBeDefined();
    });
  });

  it('reads ?price_tier= from URL and calls API with that tier param', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(
      <MemoryRouter initialEntries={['/?price_tier=SILVER']}>
        <B2BClientsPage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const matched = calls.find(
        ([url, config]) =>
          url === '/api/v1/b2b/clients/' &&
          (config as { params: Record<string, string> })?.params?.price_tier === 'SILVER',
      );
      expect(matched).toBeDefined();
    });
  });

  it('reads ?is_active= from URL and calls API with that activity param', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(
      <MemoryRouter initialEntries={['/?is_active=false']}>
        <B2BClientsPage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const matched = calls.find(
        ([url, config]) =>
          url === '/api/v1/b2b/clients/' &&
          (config as { params: Record<string, string> })?.params?.is_active === 'false',
      );
      expect(matched).toBeDefined();
    });
  });

  it('reads combined ?search=&price_tier=&is_active= params from URL on mount', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(
      <MemoryRouter initialEntries={['/?search=Акме&price_tier=GOLD&is_active=true']}>
        <B2BClientsPage />
      </MemoryRouter>,
    );

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const matched = calls.find(([url, config]) => {
        const params = (config as { params: Record<string, string> })?.params ?? {};
        return (
          url === '/api/v1/b2b/clients/' &&
          params.search === 'Акме' &&
          params.price_tier === 'GOLD' &&
          params.is_active === 'true'
        );
      });
      expect(matched).toBeDefined();
    });
  });

  it('pre-fills search input value from ?search= URL param', async () => {
    mockGet.mockResolvedValue(emptyPage);
    render(
      <MemoryRouter initialEntries={['/?search=Рога']}>
        <B2BClientsPage />
      </MemoryRouter>,
    );

    const input = screen.getByPlaceholderText(/Поиск по названию/i) as HTMLInputElement;
    expect(input.value).toBe('Рога');
  });
});
