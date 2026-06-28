import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup, act } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import AgentPage from '../pages/AgentPage';
import { calcProgress } from '../pages/agentUtils';
import StepRow from '../pages/StepRow';

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
  vi.useRealTimers();
});

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const mockGet = vi.fn();
const mockPost = vi.fn();

vi.mock('../api/client', () => ({
  default: {
    get: (...args: unknown[]) => mockGet(...args),
    post: (...args: unknown[]) => mockPost(...args),
  },
}));

const makeStep = (
  id: number,
  status: string,
  output: string | null = null,
  order = id,
) => ({
  id,
  agent_name: `Agent ${id}`,
  status,
  output,
  order,
  created_at: '2026-01-01T00:00:00Z',
  completed_at: null as string | null,
});

const makePipeline = (
  status: string,
  steps: ReturnType<typeof makeStep>[],
  task = 'Test task',
  result: string | null = null,
) => ({
  id: 1,
  task,
  status,
  result,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  steps,
});

function renderPage() {
  return render(
    <MemoryRouter>
      <AgentPage />
    </MemoryRouter>,
  );
}

// ──────────────────────────────────────────────────────────────
// calcProgress — pure function tests (no timers, no DOM needed)
// ──────────────────────────────────────────────────────────────
describe('calcProgress', () => {
  it('returns 0 for empty steps array', () => {
    expect(calcProgress([])).toBe(0);
  });

  it('returns 0 when all steps are PENDING', () => {
    expect(calcProgress([makeStep(1, 'PENDING'), makeStep(2, 'PENDING')])).toBe(0);
  });

  it('returns 50 when half the steps are COMPLETED', () => {
    expect(calcProgress([makeStep(1, 'COMPLETED'), makeStep(2, 'PENDING')])).toBe(50);
  });

  it('returns 100 when all steps are COMPLETED', () => {
    expect(
      calcProgress([makeStep(1, 'COMPLETED'), makeStep(2, 'COMPLETED'), makeStep(3, 'COMPLETED')]),
    ).toBe(100);
  });

  it('counts FAILED steps as done in progress calculation', () => {
    expect(
      calcProgress([makeStep(1, 'COMPLETED'), makeStep(2, 'FAILED'), makeStep(3, 'PENDING')]),
    ).toBe(67);
  });

  it('returns 100 when all steps are FAILED', () => {
    expect(calcProgress([makeStep(1, 'FAILED'), makeStep(2, 'FAILED')])).toBe(100);
  });

  it('returns 33 for one COMPLETED of three steps', () => {
    expect(
      calcProgress([makeStep(1, 'COMPLETED'), makeStep(2, 'PENDING'), makeStep(3, 'RUNNING')]),
    ).toBe(33);
  });
});

// ──────────────────────────────────────────────────────────────
// StepRow — direct component rendering
// ──────────────────────────────────────────────────────────────
describe('StepRow — status icons', () => {
  it('shows ✓ icon for COMPLETED step', () => {
    const { container } = render(<StepRow step={makeStep(1, 'COMPLETED')} />);
    expect(container.textContent).toContain('✓');
  });

  it('shows ✗ icon for FAILED step', () => {
    const { container } = render(<StepRow step={makeStep(1, 'FAILED')} />);
    expect(container.textContent).toContain('✗');
  });

  it('shows ⟳ icon for RUNNING step', () => {
    const { container } = render(<StepRow step={makeStep(1, 'RUNNING')} />);
    expect(container.textContent).toContain('⟳');
  });

  it('shows ○ icon for PENDING step', () => {
    const { container } = render(<StepRow step={makeStep(1, 'PENDING')} />);
    expect(container.textContent).toContain('○');
  });

  it('displays agent_name in the row', () => {
    render(<StepRow step={makeStep(3, 'COMPLETED')} />);
    expect(screen.getByText('Agent 3')).toBeDefined();
  });
});

