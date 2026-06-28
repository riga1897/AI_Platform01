import { afterEach, describe, it, expect, vi, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import MarketplacesPage from '../pages/MarketplacesPage';
import api from '../api/client';
import toast from 'react-hot-toast';

afterEach(() => cleanup());

const mockConfigured = [
  { marketplace_id: 'wb', name: 'Wildberries', token_set: true },
  { marketplace_id: 'ozon', name: 'Ozon', token_set: false },
  { marketplace_id: 'yandex_market', name: 'Яндекс.Маркет', token_set: false },
  { marketplace_id: 'megamarket', name: 'Мегамаркет', token_set: false },
  { marketplace_id: 'aliexpress', name: 'AliExpress', token_set: false },
  { marketplace_id: 'avito', name: 'Авито', token_set: false },
  { marketplace_id: 'kazan_express', name: 'KazanExpress', token_set: false },
];

const mockSyncLogs = [
  {
    id: 1,
    marketplace: 'wb',
    status: 'success',
    imported_count: 42,
    error_count: 0,
    message: '',
    created_at: '2026-05-06T10:00:00Z',
  },
  {
    id: 2,
    marketplace: 'wb',
    status: 'partial',
    imported_count: 10,
    error_count: 3,
    message: 'Некоторые товары пропущены',
    created_at: '2026-05-05T08:00:00Z',
  },
];

const mockSnapshots = [
  {
    id: 1,
    marketplace: 'wb',
    sku: 'WB-12345',
    name: 'Смартфон Тест',
    brand: 'TestBrand',
    query: 'смартфон',
    price: '29999.00',
    price_original: '34999.00',
    rating: 4.5,
    reviews_count: 120,
    url: 'https://wb.ru/catalog/12345',
    timestamp: '2026-05-06T10:00:00Z',
  },
];

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn((url: string) => {
      if (url.includes('configured')) {
        return Promise.resolve({ data: mockConfigured });
      }
      if (url.includes('sync-logs')) {
        return Promise.resolve({ data: { results: mockSyncLogs } });
      }
      if (url.includes('price-snapshots')) {
        return Promise.resolve({ data: { results: mockSnapshots } });
      }
      return Promise.resolve({ data: [] });
    }),
    post: vi.fn(() =>
      Promise.resolve({
        data: {
          id: 10,
          marketplace: 'wb',
          status: 'success',
          imported_count: 25,
          error_count: 0,
          message: '',
          created_at: '2026-05-06T11:00:00Z',
        },
      }),
    ),
  },
}));

let mockUserAccountType = 'EMPLOYEE';

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    user: {
      email: 'emp@test.com',
      account_type: mockUserAccountType,
      is_admin: false,
      is_staff: false,
    },
    logout: vi.fn(),
  }),
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const mockedGet = vi.mocked(api.get);
const mockedPost = vi.mocked(api.post);
const mockedToastSuccess = vi.mocked(toast.success);
const mockedToastError = vi.mocked(toast.error);

function renderPage() {
  return render(
    <MemoryRouter>
      <MarketplacesPage />
    </MemoryRouter>,
  );
}

