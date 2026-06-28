/**
 * Vitest tests for BusinessMetaPanel and its integration in AIChatWidget.
 *
 * Coverage:
 * - BusinessMetaPanel renders all enterprise indicator sections
 * - Confidence color/label changes by level (high/medium/low)
 * - Coverage bar reflects the coverage_score
 * - Available and missing domain tags are rendered
 * - Procurement readiness badge reflects the procurement_ready flag
 * - RFQ recommended badge appears when rfq_recommended=true
 * - Honesty notice appears only when coverage_score < 0.7
 * - Missing domains section is shown when missing_domains is non-empty (honesty-first)
 * - AIChatWidget renders BusinessMetaPanel when API response includes business_meta
 * - AIChatWidget does NOT render BusinessMetaPanel when business_meta is absent
 */

import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor, act, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import BusinessMetaPanel from '../components/BusinessMetaPanel';
import type { BusinessMeta } from '../components/BusinessMetaPanel';

(Element.prototype as any).scrollIntoView = vi.fn();

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

// ---------------------------------------------------------------------------
// BusinessMetaPanel unit tests
// ---------------------------------------------------------------------------

const FULL_META: BusinessMeta = {
  detected_vertical: 'coffee_shop',
  scenario_name: 'Coffee Shop Starter Kit',
  confidence_level: 'medium',
  coverage_score: 0.5,
  available_domains: ['payments', 'inventory'],
  missing_domains: ['security', 'packaging'],
  strict_vertical: true,
  critic_status: 'revise',
  revision_attempted: true,
  procurement_ready: false,
  rfq_recommended: true,
  honesty_notice: 'Честная оценка: текущий инвентарь покрывает сценарий частично. Не хватает: security, packaging.',
};

describe('BusinessMetaPanel — renders enterprise indicator sections', () => {
  it('renders the panel container', () => {
    render(<BusinessMetaPanel meta={FULL_META} />);
    expect(screen.getByTestId('business-meta-panel')).toBeDefined();
  });

  it('shows scenario_name as vertical label', () => {
    render(<BusinessMetaPanel meta={FULL_META} />);
    const el = screen.getByTestId('meta-vertical');
    expect(el.textContent).toContain('Coffee Shop Starter Kit');
  });

  it('shows confidence level with correct label (medium → Средняя)', () => {
    render(<BusinessMetaPanel meta={FULL_META} />);
    const el = screen.getByTestId('meta-confidence');
    expect(el.textContent).toContain('Средняя');
  });

  it('shows confidence HIGH → Высокая', () => {
    render(<BusinessMetaPanel meta={{ ...FULL_META, confidence_level: 'high', coverage_score: 0.9 }} />);
    expect(screen.getByTestId('meta-confidence').textContent).toContain('Высокая');
  });

  it('shows confidence LOW → Низкая', () => {
    render(<BusinessMetaPanel meta={{ ...FULL_META, confidence_level: 'low', coverage_score: 0.1 }} />);
    expect(screen.getByTestId('meta-confidence').textContent).toContain('Низкая');
  });

  it('renders coverage bar fill element', () => {
    render(<BusinessMetaPanel meta={FULL_META} />);
    expect(screen.getByTestId('coverage-bar-fill')).toBeDefined();
  });

  it('renders available domain tags', () => {
    render(<BusinessMetaPanel meta={FULL_META} />);
    expect(screen.getByTestId('meta-available-payments')).toBeDefined();
    expect(screen.getByTestId('meta-available-inventory')).toBeDefined();
  });

  it('renders missing domain tags (honesty-first — must be visible when domains missing)', () => {
    render(<BusinessMetaPanel meta={FULL_META} />);
    expect(screen.getByTestId('meta-missing-security')).toBeDefined();
    expect(screen.getByTestId('meta-missing-packaging')).toBeDefined();
  });

  it('does not render missing section when all domains are available', () => {
    render(
      <BusinessMetaPanel
        meta={{ ...FULL_META, missing_domains: [], available_domains: ['payments', 'inventory', 'security', 'packaging'] }}
      />,
    );
    expect(screen.queryByTestId('meta-missing-security')).toBeNull();
  });

  it('shows ✗ Закупка не готова when procurement_ready=false', () => {
    render(<BusinessMetaPanel meta={FULL_META} />);
    const el = screen.getByTestId('meta-procurement-ready');
    expect(el.textContent).toContain('Закупка не готова');
  });

  it('shows ✓ Закупка готова when procurement_ready=true', () => {
    render(<BusinessMetaPanel meta={{ ...FULL_META, procurement_ready: true }} />);
    const el = screen.getByTestId('meta-procurement-ready');
    expect(el.textContent).toContain('Закупка готова');
  });

  it('shows RFQ badge when rfq_recommended=true', () => {
    render(<BusinessMetaPanel meta={FULL_META} />);
    expect(screen.getByTestId('meta-rfq-recommended')).toBeDefined();
  });

  it('does not render RFQ badge when rfq_recommended=false', () => {
    render(<BusinessMetaPanel meta={{ ...FULL_META, rfq_recommended: false }} />);
    expect(screen.queryByTestId('meta-rfq-recommended')).toBeNull();
  });

  it('shows honesty notice when coverage_score < 0.7', () => {
    render(<BusinessMetaPanel meta={FULL_META} />);
    const el = screen.getByTestId('meta-honesty-notice');
    expect(el.textContent).toContain('Честная оценка');
  });

  it('hides honesty notice when coverage_score >= 0.7', () => {
    render(<BusinessMetaPanel meta={{ ...FULL_META, coverage_score: 0.75, honesty_notice: 'OK notice' }} />);
    expect(screen.queryByTestId('meta-honesty-notice')).toBeNull();
  });

  it('shows revision attempted badge when revision_attempted=true', () => {
    render(<BusinessMetaPanel meta={FULL_META} />);
    expect(document.body.textContent).toContain('Пересобрано');
  });

  it('hides revision badge when revision_attempted=false', () => {
    render(<BusinessMetaPanel meta={{ ...FULL_META, revision_attempted: false }} />);
    expect(document.body.textContent).not.toContain('Пересобрано');
  });

  it('shows Critic OK badge when critic_status=approve', () => {
    render(<BusinessMetaPanel meta={{ ...FULL_META, critic_status: 'approve' }} />);
    expect(document.body.textContent).toContain('Critic: OK');
  });
});