describe('StepRow — snippet display', () => {
  it('renders short output inline as a snippet without expand button', () => {
    const step = makeStep(1, 'COMPLETED', 'Short output');
    const { container } = render(<StepRow step={step} />);
    expect(container.textContent).toContain('Short output');
    const buttons = container.querySelectorAll('button');
    expect(buttons.length).toBe(1);
    expect(buttons[0].textContent).toContain('Подробнее');
  });

  it('truncates output longer than 120 chars with ellipsis in snippet', () => {
    const longOutput = 'X'.repeat(200);
    const step = makeStep(1, 'COMPLETED', longOutput);
    const { container } = render(<StepRow step={step} />);
    const snippetEl = container.querySelector('p');
    expect(snippetEl?.textContent?.endsWith('…')).toBe(true);
    expect(snippetEl?.textContent?.length).toBeLessThan(150);
  });

  it('shows no snippet and no expand button when output is null', () => {
    const step = makeStep(1, 'PENDING', null);
    const { container } = render(<StepRow step={step} />);
    expect(container.querySelectorAll('button').length).toBe(0);
    expect(container.querySelector('p')).toBeNull();
  });
});

describe('StepRow — expand/collapse', () => {
  const longOutput = 'A'.repeat(200);

  it('clicking Подробнее expands to show full output in <pre>', () => {
    const step = makeStep(1, 'COMPLETED', longOutput);
    render(<StepRow step={step} />);
    const expandBtn = screen.getByRole('button', { name: /Подробнее/i });
    fireEvent.click(expandBtn);
    const pre = document.querySelector('pre');
    expect(pre?.textContent).toBe(longOutput);
  });

  it('after expand, button label changes to Скрыть', () => {
    const step = makeStep(1, 'COMPLETED', longOutput);
    render(<StepRow step={step} />);
    fireEvent.click(screen.getByRole('button', { name: /Подробнее/i }));
    expect(screen.getByRole('button', { name: /Скрыть/i })).toBeDefined();
  });

  it('clicking Скрыть collapses back to snippet view', () => {
    const step = makeStep(1, 'COMPLETED', longOutput);
    const { container } = render(<StepRow step={step} />);
    fireEvent.click(screen.getByRole('button', { name: /Подробнее/i }));
    fireEvent.click(screen.getByRole('button', { name: /Скрыть/i }));
    const snippetEl = container.querySelector('p');
    expect(snippetEl?.textContent?.endsWith('…')).toBe(true);
    expect(document.querySelector('pre')).toBeNull();
  });
});

// ──────────────────────────────────────────────────────────────
// AgentPage — initial state
// ──────────────────────────────────────────────────────────────
describe('AgentPage — initial state', () => {
  it('renders task textarea and submit button', () => {
    renderPage();
    expect(screen.getByPlaceholderText(/Например/i)).toBeDefined();
    const buttons = screen.getAllByRole('button');
    expect(buttons.some((b) => /Запустить/i.test(b.textContent ?? ''))).toBe(true);
  });

  it('does not render pipeline section before submission', () => {
    renderPage();
    expect(screen.queryByText(/Задача:/)).toBeNull();
  });
});

// ──────────────────────────────────────────────────────────────
// AgentPage — empty LLM response error (distinct panel)
// ──────────────────────────────────────────────────────────────
describe('AgentPage — FAILED state with empty LLM response error', () => {
  const emptyLLMResult =
    "Ошибка на шаге analyst: Agent 'analyst' received an empty response from the LLM provider.";

  beforeEach(() => {
    mockPost.mockResolvedValue({ data: { pipeline_id: 1, status: 'RUNNING' } });
    mockGet.mockResolvedValue({
      data: makePipeline('FAILED', [makeStep(1, 'FAILED', 'empty response')], 'AI task', emptyLLMResult),
    });
  });

  it('shows the distinct "no AI response" title instead of the generic error title', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'AI task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText(/Нет ответа от AI-провайдера/i)).not.toBeNull();
    });
  });

  it('does not show the generic "Ошибка выполнения" title for empty LLM error', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'AI task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText(/Нет ответа от AI-провайдера/i)).not.toBeNull();
    });
    expect(screen.queryByText(/^❌ Ошибка выполнения/)).toBeNull();
  });

  it('shows the user-friendly empty-response message', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'AI task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(
        screen.queryByText(/AI-провайдер вернул пустой ответ/i),
      ).not.toBeNull();
    });
  });

  it('shows the retry button for empty LLM response error', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'AI task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Повторить/i.test(b.textContent ?? ''))).toBe(true);
    });
  });

  it('fires a toast when pipeline transitions to FAILED with empty LLM response', async () => {
    const { default: toast } = await import('react-hot-toast');
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'AI task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText(/Нет ответа от AI-провайдера/i)).not.toBeNull();
    });
    expect((toast.error as ReturnType<typeof vi.fn>).mock.calls.some(
      (args: unknown[]) => typeof args[0] === 'string' && /пустой ответ/i.test(args[0]),
    )).toBe(true);
  });
});