describe('MarketplacesPage — employee access', () => {
  beforeEach(() => {
    mockUserAccountType = 'EMPLOYEE';
    vi.clearAllMocks();
  });

  it('renders the page title', () => {
    renderPage();
    expect(screen.getByText(/Хаб маркетплейсов/i)).toBeDefined();
  });

  it('renders tab buttons (Статус, Цены, Логи)', () => {
    renderPage();
    const buttons = screen.getAllByRole('button');
    const labels = buttons.map((b) => b.textContent ?? '');
    expect(labels.some((l) => /^Статус$/i.test(l))).toBe(true);
    expect(labels.some((l) => /^Цены$/i.test(l))).toBe(true);
    expect(labels.some((l) => /Логи импорта/i.test(l))).toBe(true);
  });

  it('shows all marketplace names after data loads', async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getAllByText(/Wildberries/i).length).toBeGreaterThan(0);
    });
    expect(screen.getAllByText(/Ozon/i).length).toBeGreaterThan(0);
  });

  it('shows import section by default (Статус tab active)', () => {
    renderPage();
    expect(screen.getByText(/Импорт товаров/i)).toBeDefined();
  });

  it('calls GET /api/v1/marketplace/configured/ on mount', async () => {
    renderPage();
    await waitFor(() => {
      expect(mockedGet).toHaveBeenCalledWith(
        expect.stringContaining('/api/v1/marketplace/configured/'),
      );
    });
  });

  it('import button calls POST /api/v1/marketplace/import/ and shows success toast', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Wildberries/i));

    const importBtn = screen.getAllByRole('button').find(
      (b) => /Запустить импорт/i.test(b.textContent ?? ''),
    );
    expect(importBtn).toBeDefined();
    fireEvent.click(importBtn!);

    await waitFor(() => {
      expect(mockedPost).toHaveBeenCalledWith(
        '/api/v1/marketplace/import/',
        expect.objectContaining({ marketplace: 'wb' }),
      );
    });
    await waitFor(() => {
      expect(mockedToastSuccess).toHaveBeenCalledWith(
        expect.stringMatching(/Импортировано 25/i),
      );
    });
  });

  it('shows import result stats after successful import', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Wildberries/i));

    const importBtn = screen.getAllByRole('button').find(
      (b) => /Запустить импорт/i.test(b.textContent ?? ''),
    );
    fireEvent.click(importBtn!);

    await waitFor(() => {
      expect(screen.getByText(/Импортировано:/)).toBeDefined();
    });
    expect(screen.getByText('25')).toBeDefined();
  });

  it('import button is disabled when token_set is false (Ozon)', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Ozon/i));

    const ozonTab = screen.getAllByRole('button').find(
      (b) => /^Ozon$/i.test(b.textContent ?? ''),
    );
    expect(ozonTab).toBeDefined();
    fireEvent.click(ozonTab!);

    await waitFor(() => {
      const importBtn = screen.getAllByRole('button').find(
        (b) => /Запустить импорт/i.test(b.textContent ?? ''),
      );
      expect(importBtn).toBeDefined();
      expect((importBtn as HTMLButtonElement).disabled).toBe(true);
    });
  });

  it('shows token-missing warning banner for unconfigured marketplace', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Ozon/i));

    const ozonTab = screen.getAllByRole('button').find(
      (b) => /^Ozon$/i.test(b.textContent ?? ''),
    );
    fireEvent.click(ozonTab!);

    await waitFor(() => {
      expect(screen.getByText(/не настроен/i)).toBeDefined();
    });
  });

  it('renders price check section with select + inputs after clicking Цены tab', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Wildberries/i));
    const pricesBtn = screen.getAllByRole('button').find((b) => /^Цены$/i.test(b.textContent ?? ''));
    expect(pricesBtn).toBeDefined();
    fireEvent.click(pricesBtn!);
    expect(document.querySelectorAll('select').length).toBeGreaterThan(0);
    expect(document.querySelectorAll('input[type="text"]').length).toBeGreaterThan(0);
    expect(document.querySelectorAll('input[type="number"]').length).toBeGreaterThan(0);
  });

  it('renders Мониторинг цен heading inside Цены tab', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Wildberries/i));
    const pricesBtn = screen.getAllByRole('button').find((b) => /^Цены$/i.test(b.textContent ?? ''));
    fireEvent.click(pricesBtn!);
    expect(screen.getAllByText(/Мониторинг цен/i).length).toBeGreaterThan(0);
  });

  it('price check shows toast.error when query is empty', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Wildberries/i));

    const pricesBtn = screen.getAllByRole('button').find((b) => /^Цены$/i.test(b.textContent ?? ''));
    fireEvent.click(pricesBtn!);

    const searchBtn = screen.getAllByRole('button').find((b) => /^Искать$/i.test(b.textContent ?? ''));
    expect(searchBtn).toBeDefined();
    fireEvent.click(searchBtn!);

    expect(mockedToastError).toHaveBeenCalledWith(expect.stringMatching(/поисковый запрос/i));
    expect(mockedPost).not.toHaveBeenCalled();
  });

  it('price check calls POST /check-prices/ and renders snapshot table with product data', async () => {
    mockedPost.mockResolvedValueOnce({ data: { marketplace: 'wb', saved: 1 } } as never);

    renderPage();
    await waitFor(() => screen.getAllByText(/Wildberries/i));

    const pricesBtn = screen.getAllByRole('button').find((b) => /^Цены$/i.test(b.textContent ?? ''));
    fireEvent.click(pricesBtn!);

    const queryInput = document.querySelector('input[type="text"]') as HTMLInputElement;
    fireEvent.change(queryInput, { target: { value: 'смартфон' } });

    const searchBtn = screen.getAllByRole('button').find((b) => /^Искать$/i.test(b.textContent ?? ''));
    fireEvent.click(searchBtn!);

    await waitFor(() => {
      expect(mockedPost).toHaveBeenCalledWith(
        '/api/v1/marketplace/check-prices/',
        expect.objectContaining({ query: 'смартфон' }),
      );
    });

    await waitFor(() => {
      expect(screen.getByText('Смартфон Тест')).toBeDefined();
      expect(screen.getByText('TestBrand')).toBeDefined();
    });
  });

  it('sync logs tab shows table with status values and aggregate stats', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Wildberries/i));

    const logsBtn = screen.getAllByRole('button').find((b) => /Логи импорта/i.test(b.textContent ?? ''));
    expect(logsBtn).toBeDefined();
    fireEvent.click(logsBtn!);

    await waitFor(() => {
      expect(screen.getByText('success')).toBeDefined();
      expect(screen.getByText('partial')).toBeDefined();
    });

    expect(screen.getByText('42')).toBeDefined();
    expect(screen.getByText('Некоторые товары пропущены')).toBeDefined();
    expect(screen.getByText(/Итого по/i)).toBeDefined();
  });

  it('sync logs shows Обновить button', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Wildberries/i));

    const logsBtn = screen.getAllByRole('button').find((b) => /Логи импорта/i.test(b.textContent ?? ''));
    fireEvent.click(logsBtn!);

    await waitFor(() => {
      const refreshBtn = screen.getAllByRole('button').find((b) => /Обновить/i.test(b.textContent ?? ''));
      expect(refreshBtn).toBeDefined();
    });
  });

  it('logs auto-refresh after import: GET sync-logs called again after import completes', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Wildberries/i));

    const callsBefore = mockedGet.mock.calls.filter((c) =>
      typeof c[0] === 'string' && (c[0] as string).includes('sync-logs'),
    ).length;

    const logsTab = screen.getAllByRole('button').find((b) => /Логи импорта/i.test(b.textContent ?? ''));
    fireEvent.click(logsTab!);
    await waitFor(() => screen.getByText('success'));

    const statusTab = screen.getAllByRole('button').find((b) => /^Статус$/i.test(b.textContent ?? ''));
    fireEvent.click(statusTab!);

    const importBtn = await waitFor(() => {
      const btn = screen.getAllByRole('button').find(
        (b) => /Запустить импорт/i.test(b.textContent ?? ''),
      );
      expect(btn).toBeDefined();
      return btn!;
    });
    fireEvent.click(importBtn);
    await waitFor(() => expect(mockedPost).toHaveBeenCalled());

    const logsTab2 = screen.getAllByRole('button').find((b) => /Логи импорта/i.test(b.textContent ?? ''));
    fireEvent.click(logsTab2!);

    await waitFor(() => {
      const callsAfter = mockedGet.mock.calls.filter((c) =>
        typeof c[0] === 'string' && (c[0] as string).includes('sync-logs'),
      ).length;
      expect(callsAfter).toBeGreaterThan(callsBefore);
    });
  });

  it('prices tab preloads recent snapshots on mount without search', async () => {
    renderPage();
    await waitFor(() => screen.getAllByText(/Wildberries/i));

    const pricesBtn = screen.getAllByRole('button').find((b) => /^Цены$/i.test(b.textContent ?? ''));
    fireEvent.click(pricesBtn!);

    await waitFor(() => {
      expect(mockedGet).toHaveBeenCalledWith(
        expect.stringContaining('/api/v1/marketplace/price-snapshots/'),
      );
    });

    await waitFor(() => {
      expect(screen.getByText('Смартфон Тест')).toBeDefined();
    });
  });
});

describe('MarketplacesPage — non-employee access denied', () => {
  beforeEach(() => {
    mockUserAccountType = 'CUSTOMER';
    vi.clearAllMocks();
  });

  afterEach(() => {
    mockUserAccountType = 'EMPLOYEE';
  });

  it('shows access-denied message for CUSTOMER user', () => {
    renderPage();
    expect(screen.getByText(/Доступно только сотрудникам и администраторам/i)).toBeDefined();
  });

  it('does not render marketplace tab buttons for CUSTOMER user', () => {
    renderPage();
    const buttons = screen.queryAllByRole('button');
    const labels = buttons.map((b) => b.textContent ?? '');
    expect(labels.some((l) => /^Статус$/i.test(l))).toBe(false);
    expect(labels.some((l) => /Запустить импорт/i.test(l))).toBe(false);
  });
});