// ---------------------------------------------------------------------------
// AIChatWidget integration: business_meta renders BusinessMetaPanel
// ---------------------------------------------------------------------------

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const mockApiPost = vi.fn();
const mockApiGet = vi.fn();

vi.mock('../api/client', () => ({
  default: {
    get: (...args: unknown[]) => mockApiGet(...args),
    post: (...args: unknown[]) => mockApiPost(...args),
  },
}));

vi.mock('../hooks/usePipelinePolling', () => ({
  usePipelinePolling: vi.fn(),
}));

import AIChatWidget from '../components/AIChatWidget';

function renderShopWidget() {
  return render(
    <MemoryRouter>
      <AIChatWidget context="shop" />
    </MemoryRouter>,
  );
}

function openChat() {
  fireEvent.click(screen.getByLabelText(/Открыть чат/i));
}

async function sendMessage(text: string) {
  const textarea = screen.getByPlaceholderText(/кофейни|задачу|закуп|бизнес/i);
  fireEvent.change(textarea, { target: { value: text } });
  fireEvent.click(screen.getByLabelText(/Отправить/i));
}

const SAMPLE_META: BusinessMeta = {
  detected_vertical: 'coffee_shop',
  scenario_name: 'Coffee Shop Starter Kit',
  confidence_level: 'low',
  coverage_score: 0.25,
  available_domains: ['payments'],
  missing_domains: ['inventory', 'security', 'packaging'],
  strict_vertical: true,
  critic_status: 'revise',
  revision_attempted: false,
  procurement_ready: false,
  rfq_recommended: true,
  honesty_notice: 'Честная оценка: инвентарь покрывает сценарий частично. Не хватает: inventory, security, packaging.',
};

describe('AIChatWidget — рендерит BusinessMetaPanel при наличии business_meta', () => {
  it('показывает business-meta-panel когда API возвращает business_meta', async () => {
    mockApiGet.mockResolvedValue({ data: {} });
    mockApiPost.mockResolvedValue({
      data: {
        answer: 'Вот комплект для кофейни.',
        session_id: 'sess-meta-1',
        products: [],
        business_meta: SAMPLE_META,
      },
    });

    renderShopWidget();
    openChat();

    await act(async () => {
      await sendMessage('Что нужно для открытия кофейни?');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('business-meta-panel')).toBeDefined();
    });
  });

  it('показывает индикатор confidence из business_meta', async () => {
    mockApiGet.mockResolvedValue({ data: {} });
    mockApiPost.mockResolvedValue({
      data: {
        answer: 'Ответ AI.',
        session_id: 'sess-meta-2',
        products: [],
        business_meta: SAMPLE_META,
      },
    });

    renderShopWidget();
    openChat();

    await act(async () => {
      await sendMessage('открыть кофейню');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      const confEl = screen.getByTestId('meta-confidence');
      expect(confEl.textContent).toContain('Низкая');
    });
  });

  it('показывает missing domains для honesty-first UX', async () => {
    mockApiGet.mockResolvedValue({ data: {} });
    mockApiPost.mockResolvedValue({
      data: {
        answer: 'Ответ AI.',
        session_id: 'sess-meta-3',
        products: [],
        business_meta: SAMPLE_META,
      },
    });

    renderShopWidget();
    openChat();

    await act(async () => {
      await sendMessage('открыть кофейню');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('meta-missing-inventory')).toBeDefined();
      expect(screen.getByTestId('meta-missing-security')).toBeDefined();
    });
  });

  it('НЕ показывает business-meta-panel когда API не возвращает business_meta', async () => {
    mockApiGet.mockResolvedValue({ data: {} });
    mockApiPost.mockResolvedValue({
      data: {
        answer: 'Обычный ответ без метаданных.',
        session_id: 'sess-nometa',
        products: [],
      },
    });

    renderShopWidget();
    openChat();

    await act(async () => {
      await sendMessage('что у вас есть?');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.queryByTestId('business-meta-panel')).toBeNull();
    });
  });

  it('показывает honesty_notice при coverage_score < 0.7', async () => {
    mockApiGet.mockResolvedValue({ data: {} });
    mockApiPost.mockResolvedValue({
      data: {
        answer: 'Ответ.',
        session_id: 'sess-meta-4',
        products: [],
        business_meta: SAMPLE_META,
      },
    });

    renderShopWidget();
    openChat();

    await act(async () => {
      await sendMessage('кофейня');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      const notice = screen.getByTestId('meta-honesty-notice');
      expect(notice.textContent).toContain('Честная оценка');
    });
  });

  it('показывает RFQ рекомендован когда rfq_recommended=true', async () => {
    mockApiGet.mockResolvedValue({ data: {} });
    mockApiPost.mockResolvedValue({
      data: {
        answer: 'Ответ.',
        session_id: 'sess-meta-5',
        products: [],
        business_meta: SAMPLE_META,
      },
    });

    renderShopWidget();
    openChat();

    await act(async () => {
      await sendMessage('кофейня');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('meta-rfq-recommended')).toBeDefined();
    });
  });
});