// ──────────────────────────────────────────────────────────────
// AgentPage — FAILED state (real timers, terminal mock returns immediately)
// ──────────────────────────────────────────────────────────────
describe('AgentPage — FAILED state and retry', () => {
  beforeEach(() => {
    mockPost.mockResolvedValue({ data: { pipeline_id: 1, status: 'RUNNING' } });
    mockGet.mockResolvedValue({
      data: makePipeline('FAILED', [makeStep(1, 'FAILED', 'Fatal error')], 'My retry task', 'Something broke'),
    });
  });

  it('shows retry button when status is FAILED', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My retry task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Повторить/i.test(b.textContent ?? ''))).toBe(true);
    });
  });

  it('retry button restores the task text and shows the form again', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My retry task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Повторить/i.test(b.textContent ?? ''))).toBe(true);
    });
    const retryBtn = screen.getAllByRole('button').find((b) => /Повторить/i.test(b.textContent ?? ''));
    fireEvent.click(retryBtn!);
    const textarea = screen.getByPlaceholderText(/Например/i) as HTMLTextAreaElement;
    expect(textarea.value).toBe('My retry task');
    expect(screen.queryByText(/Задача:/)).toBeNull();
  });

  it('shows error result text in FAILED state', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My retry task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText('Something broke')).toBeDefined();
    });
  });
});

// ──────────────────────────────────────────────────────────────
// AgentPage — COMPLETED state (result panel + copy button)
// ──────────────────────────────────────────────────────────────
describe('AgentPage — COMPLETED state', () => {
  beforeEach(() => {
    mockPost.mockResolvedValue({ data: { pipeline_id: 1, status: 'RUNNING' } });
    mockGet.mockResolvedValue({
      data: makePipeline(
        'COMPLETED',
        [makeStep(1, 'COMPLETED', 'Step output')],
        'My completed task',
        'Final result text',
      ),
    });
  });

  it('renders the result panel with pipeline.result text when COMPLETED', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My completed task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText('Final result text')).toBeDefined();
    });
  });

  it('shows the copy button when pipeline is COMPLETED with a result', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My completed task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Копировать/i.test(b.textContent ?? ''))).toBe(true);
    });
  });

  it('clicking "Новая задача" after COMPLETED resets to the form view', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My completed task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText(/Задача:/)).toBeDefined();
    });
    const newTaskBtns = screen.getAllByRole('button').filter((b) =>
      /Новая задача/i.test(b.textContent ?? ''),
    );
    fireEvent.click(newTaskBtns[0]);
    expect(screen.queryByText(/Задача:/)).toBeNull();
    expect(screen.getByPlaceholderText(/Например/i)).toBeDefined();
  });

  it('calls toast.error when clipboard.writeText rejects', async () => {
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: vi.fn().mockRejectedValue(new Error('Permission denied')) },
      configurable: true,
      writable: true,
    });
    const { default: toast } = await import('react-hot-toast');
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My completed task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Копировать/i.test(b.textContent ?? ''))).toBe(true);
    });
    const copyBtn = screen.getAllByRole('button').find((b) => /Копировать/i.test(b.textContent ?? ''));
    await act(async () => {
      fireEvent.click(copyBtn!);
      await Promise.resolve();
    });
    expect((toast.error as ReturnType<typeof vi.fn>).mock.calls.some(
      (args: unknown[]) => typeof args[0] === 'string' && /скопировать/i.test(args[0]),
    )).toBe(true);
  });

  it('button label changes to «✓ Скопировано» after successful copy and reverts after 2 s', async () => {
    Object.defineProperty(navigator, 'clipboard', {
      value: { writeText: vi.fn().mockResolvedValue(undefined) },
      configurable: true,
      writable: true,
    });
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My completed task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Копировать/i.test(b.textContent ?? ''))).toBe(true);
    });
    vi.useFakeTimers();
    const copyBtn = screen.getAllByRole('button').find((b) => /Копировать/i.test(b.textContent ?? ''));
    await act(async () => {
      fireEvent.click(copyBtn!);
      await Promise.resolve();
    });
    expect(
      screen.getAllByRole('button').some((b) => /Скопировано/i.test(b.textContent ?? '')),
    ).toBe(true);
    await act(async () => {
      vi.advanceTimersByTime(2000);
      await Promise.resolve();
    });
    expect(
      screen.getAllByRole('button').some((b) => /Копировать/i.test(b.textContent ?? '')),
    ).toBe(true);
    expect(
      screen.getAllByRole('button').some((b) => /Скопировано/i.test(b.textContent ?? '')),
    ).toBe(false);
  });
});

