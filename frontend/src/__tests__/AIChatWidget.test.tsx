/**
 * Vitest tests for AIChatWidget pipeline routing.
 *
 * Coverage:
 * - При pipeline_id в ответе появляется пузырь-плейсхолдер «Анализирую»
 * - Простой ответ рендерится как обычный пузырь
 * - При onComplete коллбэке плейсхолдер заменяется результатом
 * - При onError коллбэке отображается сообщение об ошибке
 * - Шаги пайплайна рендерятся через onStatusUpdate
 */

import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, render, screen, waitFor, act, fireEvent } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

(Element.prototype as any).scrollIntoView = vi.fn();

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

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

type PollingCallbacks = {
  onStatusUpdate?: (data: unknown) => void;
  onComplete: (result: string) => void;
  onError: (msg: string) => void;
};

let capturedPollingCallbacks: PollingCallbacks | null = null;
let capturedPollingPipelineId: number | null = null;

vi.mock('../hooks/usePipelinePolling', () => ({
  usePipelinePolling: (opts: { pipelineId: number | null } & PollingCallbacks) => {
    capturedPollingPipelineId = opts.pipelineId;
    capturedPollingCallbacks = {
      onStatusUpdate: opts.onStatusUpdate,
      onComplete: opts.onComplete,
      onError: opts.onError,
    };
  },
}));

import AIChatWidget from '../components/AIChatWidget';

function renderWidget() {
  capturedPollingCallbacks = null;
  capturedPollingPipelineId = null;
  return render(
    <MemoryRouter>
      <AIChatWidget context="b2b" />
    </MemoryRouter>,
  );
}

function openChatPanel() {
  fireEvent.click(screen.getByLabelText(/Открыть чат/i));
}

async function typeAndSend(message: string) {
  const textarea = screen.getByPlaceholderText(/кофейни|задачу|закуп/i);
  fireEvent.change(textarea, { target: { value: message } });
  fireEvent.click(screen.getByLabelText(/Отправить/i));
}

describe('AIChatWidget — contextual placeholder', () => {
  it('shows procurement-oriented placeholder for b2b context', async () => {
    mockApiGet.mockResolvedValue({ data: {} });
    renderWidget();
    openChatPanel();
    expect(screen.getByPlaceholderText(/RFQ|поставщик|закуп/i)).toBeDefined();
  });
});

describe('AIChatWidget — pipeline_id в ответе показывает плейсхолдер', () => {
  it('при получении pipeline_id появляется пузырь с индикатором анализа', async () => {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: 42,
        answer: '🔍 Анализирую...',
        session_id: 'aaa',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('проанализируй наш рынок');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });
    expect(screen.getByTestId('pipeline-placeholder').textContent).toContain('Анализирую');
  });

  it('простой ответ (без pipeline_id) рендерится как обычный пузырь', async () => {
    mockApiPost.mockResolvedValue({
      data: {
        answer: 'Обычный ответ',
        session_id: 'bbb',
        products: [],
      },
    });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('Сколько стоит доставка?');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.queryByTestId('pipeline-placeholder')).toBeNull();
    });
  });
});

describe('AIChatWidget — onComplete коллбэк убирает плейсхолдер', () => {
  it('при вызове onComplete плейсхолдер заменяется результатом', async () => {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: 42,
        answer: '🔍 Анализирую...',
        session_id: 'ccc',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('проанализируй рынок');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });

    act(() => {
      capturedPollingCallbacks?.onComplete('Итоговый результат анализа');
    });

    await waitFor(() => {
      expect(screen.queryByTestId('pipeline-placeholder')).toBeNull();
      expect(document.body.textContent).toContain('Итоговый результат анализа');
    });
  });
});

describe('AIChatWidget — onError коллбэк показывает ошибку', () => {
  it('при вызове onError в пузыре отображается сообщение об ошибке', async () => {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: 42,
        answer: '🔍 Анализирую...',
        session_id: 'ddd',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('проанализируй рынок');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });

    act(() => {
      capturedPollingCallbacks?.onError('Пайплайн завершился с ошибкой.');
    });

    await waitFor(() => {
      expect(document.body.textContent).toContain('Пайплайн завершился с ошибкой.');
    });
  });
});

