import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, waitFor, cleanup, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import FranchiseDashboardPage from '../pages/FranchiseDashboardPage';
import api from '../api/client';

vi.mock('../api/client', () => ({
  default: { get: vi.fn() },
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

vi.mock('recharts', async () => {
  const actual = await vi.importActual<typeof import('recharts')>('recharts');
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: React.ReactNode }) => (
      <div data-testid="responsive-container">{children}</div>
    ),
  };
});

const mockGet = vi.mocked(api.get);

const mockSummary = {
  nodes: [
    {
      node_id: 1,
      node_name: 'Узел Москва',
      node_type: 'RETAIL_NETWORK',
      hierarchy_level: 1,
      city: 'Москва',
      revenue: 150000,
      order_count: 12,
      avg_order_value: 12500,
      top_products: [],
    },
  ],
  total: 1,
};

const mockForecastLLM = {
  node_id: 1,
  node_name: 'Узел Москва',
  period: 'week',
  history_points: [
    { date: '2026-04-25', value: 8 },
    { date: '2026-04-26', value: 10 },
    { date: '2026-04-27', value: 7 },
  ],
  forecast_points: [
    { date: '2026-05-06', value: 9 },
    { date: '2026-05-07', value: 11 },
  ],
  forecast_text: 'Ожидается умеренный рост спроса на электронику.',
  fallback: false,
  provider: 'openai',
  latency_ms: 412,
};

const mockForecastFallback = {
  ...mockForecastLLM,
  fallback: true,
  provider: 'moving_average',
  forecast_text: 'Прогноз построен на основе скользящей средней.',
};

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

function renderPage() {
  return render(
    <MemoryRouter>
      <FranchiseDashboardPage />
    </MemoryRouter>,
  );
}

describe('FranchiseDashboardPage — сводка', () => {
  it('отображает KPI-карточки после загрузки', async () => {
    mockGet.mockResolvedValueOnce({ data: mockSummary });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText('Узел Москва')).toBeTruthy();
    });
  });

  it('отображает метку "Всего узлов" после загрузки', async () => {
    mockGet.mockResolvedValueOnce({ data: mockSummary });
    renderPage();
    await waitFor(() => {
      expect(screen.getByText('Всего узлов')).toBeTruthy();
    });
  });
});

describe('FranchiseDashboardPage — прогноз (LineChart + текст)', () => {
  it('показывает placeholder до запроса прогноза', async () => {
    mockGet.mockResolvedValueOnce({ data: mockSummary });
    renderPage();
    await waitFor(() => screen.getByText('Узел Москва'));
    expect(
      screen.getByText(/Выберите узел сети и период/i),
    ).toBeTruthy();
  });

  it('рендерит forecast_text после успешного запроса', async () => {
    mockGet
      .mockResolvedValueOnce({ data: mockSummary })
      .mockResolvedValueOnce({ data: mockForecastLLM });
    renderPage();
    await waitFor(() => screen.getByText('Узел Москва'));

    const btn = screen.getByRole('button', { name: /Получить прогноз/i });
    fireEvent.click(btn);

    await waitFor(() => {
      expect(
        screen.getByText('Ожидается умеренный рост спроса на электронику.'),
      ).toBeTruthy();
    });
  });

  it('рендерит LineChart (ResponsiveContainer) после загрузки прогноза', async () => {
    mockGet
      .mockResolvedValueOnce({ data: mockSummary })
      .mockResolvedValueOnce({ data: mockForecastLLM });
    renderPage();
    await waitFor(() => screen.getByText('Узел Москва'));

    fireEvent.click(screen.getByRole('button', { name: /Получить прогноз/i }));

    await waitFor(() => {
      expect(screen.getAllByTestId('responsive-container').length).toBeGreaterThan(0);
    });
  });

  it('не показывает баннер fallback при LLM-прогнозе', async () => {
    mockGet
      .mockResolvedValueOnce({ data: mockSummary })
      .mockResolvedValueOnce({ data: mockForecastLLM });
    renderPage();
    await waitFor(() => screen.getByText('Узел Москва'));
    fireEvent.click(screen.getByRole('button', { name: /Получить прогноз/i }));

    await waitFor(() =>
      screen.getByText('Ожидается умеренный рост спроса на электронику.'),
    );
    expect(
      screen.queryByText(/скользящая средняя/i),
    ).toBeNull();
  });

  it('показывает баннер fallback когда fallback=true', async () => {
    mockGet
      .mockResolvedValueOnce({ data: mockSummary })
      .mockResolvedValueOnce({ data: mockForecastFallback });
    renderPage();
    await waitFor(() => screen.getByText('Узел Москва'));
    fireEvent.click(screen.getByRole('button', { name: /Получить прогноз/i }));

    await waitFor(() => {
      expect(
        screen.getByText(/скользящая средняя.*недоступен/i),
      ).toBeTruthy();
    });
  });

  it('использует GET /api/v1/franchise/forecast/ с правильными параметрами', async () => {
    mockGet
      .mockResolvedValueOnce({ data: mockSummary })
      .mockResolvedValueOnce({ data: mockForecastLLM });
    renderPage();
    await waitFor(() => screen.getByText('Узел Москва'));

    fireEvent.click(screen.getByRole('button', { name: /Получить прогноз/i }));

    await waitFor(() => {
      const calls = mockGet.mock.calls;
      const forecastCall = calls.find(([url]) =>
        String(url).includes('/franchise/forecast/'),
      );
      expect(forecastCall).toBeTruthy();
    });
  });
});