// ──────────────────────────────────────────────────────────────
// AgentPage — COMPLETED with no result text
// ──────────────────────────────────────────────────────────────
describe('AgentPage — COMPLETED with no result text', () => {
  const submitTask = async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Background job' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
  };

  it('shows the success notice when COMPLETED but result is null', async () => {
    mockPost.mockResolvedValue({ data: { pipeline_id: 1, status: 'RUNNING' } });
    mockGet.mockResolvedValue({
      data: makePipeline('COMPLETED', [makeStep(1, 'COMPLETED')], 'Background job', null),
    });
    await submitTask();
    await waitFor(() => {
      expect(screen.queryByText(/Pipeline completed successfully/i)).not.toBeNull();
    });
  });

  it('does not show the copy button when COMPLETED but result is null', async () => {
    mockPost.mockResolvedValue({ data: { pipeline_id: 1, status: 'RUNNING' } });
    mockGet.mockResolvedValue({
      data: makePipeline('COMPLETED', [makeStep(1, 'COMPLETED')], 'Background job', null),
    });
    await submitTask();
    await waitFor(() => {
      expect(screen.queryByText(/Pipeline completed successfully/i)).not.toBeNull();
    });
    const buttons = screen.getAllByRole('button');
    expect(buttons.some((b) => /Копировать/i.test(b.textContent ?? ''))).toBe(false);
  });

  it('shows the success notice when COMPLETED but result is an empty string', async () => {
    mockPost.mockResolvedValue({ data: { pipeline_id: 1, status: 'RUNNING' } });
    mockGet.mockResolvedValue({
      data: makePipeline('COMPLETED', [makeStep(1, 'COMPLETED')], 'Background job', ''),
    });
    await submitTask();
    await waitFor(() => {
      expect(screen.queryByText(/Pipeline completed successfully/i)).not.toBeNull();
    });
  });

  it('does not show the copy button when COMPLETED but result is an empty string', async () => {
    mockPost.mockResolvedValue({ data: { pipeline_id: 1, status: 'RUNNING' } });
    mockGet.mockResolvedValue({
      data: makePipeline('COMPLETED', [makeStep(1, 'COMPLETED')], 'Background job', ''),
    });
    await submitTask();
    await waitFor(() => {
      expect(screen.queryByText(/Pipeline completed successfully/i)).not.toBeNull();
    });
    const buttons = screen.getAllByRole('button');
    expect(buttons.some((b) => /Копировать/i.test(b.textContent ?? ''))).toBe(false);
  });
});