describe('AIChatWidget — onStatusUpdate показывает шаги пайплайна', () => {
  it('при вызове onStatusUpdate с шагами они рендерятся в пузыре', async () => {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: 42,
        answer: '🔍 Анализирую...',
        session_id: 'eee',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('проанализируй рынок');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });

    act(() => {
      capturedPollingCallbacks?.onStatusUpdate?.({
        id: 42,
        status: 'RUNNING',
        steps: [
          { id: 1, agent_name: 'analyst', status: 'COMPLETED', output: 'done', order: 1, created_at: '', completed_at: null },
          { id: 2, agent_name: 'generator', status: 'RUNNING', output: null, order: 2, created_at: '', completed_at: null },
        ],
        task: 'test task',
        result: null,
        created_at: '',
        updated_at: '',
      });
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-steps')).toBeDefined();
    });
  });

  it('pipelineId передаётся в usePipelinePolling после ответа с pipeline_id', async () => {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: 99,
        answer: '🔍 Анализирую...',
        session_id: 'fff',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('проанализируй рынок');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(capturedPollingPipelineId).toBe(99);
    });
  });
});

describe('AIChatWidget — RUNNING step shows started-at timestamp', () => {
  it('RUNNING шаг отображает временну́ю метку created_at с счётчиком elapsed', async () => {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: 42,
        answer: '🔍 Анализирую...',
        session_id: 'ts1',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('проанализируй рынок');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });

    const recentIso = new Date(Date.now() - 5000).toISOString();

    act(() => {
      capturedPollingCallbacks?.onStatusUpdate?.({
        id: 42,
        status: 'RUNNING',
        steps: [
          {
            id: 1,
            agent_name: 'analyst',
            status: 'RUNNING',
            output: null,
            order: 1,
            created_at: recentIso,
            completed_at: null,
          },
        ],
        task: 'test task',
        result: null,
        created_at: recentIso,
        updated_at: recentIso,
      });
    });

    await waitFor(() => {
      const steps = screen.getByTestId('pipeline-steps');
      expect(steps).toBeDefined();

      const startedAt = screen.getByTestId('step-started-at');
      expect(startedAt).toBeDefined();
      expect(startedAt.textContent).toMatch(/^\d{2}:\d{2}:\d{2}$/);

      expect(steps.textContent).toContain('started at');

      const elapsed = screen.getByTestId('step-elapsed');
      expect(elapsed).toBeDefined();
      expect(elapsed.textContent).toMatch(/^\+(\d+s|\d+m \d+s)$/);
    });
  });

  it('PENDING шаг не имеет временной метки', async () => {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: 42,
        answer: '🔍 Анализирую...',
        session_id: 'ts2',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('проанализируй рынок');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });

    act(() => {
      capturedPollingCallbacks?.onStatusUpdate?.({
        id: 42,
        status: 'RUNNING',
        steps: [
          {
            id: 1,
            agent_name: 'analyst',
            status: 'PENDING',
            output: null,
            order: 1,
            created_at: '2026-05-06T10:00:00Z',
            completed_at: null,
          },
        ],
        task: 'test task',
        result: null,
        created_at: '2026-05-06T10:00:00Z',
        updated_at: '2026-05-06T10:00:00Z',
      });
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-steps')).toBeDefined();
    });

    expect(screen.queryByTestId('step-elapsed')).toBeNull();
  });
});

