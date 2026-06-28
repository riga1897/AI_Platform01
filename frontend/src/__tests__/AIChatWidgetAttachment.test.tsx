import { afterEach, describe, it, expect, vi, beforeEach } from 'vitest';
import { cleanup, render, screen, fireEvent } from '@testing-library/react';
import AIChatWidget from '../components/AIChatWidget';

(Element.prototype as any).scrollIntoView = vi.fn();

afterEach(() => cleanup());

vi.mock('../api/client', () => ({
  default: { post: vi.fn().mockResolvedValue({ data: { reply: 'ok' } }) },
}));
vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

describe('AIChatWidget attachment UX', () => {
  beforeEach(() => vi.clearAllMocks());

  it('renders 📎 button when chat panel is open', () => {
    render(<AIChatWidget />);
    fireEvent.click(screen.getByLabelText(/Открыть чат/i));
    expect(screen.getByLabelText(/Прикрепить файл/i)).toBeInTheDocument();
  });

  it('rejects files larger than 5MB', async () => {
    const toast = (await import('react-hot-toast')).default;
    render(<AIChatWidget />);
    fireEvent.click(screen.getByLabelText(/Открыть чат/i));
    const input = screen.getByTestId('ai-chat-file-input') as HTMLInputElement;
    const big = new File([new Uint8Array(6 * 1024 * 1024)], 'big.txt', { type: 'text/plain' });
    fireEvent.change(input, { target: { files: [big] } });
    expect(toast.error).toHaveBeenCalledWith(expect.stringMatching(/5 МБ/));
  });

  it('shows attached filename in the input row when small file picked', () => {
    render(<AIChatWidget />);
    fireEvent.click(screen.getByLabelText(/Открыть чат/i));
    const input = screen.getByTestId('ai-chat-file-input') as HTMLInputElement;
    const small = new File(['hello'], 'note.txt', { type: 'text/plain' });
    fireEvent.change(input, { target: { files: [small] } });
    expect(screen.getByText(/note\.txt/)).toBeInTheDocument();
  });

  it('clears attachment when ✕ is clicked', () => {
    render(<AIChatWidget />);
    fireEvent.click(screen.getByLabelText(/Открыть чат/i));
    const input = screen.getByTestId('ai-chat-file-input') as HTMLInputElement;
    fireEvent.change(input, {
      target: { files: [new File(['x'], 'a.txt', { type: 'text/plain' })] },
    });
    fireEvent.click(screen.getByLabelText(/Убрать вложение/i));
    expect(screen.queryByText(/a\.txt/)).toBeNull();
  });
});