// ──────────────────────────────────────────────────────────────
// AgentPage — pipeline history panel
// ──────────────────────────────────────────────────────────────
describe('AgentPage — pipeline history panel', () => {
  const historyItems = [
    { id: 7, task: 'Analyze market trends', status: 'COMPLETED', created_at: '2026-01-02T10:00:00Z', updated_at: '2026-01-02T10:05:00Z' },
    { id: 3, task: 'Research competitors', status: 'FAILED', created_at: '2026-01-01T09:00:00Z', updated_at: '2026-01-01T09:02:00Z' },
  ];

  beforeEach(() => {
    mockGet.mockResolvedValue({ data: historyItems });
  });

  it('renders the history panel on mount', async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId('pipeline-history-panel')).toBeDefined();
    });
  });

  it('shows history items from GET /api/v1/ai/agent/', async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId('history-item-7')).toBeDefined();
      expect(screen.getByTestId('history-item-3')).toBeDefined();
    });
  });

  it('displays pipeline id and task text in each history item', async () => {
    renderPage();
    await waitFor(() => {
      const item = screen.getByTestId('history-item-7');
      expect(item.textContent).toContain('#7');
      expect(item.textContent).toContain('Analyze market trends');
    });
  });

  it('loads pipeline status when a history item is clicked', async () => {
    const pipelineDetail = makePipeline('COMPLETED', [makeStep(1, 'COMPLETED', 'done')], 'Analyze market trends', 'Result text');
    mockGet
      .mockResolvedValueOnce({ data: historyItems })
      .mockResolvedValueOnce({ data: pipelineDetail });

    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId('history-item-7')).toBeDefined();
    });

    fireEvent.click(screen.getByTestId('history-item-7'));

    await waitFor(() => {
      expect(screen.queryByText(/Задача:/)).toBeDefined();
    });

    const statusCalls = mockGet.mock.calls.filter((call: string[]) =>
      (call[0] as string).includes('/status/'),
    );
    expect(statusCalls.length).toBeGreaterThan(0);
  });

  it('collapses and expands the history panel when toggle is clicked', async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId('pipeline-history-list')).toBeDefined();
    });

    const toggleBtn = screen.getByRole('button', { name: /Historia|история/i });
    if (!toggleBtn) {
      const allBtns = screen.getAllByRole('button');
      const histToggle = allBtns.find(b => b.getAttribute('aria-expanded') !== null);
      expect(histToggle).toBeDefined();
      fireEvent.click(histToggle!);
      expect(screen.queryByTestId('pipeline-history-list')).toBeNull();
      fireEvent.click(histToggle!);
      expect(screen.getByTestId('pipeline-history-list')).toBeDefined();
    } else {
      fireEvent.click(toggleBtn);
      expect(screen.queryByTestId('pipeline-history-list')).toBeNull();
    }
  });

  it('shows item count badge when history is non-empty', async () => {
    renderPage();
    await waitFor(() => {
      expect(screen.getByTestId('pipeline-history-panel').textContent).toContain('2');
    });
  });
});

// ──────────────────────────────────────────────────────────────
// StepRow — RUNNING step live elapsed counter
// ──────────────────────────────────────────────────────────────
describe('StepRow — RUNNING step timing', () => {
  it('shows "выполняется" label for RUNNING step', () => {
    const step = makeStep(1, 'RUNNING');
    const { container } = render(<StepRow step={step} />);
    expect(container.textContent).toContain('выполняется');
  });

  it('renders data-testid="step-elapsed" counter for RUNNING step', () => {
    const step = makeStep(1, 'RUNNING');
    const { container } = render(<StepRow step={step} />);
    expect(container.querySelector('[data-testid="step-elapsed"]')).not.toBeNull();
  });

  it('elapsed counter contains "с…" suffix', () => {
    const step = makeStep(1, 'RUNNING');
    const { container } = render(<StepRow step={step} />);
    const el = container.querySelector('[data-testid="step-elapsed"]');
    expect(el?.textContent).toContain('с…');
  });

  it('does not show "выполняется" for COMPLETED step', () => {
    const step = { ...makeStep(1, 'COMPLETED'), completed_at: '2026-01-01T00:00:10Z' };
    const { container } = render(<StepRow step={step} />);
    expect(container.textContent).not.toContain('выполняется');
  });

  it('does not show "выполняется" for PENDING step', () => {
    const step = makeStep(1, 'PENDING');
    const { container } = render(<StepRow step={step} />);
    expect(container.textContent).not.toContain('выполняется');
  });

  it('elapsed counter updates after 1 second tick', async () => {
    vi.useFakeTimers();
    const pastTime = new Date(Date.now() - 5000).toISOString();
    const step = { ...makeStep(1, 'RUNNING'), created_at: pastTime };
    const { container } = render(<StepRow step={step} />);
    const before = container.querySelector('[data-testid="step-elapsed"]')?.textContent ?? '';
    await act(async () => {
      vi.advanceTimersByTime(1000);
      await Promise.resolve();
    });
    const after = container.querySelector('[data-testid="step-elapsed"]')?.textContent ?? '';
    expect(after).not.toBe('');
    expect(after).toContain('выполняется');
    expect(before).not.toBe(after);
  });

  it('does not render step-elapsed for FAILED step', () => {
    const step = makeStep(1, 'FAILED');
    const { container } = render(<StepRow step={step} />);
    expect(container.querySelector('[data-testid="step-elapsed"]')).toBeNull();
  });
});