describe('AIChatWidget — pipeline COMPLETED: inline result rendering', () => {
  async function setupCompletedPipeline(pipelineId = 42) {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: pipelineId,
        answer: '🔍 Анализирую...',
        session_id: 'ggg',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('проанализируй рынок');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });

    act(() => {
      capturedPollingCallbacks?.onStatusUpdate?.({
        id: pipelineId,
        status: 'RUNNING',
        steps: [
          { id: 1, agent_name: 'analyst', status: 'COMPLETED', output: 'done', order: 1, created_at: '2026-05-06T10:00:00Z', completed_at: '2026-05-06T10:00:05Z' },
          { id: 2, agent_name: 'generator', status: 'COMPLETED', output: 'ok', order: 2, created_at: '2026-05-06T10:00:05Z', completed_at: '2026-05-06T10:00:10Z' },
        ],
        task: 'test task',
        result: null,
        created_at: '',
        updated_at: '',
      });
    });

    act(() => {
      capturedPollingCallbacks?.onComplete('## Итог\n- Пункт 1\n- Пункт 2');
    });

    await waitFor(() => {
      expect(screen.queryByTestId('pipeline-placeholder')).toBeNull();
    });
  }

  it('после onComplete результат рендерится через markdownToHtml (HTML-разметка в innerHTML)', async () => {
    await setupCompletedPipeline(42);

    await waitFor(() => {
      expect(document.body.innerHTML).toContain('<li>');
      expect(document.body.textContent).toContain('Пункт 1');
    });
  });

  it('после onComplete отображается timeline шагов (pipeline-timeline)', async () => {
    await setupCompletedPipeline(42);

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-timeline')).toBeDefined();
      expect(document.body.textContent).toContain('analyst');
      expect(document.body.textContent).toContain('generator');
    });
  });

  it('после onComplete появляется кнопка «Открыть полный отчёт» со ссылкой на /ai/agent/:id', async () => {
    await setupCompletedPipeline(42);

    await waitFor(() => {
      const link = screen.getByTestId('pipeline-report-link');
      expect(link).toBeDefined();
      expect(link.getAttribute('href')).toBe('/ai/agent/42');
    });
  });

  it('кнопка «Копировать» копирует markdown в буфер обмена и вызывает toast.success', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });

    await setupCompletedPipeline(42);

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-copy-btn')).toBeDefined();
    });

    const { default: toast } = await import('react-hot-toast');

    await act(async () => {
      fireEvent.click(screen.getByTestId('pipeline-copy-btn'));
      await Promise.resolve();
    });

    expect(writeText).toHaveBeenCalledWith('## Итог\n- Пункт 1\n- Пункт 2');
    expect(toast.success).toHaveBeenCalledWith('Скопировано!');
  });
});

describe('AIChatWidget — pipeline progress bar', () => {
  async function setupWithSteps(steps: unknown[], pipelineId = 42) {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: pipelineId,
        answer: '🔍 Анализирую...',
        session_id: 'pb1',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('test');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });

    act(() => {
      capturedPollingCallbacks?.onStatusUpdate?.({
        id: pipelineId,
        status: 'RUNNING',
        steps,
        task: 'test',
        result: null,
        created_at: '',
        updated_at: '',
      });
    });
  }

  it('прогресс-бар не рендерится пока список шагов пуст', async () => {
    mockApiPost.mockResolvedValue({
      data: { pipeline_id: 42, answer: '🔍 Анализирую...', session_id: 'pb0', products: [] },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('test');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });

    expect(screen.queryByTestId('pipeline-progress')).toBeNull();
  });

  it('прогресс-бар показывает 0/3 шагов и 0% когда все шаги PENDING', async () => {
    const steps = [
      { id: 1, agent_name: 'a', status: 'PENDING', output: null, order: 1, created_at: '', completed_at: null },
      { id: 2, agent_name: 'b', status: 'PENDING', output: null, order: 2, created_at: '', completed_at: null },
      { id: 3, agent_name: 'c', status: 'PENDING', output: null, order: 3, created_at: '', completed_at: null },
    ];
    await setupWithSteps(steps);

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-progress')).toBeDefined();
      expect(screen.getByTestId('pipeline-progress-label').textContent).toContain('0/3');
      expect(screen.getByTestId('pipeline-progress-pct').textContent).toBe('0%');
    });
  });

  it('прогресс-бар показывает 2/3 шагов и 67% при двух COMPLETED', async () => {
    const steps = [
      { id: 1, agent_name: 'a', status: 'COMPLETED', output: 'ok', order: 1, created_at: '', completed_at: '2026-05-06T10:00:01Z' },
      { id: 2, agent_name: 'b', status: 'COMPLETED', output: 'ok', order: 2, created_at: '', completed_at: '2026-05-06T10:00:02Z' },
      { id: 3, agent_name: 'c', status: 'RUNNING',   output: null, order: 3, created_at: '', completed_at: null },
    ];
    await setupWithSteps(steps);

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-progress-label').textContent).toContain('2/3');
      expect(screen.getByTestId('pipeline-progress-pct').textContent).toBe('67%');
    });
  });

  it('прогресс-бар показывает 3/3 шагов и 100% когда все COMPLETED', async () => {
    const steps = [
      { id: 1, agent_name: 'a', status: 'COMPLETED', output: 'ok', order: 1, created_at: '', completed_at: '2026-05-06T10:00:01Z' },
      { id: 2, agent_name: 'b', status: 'COMPLETED', output: 'ok', order: 2, created_at: '', completed_at: '2026-05-06T10:00:02Z' },
      { id: 3, agent_name: 'c', status: 'COMPLETED', output: 'ok', order: 3, created_at: '', completed_at: '2026-05-06T10:00:03Z' },
    ];
    await setupWithSteps(steps);

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-progress-label').textContent).toContain('3/3');
      expect(screen.getByTestId('pipeline-progress-pct').textContent).toBe('100%');
    });
  });

  it('шаг со статусом FAILED засчитывается как завершённый в прогрессе', async () => {
    const steps = [
      { id: 1, agent_name: 'a', status: 'COMPLETED', output: 'ok',  order: 1, created_at: '', completed_at: '2026-05-06T10:00:01Z' },
      { id: 2, agent_name: 'b', status: 'FAILED',    output: null,  order: 2, created_at: '', completed_at: '2026-05-06T10:00:02Z' },
    ];
    await setupWithSteps(steps);

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-progress-label').textContent).toContain('2/2');
      expect(screen.getByTestId('pipeline-progress-pct').textContent).toBe('100%');
    });
  });

  it('прогресс-бар исчезает после завершения pipeline (onComplete)', async () => {
    const steps = [
      { id: 1, agent_name: 'a', status: 'COMPLETED', output: 'ok', order: 1, created_at: '', completed_at: '2026-05-06T10:00:01Z' },
    ];
    await setupWithSteps(steps);

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-progress')).toBeDefined();
    });

    act(() => {
      capturedPollingCallbacks?.onComplete('Готово');
    });

    await waitFor(() => {
      expect(screen.queryByTestId('pipeline-progress')).toBeNull();
    });
  });
});

