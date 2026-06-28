import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import AgentHistoryPage from '../pages/AgentHistoryPage';

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

const mockGet = vi.fn();
const mockDelete = vi.fn();

vi.mock('../api/client', () => ({
  default: {
    get: (...args: unknown[]) => mockGet(...args),
    delete: (...args: unknown[]) => mockDelete(...args),
  },
}));

const makePipeline = (id: number, status: string, task = `Task ${id}`) => ({
  id,
  task,
  status,
  created_at: '2026-01-01T10:00:00Z',
  updated_at: '2026-01-01T10:00:00Z',
});

function renderPage() {
  return render(
    <MemoryRouter>
      <AgentHistoryPage />
    </MemoryRouter>
  );
}

describe('AgentHistoryPage — delete single row', () => {
  it('shows delete button for each pipeline row', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'COMPLETED')] });
    renderPage();
    await waitFor(() => screen.getByText(/Task 1/));
    expect(screen.getByRole('button', { name: /Удалить/i })).toBeTruthy();
  });

  it('delete button is disabled for RUNNING pipeline', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'RUNNING')] });
    renderPage();
    await waitFor(() => screen.getByText(/Task 1/));
    const btn = screen.getByRole('button', { name: /Удалить/i });
    expect(btn).toBeDisabled();
  });

  it('delete button is disabled for AWAITING_REPLY pipeline', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'AWAITING_REPLY')] });
    renderPage();
    await waitFor(() => screen.getByText(/Task 1/));
    const btn = screen.getByRole('button', { name: /Удалить/i });
    expect(btn).toBeDisabled();
  });

  it('delete button is enabled for COMPLETED pipeline', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'COMPLETED')] });
    renderPage();
    await waitFor(() => screen.getByText(/Task 1/));
    const btn = screen.getByRole('button', { name: /Удалить/i });
    expect(btn).not.toBeDisabled();
  });

  it('delete button is enabled for FAILED pipeline', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'FAILED')] });
    renderPage();
    await waitFor(() => screen.getByText(/Task 1/));
    const btn = screen.getByRole('button', { name: /Удалить/i });
    expect(btn).not.toBeDisabled();
  });

  it('calls DELETE /api/v1/ai/agent/<id>/ after confirmation', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(42, 'COMPLETED')] });
    mockDelete.mockResolvedValue({});
    vi.spyOn(window, 'confirm').mockReturnValue(true);

    renderPage();
    await waitFor(() => screen.getByText(/Task 42/));

    fireEvent.click(screen.getByRole('button', { name: /Удалить/i }));
    await waitFor(() => expect(mockDelete).toHaveBeenCalledWith('/api/v1/ai/agent/42/'));
  });

  it('does not call DELETE if user cancels confirmation', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(42, 'COMPLETED')] });
    vi.spyOn(window, 'confirm').mockReturnValue(false);

    renderPage();
    await waitFor(() => screen.getByText(/Task 42/));

    fireEvent.click(screen.getByRole('button', { name: /Удалить/i }));
    expect(mockDelete).not.toHaveBeenCalled();
  });

  it('removes the row from the list after successful delete', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'COMPLETED', 'My task to delete')] });
    mockDelete.mockResolvedValue({});
    vi.spyOn(window, 'confirm').mockReturnValue(true);

    renderPage();
    await waitFor(() => screen.getByText(/My task to delete/));

    fireEvent.click(screen.getByRole('button', { name: /Удалить/i }));
    await waitFor(() => expect(screen.queryByText(/My task to delete/)).toBeNull());
  });

  it('keeps the row if delete fails', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'COMPLETED', 'Keep me')] });
    mockDelete.mockRejectedValue(new Error('server error'));
    vi.spyOn(window, 'confirm').mockReturnValue(true);
    vi.spyOn(window, 'alert').mockReturnValue(undefined);

    renderPage();
    await waitFor(() => screen.getByText(/Keep me/));

    fireEvent.click(screen.getByRole('button', { name: /Удалить/i }));
    await waitFor(() => expect(window.alert).toHaveBeenCalled());
    expect(screen.getByText(/Keep me/)).toBeTruthy();
  });
});

describe('AgentHistoryPage — bulk clear button', () => {
  it('shows "Очистить историю" button when non-active pipelines exist', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'COMPLETED')] });
    renderPage();
    await waitFor(() => screen.getByText(/Очистить историю/));
  });

  it('does not show "Очистить историю" when only active pipelines exist', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'RUNNING')] });
    renderPage();
    await waitFor(() => screen.getByText(/Task 1/));
    expect(screen.queryByText(/Очистить историю/)).toBeNull();
  });

  it('does not show "Очистить историю" when history is empty', async () => {
    mockGet.mockResolvedValue({ data: [] });
    renderPage();
    await waitFor(() => screen.getByText(/История пуста/));
    expect(screen.queryByText(/Очистить историю/)).toBeNull();
  });

  it('calls DELETE /api/v1/ai/agent/ after confirmation', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'COMPLETED')] });
    mockDelete.mockResolvedValue({ data: { deleted: 1 } });
    vi.spyOn(window, 'confirm').mockReturnValue(true);

    renderPage();
    await waitFor(() => screen.getByText(/Очистить историю/));
    fireEvent.click(screen.getByText(/Очистить историю/));
    await waitFor(() => expect(mockDelete).toHaveBeenCalledWith('/api/v1/ai/agent/'));
  });

  it('does not call DELETE if user cancels', async () => {
    mockGet.mockResolvedValue({ data: [makePipeline(1, 'COMPLETED')] });
    vi.spyOn(window, 'confirm').mockReturnValue(false);

    renderPage();
    await waitFor(() => screen.getByText(/Очистить историю/));
    fireEvent.click(screen.getByText(/Очистить историю/));
    expect(mockDelete).not.toHaveBeenCalled();
  });

  it('removes all non-active rows after bulk clear', async () => {
    mockGet.mockResolvedValue({
      data: [
        makePipeline(1, 'COMPLETED', 'Done task'),
        makePipeline(2, 'FAILED', 'Failed task'),
        makePipeline(3, 'RUNNING', 'Running task'),
      ],
    });
    mockDelete.mockResolvedValue({ data: { deleted: 2 } });
    vi.spyOn(window, 'confirm').mockReturnValue(true);

    renderPage();
    await waitFor(() => screen.getByText(/Done task/));

    fireEvent.click(screen.getByText(/Очистить историю/));
    await waitFor(() => expect(screen.queryByText(/Done task/)).toBeNull());
    expect(screen.queryByText(/Failed task/)).toBeNull();
    expect(screen.getByText(/Running task/)).toBeTruthy();
  });
});