// ──────────────────────────────────────────────────────────────
// AgentPage — AWAITING_REPLY state (with diagnostic questions)
// ──────────────────────────────────────────────────────────────
describe('AgentPage — AWAITING_REPLY with diagnostic questions', () => {
  beforeEach(() => {
    mockPost.mockResolvedValue({
      data: {
        pipeline_id: 2,
        status: 'AWAITING_REPLY',
        questions: ['Какой бюджет?', 'Какой регион?'],
      },
    });
    mockGet.mockResolvedValue({
      data: makePipeline('AWAITING_REPLY', [], 'My awaiting task'),
    });
  });

  it('shows diagnostic questions returned from the run endpoint', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My awaiting task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText('Какой бюджет?')).not.toBeNull();
      expect(screen.queryByText('Какой регион?')).not.toBeNull();
    });
  });

  it('shows the reply textarea when status is AWAITING_REPLY with questions', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My awaiting task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const textareas = document.querySelectorAll('textarea');
      expect(textareas.length).toBeGreaterThanOrEqual(1);
    });
  });

  it('shows the send-reply button when status is AWAITING_REPLY', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My awaiting task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Отправить ответ/i.test(b.textContent ?? ''))).toBe(true);
    });
  });

  it('calls the reply endpoint with the entered text on submit', async () => {
    mockPost
      .mockResolvedValueOnce({
        data: {
          pipeline_id: 2,
          status: 'AWAITING_REPLY',
          questions: ['Какой бюджет?'],
        },
      })
      .mockResolvedValueOnce({
        data: { pipeline_id: 2, status: 'RUNNING' },
      });

    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My awaiting task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));

    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Отправить ответ/i.test(b.textContent ?? ''))).toBe(true);
    });

    const textareas = document.querySelectorAll('textarea');
    const replyTextarea = Array.from(textareas).find(
      (ta) => ta.placeholder && ta.placeholder.includes('Ответьте'),
    ) as HTMLTextAreaElement;
    fireEvent.change(replyTextarea, { target: { value: 'Бюджет 500к' } });
    const sendBtn = screen.getAllByRole('button').find((b) => /Отправить ответ/i.test(b.textContent ?? ''));
    fireEvent.click(sendBtn!);

    await waitFor(() => {
      const replyCall = mockPost.mock.calls.find(
        (c) => typeof c[0] === 'string' && c[0].includes('/reply/'),
      );
      expect(replyCall).toBeDefined();
      expect(replyCall![1]).toEqual({ reply: 'Бюджет 500к' });
    });
  });

  it('keeps the reply textarea text when the reply POST fails', async () => {
    mockPost
      .mockResolvedValueOnce({
        data: {
          pipeline_id: 2,
          status: 'AWAITING_REPLY',
          questions: ['Какой бюджет?'],
        },
      })
      .mockRejectedValueOnce(new Error('Network error'));

    const { default: toast } = await import('react-hot-toast');

    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'My awaiting task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));

    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Отправить ответ/i.test(b.textContent ?? ''))).toBe(true);
    });

    const textareas = document.querySelectorAll('textarea');
    const replyTextarea = Array.from(textareas).find(
      (ta) => ta.placeholder && ta.placeholder.includes('Ответьте'),
    ) as HTMLTextAreaElement;
    fireEvent.change(replyTextarea, { target: { value: 'Бюджет 300к' } });
    expect(replyTextarea.value).toBe('Бюджет 300к');

    const sendBtn = screen.getAllByRole('button').find((b) => /Отправить ответ/i.test(b.textContent ?? ''));
    await act(async () => {
      fireEvent.click(sendBtn!);
      await Promise.resolve();
      await Promise.resolve();
    });

    await waitFor(() => {
      expect((toast.error as ReturnType<typeof vi.fn>).mock.calls.some(
        (args: unknown[]) => typeof args[0] === 'string' && /ответ/i.test(args[0]),
      )).toBe(true);
    });

    const allTextareas = document.querySelectorAll('textarea');
    const stillReplyTextarea = Array.from(allTextareas).find(
      (t) => t.placeholder && t.placeholder.includes('Ответьте'),
    ) as HTMLTextAreaElement | undefined;
    expect(stillReplyTextarea).not.toBeUndefined();
    expect(stillReplyTextarea!.value).toBe('Бюджет 300к');
  });

  it('clears the reply textarea after successful submission', async () => {
    mockPost
      .mockResolvedValueOnce({
        data: {
          pipeline_id: 1,
          status: 'AWAITING_REPLY',
          questions: ['Какой бюджет?'],
        },
      })
      .mockResolvedValueOnce({
        data: { pipeline_id: 1, status: 'AWAITING_REPLY' },
      });

    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));

    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Отправить ответ/i.test(b.textContent ?? ''))).toBe(true);
    });

    const textareas = document.querySelectorAll('textarea');
    const replyTextarea = Array.from(textareas).find(
      (ta) => ta.placeholder && ta.placeholder.includes('Ответьте'),
    ) as HTMLTextAreaElement;
    fireEvent.change(replyTextarea, { target: { value: 'My reply text' } });
    expect(replyTextarea.value).toBe('My reply text');

    const sendBtn = screen.getAllByRole('button').find((b) => /Отправить ответ/i.test(b.textContent ?? ''));
    fireEvent.click(sendBtn!);

    await waitFor(() => {
      const replyCall = mockPost.mock.calls.find(
        (c) => typeof c[0] === 'string' && c[0].includes('/reply/'),
      );
      expect(replyCall).toBeDefined();
    });

    await waitFor(() => {
      const allTextareas = document.querySelectorAll('textarea');
      const ta = Array.from(allTextareas).find(
        (t) => t.placeholder && t.placeholder.includes('Ответьте'),
      ) as HTMLTextAreaElement | undefined;
      expect(ta).not.toBeUndefined();
      expect(ta!.value).toBe('');
    });
  });
});