describe('AIChatWidget — FAILED pipeline: timeline and report link remain visible', () => {
  async function setupWithStepsThenError(pipelineId = 42) {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: pipelineId,
        answer: '🔍 Анализирую...',
        session_id: 'hhh',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('проанализируй рынок');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });

    act(() => {
      capturedPollingCallbacks?.onStatusUpdate?.({
        id: pipelineId,
        status: 'FAILED',
        steps: [
          { id: 1, agent_name: 'analyst', status: 'COMPLETED', output: 'done', order: 1, created_at: '2026-05-06T10:00:00Z', completed_at: '2026-05-06T10:00:05Z' },
          { id: 2, agent_name: 'generator', status: 'FAILED', output: null, order: 2, created_at: '2026-05-06T10:00:05Z', completed_at: '2026-05-06T10:00:08Z' },
        ],
        task: 'test task',
        result: null,
        created_at: '',
        updated_at: '',
      });
    });

    act(() => {
      capturedPollingCallbacks?.onError('Агентный пайплайн завершился с ошибкой. Попробуйте переформулировать запрос.');
    });

    await waitFor(() => {
      expect(screen.queryByTestId('pipeline-placeholder')).toBeNull();
    });
  }

  it('после onError сообщение об ошибке отображается в пузыре', async () => {
    await setupWithStepsThenError(42);

    await waitFor(() => {
      expect(document.body.textContent).toContain('Агентный пайплайн завершился с ошибкой');
    });
  });

  it('после onError pipeline-timeline остаётся видимым (шаги сохранены)', async () => {
    await setupWithStepsThenError(42);

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-timeline')).toBeDefined();
      expect(document.body.textContent).toContain('analyst');
      expect(document.body.textContent).toContain('generator');
    });
  });

  it('после onError кнопка «Открыть полный отчёт» присутствует для FAILED-пайплайна', async () => {
    await setupWithStepsThenError(42);

    await waitFor(() => {
      const link = screen.getByTestId('pipeline-report-link');
      expect(link).toBeDefined();
      expect(link.getAttribute('href')).toBe('/ai/agent/42');
    });
  });

  it('после onError без предшествующего onStatusUpdate кнопка отчёта всё равно присутствует', async () => {
    mockApiPost.mockResolvedValue({
      data: {
        pipeline_id: 55,
        answer: '🔍 Анализирую...',
        session_id: 'iii',
        products: [],
      },
    });
    mockApiGet.mockResolvedValue({ data: {} });

    renderWidget();
    openChatPanel();

    await act(async () => {
      await typeAndSend('проанализируй рынок');
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect(screen.getByTestId('pipeline-placeholder')).toBeDefined();
    });

    act(() => {
      capturedPollingCallbacks?.onError('Ошибка при получении статуса анализа.');
    });

    await waitFor(() => {
      expect(document.body.textContent).toContain('Ошибка при получении статуса анализа');
      const link = screen.getByTestId('pipeline-report-link');
      expect(link).toBeDefined();
      expect(link.getAttribute('href')).toBe('/ai/agent/55');
    });
  });
});
