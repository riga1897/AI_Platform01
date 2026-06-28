import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { act, cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import SBPPaymentModal from '../components/SBPPaymentModal';

afterEach(() => cleanup());

const mockInit = vi.fn();
const mockConfirm = vi.fn();
const mockStatus = vi.fn();

vi.mock('../api/payments', () => ({
  initSBPPayment: (...args: unknown[]) => mockInit(...args),
  confirmSBPPayment: (...args: unknown[]) => mockConfirm(...args),
  getSBPStatus: (...args: unknown[]) => mockStatus(...args),
}));

const defaultProps = {
  orderId: 42,
  amount: 1500,
  currency: 'RUB',
  onClose: vi.fn(),
  onSuccess: vi.fn(),
};

const successInitResult = {
  attempt_id: 'test-uuid-001',
  qr_url: 'https://qr.nspk.ru/test',
  amount: '1500.00',
  currency: 'RUB',
  provider: 'sbp_mock',
  test_mode: true,
};

describe('SBPPaymentModal', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    mockInit.mockResolvedValue(successInitResult);
  });

  it('renders dialog with correct aria label', () => {
    render(<SBPPaymentModal {...defaultProps} />);
    expect(screen.getByRole('dialog', { name: /СБП/i })).toBeInTheDocument();
  });

  it('always shows test mode banner', () => {
    render(<SBPPaymentModal {...defaultProps} />);
    expect(screen.getByText(/Тестовый режим/i)).toBeInTheDocument();
  });

  it('shows spinner while init is pending', () => {
    mockInit.mockReturnValue(new Promise(() => {}));
    render(<SBPPaymentModal {...defaultProps} />);
    expect(screen.getByText(/Создаём платёж/i)).toBeInTheDocument();
  });

  it('calls initSBPPayment on mount with correct args', async () => {
    render(<SBPPaymentModal {...defaultProps} />);
    await waitFor(() => expect(mockInit).toHaveBeenCalledTimes(1));
    expect(mockInit).toHaveBeenCalledWith(
      expect.objectContaining({ order_id: 42, amount: 1500, currency: 'RUB' })
    );
  });

  it('shows QR code section after successful init', async () => {
    render(<SBPPaymentModal {...defaultProps} />);
    await waitFor(() => expect(screen.getByText(/QR-код СБП/i)).toBeInTheDocument());
    expect(screen.getByText(/Подтвердить оплату \(тест\)/i)).toBeInTheDocument();
  });

  it('shows error message when init fails', async () => {
    mockInit.mockRejectedValueOnce(new Error('network'));
    render(<SBPPaymentModal {...defaultProps} />);
    await waitFor(() =>
      expect(screen.getByText(/Не удалось инициировать платёж/i)).toBeInTheDocument()
    );
  });

  it('calls confirmSBPPayment when confirm button clicked', async () => {
    mockConfirm.mockResolvedValue({ status: 'COMPLETED' });
    render(<SBPPaymentModal {...defaultProps} />);
    await waitFor(() => expect(screen.getByText(/Подтвердить оплату \(тест\)/i)).toBeInTheDocument());
    fireEvent.click(screen.getByText(/Подтвердить оплату \(тест\)/i));
    await waitFor(() => expect(mockConfirm).toHaveBeenCalledWith('test-uuid-001'));
  });

  it('calls onClose when close button clicked', async () => {
    const onClose = vi.fn();
    render(<SBPPaymentModal {...defaultProps} onClose={onClose} />);
    fireEvent.click(screen.getByRole('button', { name: /Закрыть/i }));
    expect(onClose).toHaveBeenCalled();
  });

  it('shows retry button after error', async () => {
    mockInit.mockRejectedValueOnce(new Error('timeout'));
    render(<SBPPaymentModal {...defaultProps} />);
    await waitFor(() => expect(screen.getByText(/Попробовать снова/i)).toBeInTheDocument());
  });

  it('shows countdown hint in QR phase', async () => {
    render(<SBPPaymentModal {...defaultProps} />);
    await waitFor(() => expect(screen.getByText(/QR-код СБП/i)).toBeInTheDocument());
    expect(screen.getByTestId('sbp-countdown')).toBeInTheDocument();
    expect(screen.getByTestId('sbp-countdown').textContent).toMatch(/\d+ сек/);
  });

  it('auto-confirms payment after countdown expires', async () => {
    vi.useFakeTimers();
    try {
      mockConfirm.mockResolvedValue({ status: 'COMPLETED' });
      render(<SBPPaymentModal {...defaultProps} />);
      // Flush the initSBPPayment promise resolution
      await act(async () => {
        await vi.runAllTicks();
      });
      // Advance through the 5-second countdown
      await act(async () => {
        await vi.advanceTimersByTimeAsync(6000);
      });
      // Flush any resulting promise chains from confirmSBPPayment
      await act(async () => {
        await vi.runAllTicks();
      });
      expect(mockConfirm).toHaveBeenCalledWith('test-uuid-001');
    } finally {
      vi.useRealTimers();
    }
  });
});