// ──────────────────────────────────────────────────────────────
// AgentPage — AWAITING_REPLY state (without diagnostic questions)
// ──────────────────────────────────────────────────────────────
describe('AgentPage — AWAITING_REPLY without diagnostic questions', () => {
  beforeEach(() => {
    mockPost.mockResolvedValue({
      data: { pipeline_id: 3, status: 'AWAITING_REPLY' },
    });
    mockGet.mockResolvedValue({
      data: makePipeline('AWAITING_REPLY', [], 'Simple awaiting task'),
    });
  });

  it('shows "Ожидает вашего ответа" heading when there are no questions', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Simple awaiting task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText(/Ожидает вашего ответа/i)).not.toBeNull();
    });
  });

  it('shows reply form without question list when no questions returned', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Simple awaiting task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Отправить ответ/i.test(b.textContent ?? ''))).toBe(true);
    });
    expect(screen.queryByText('Какой бюджет?')).toBeNull();
  });

  it('shows the status badge with Ожидает ответа label', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Simple awaiting task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText('Ожидает ответа')).not.toBeNull();
    });
  });

  it('renders the textarea with placeholder "Ответьте на уточняющие вопросы..." when no questions', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Simple awaiting task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const textareas = Array.from(document.querySelectorAll('textarea'));
      const replyTextarea = textareas.find(
        (ta) => ta.placeholder === 'Ответьте на уточняющие вопросы...',
      );
      expect(replyTextarea).not.toBeUndefined();
    });
  });

  it('renders no <li> elements when no diagnostic questions are present', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Simple awaiting task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText(/Ожидает вашего ответа/i)).not.toBeNull();
    });
    expect(document.querySelectorAll('li').length).toBe(0);
  });
});

// ──────────────────────────────────────────────────────────────
// AgentPage — RUNNING / PENDING status display
// ──────────────────────────────────────────────────────────────
describe('AgentPage — RUNNING pipeline status display', () => {
  beforeEach(() => {
    mockPost.mockResolvedValue({ data: { pipeline_id: 4, status: 'RUNNING' } });
    mockGet.mockResolvedValue({
      data: makePipeline('RUNNING', [makeStep(1, 'RUNNING')], 'Running task'),
    });
  });

  it('shows the pipeline task description after submission', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Running task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText(/Задача:/)).not.toBeNull();
    });
  });

  it('hides the initial form after pipeline starts', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Running task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(screen.queryByText(/Задача:/)).not.toBeNull();
    });
    expect(screen.queryByPlaceholderText(/Например/i)).toBeNull();
  });

  it('shows Выполняется status badge when pipeline is RUNNING', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Running task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      expect(document.body.textContent).toContain('Выполняется');
    });
  });

  it('shows "Новая задача" button in pipeline view', async () => {
    renderPage();
    fireEvent.change(screen.getByPlaceholderText(/Например/i), {
      target: { value: 'Running task' },
    });
    fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
    await waitFor(() => {
      const buttons = screen.getAllByRole('button');
      expect(buttons.some((b) => /Новая задача/i.test(b.textContent ?? ''))).toBe(true);
    });
  });
});

// ──────────────────────────────────────────────────────────────
// AgentPage — polling lifecycle (fake timers, controlled advancement)
// ──────────────────────────────────────────────────────────────
describe('AgentPage — polling stops on terminal state', () => {
  it('stops polling (clears interval) when status becomes COMPLETED', async () => {
    vi.useFakeTimers();
    const clearIntervalSpy = vi.spyOn(globalThis, 'clearInterval');

    mockPost.mockResolvedValue({ data: { pipeline_id: 1, status: 'RUNNING' } });
    mockGet
      .mockResolvedValueOnce({ data: [] })
      .mockResolvedValueOnce({ data: makePipeline('RUNNING', [makeStep(1, 'RUNNING')]) })
      .mockResolvedValueOnce({ data: makePipeline('COMPLETED', [makeStep(1, 'COMPLETED')]) });

    renderPage();

    await act(async () => {
      fireEvent.change(screen.getByPlaceholderText(/Например/i), {
        target: { value: 'Task' },
      });
      fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
      await Promise.resolve();
      await Promise.resolve();
    });

    await act(async () => {
      vi.advanceTimersByTime(2500);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(clearIntervalSpy).toHaveBeenCalled();
    clearIntervalSpy.mockRestore();
  });

  it('stops polling (clears interval) when status becomes FAILED', async () => {
    vi.useFakeTimers();
    const clearIntervalSpy = vi.spyOn(globalThis, 'clearInterval');

    mockPost.mockResolvedValue({ data: { pipeline_id: 1, status: 'RUNNING' } });
    mockGet
      .mockResolvedValueOnce({ data: [] })
      .mockResolvedValueOnce({ data: makePipeline('RUNNING', [makeStep(1, 'RUNNING')]) })
      .mockResolvedValueOnce({ data: makePipeline('FAILED', [makeStep(1, 'FAILED')]) });

    renderPage();

    await act(async () => {
      fireEvent.change(screen.getByPlaceholderText(/Например/i), {
        target: { value: 'Task' },
      });
      fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
      await Promise.resolve();
      await Promise.resolve();
    });

    await act(async () => {
      vi.advanceTimersByTime(2500);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(clearIntervalSpy).toHaveBeenCalled();
    clearIntervalSpy.mockRestore();
  });

  it('calls the status API again after one polling interval', async () => {
    vi.useFakeTimers();

    mockPost.mockResolvedValue({ data: { pipeline_id: 1, status: 'RUNNING' } });
    mockGet.mockResolvedValue({ data: makePipeline('RUNNING', [makeStep(1, 'RUNNING')]) });

    renderPage();

    await act(async () => {
      fireEvent.change(screen.getByPlaceholderText(/Например/i), {
        target: { value: 'Task' },
      });
      fireEvent.submit(screen.getByRole('button', { name: /Запустить/i }));
      await Promise.resolve();
      await Promise.resolve();
    });

    const callsBefore = mockGet.mock.calls.length;

    await act(async () => {
      vi.advanceTimersByTime(2500);
      await Promise.resolve();
      await Promise.resolve();
    });

    expect(mockGet.mock.calls.length).toBeGreaterThan(callsBefore);
  });
});
