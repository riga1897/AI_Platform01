import { describe, it, expect, vi, afterEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import RFQPage from '../pages/RFQPage';
import api from '../api/client';

vi.mock('../api/client', () => ({
  default: { get: vi.fn(), post: vi.fn() },
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ user: { account_type: 'EMPLOYEE', is_staff: true }, isLoading: false }),
}));

const mockGet = vi.mocked(api.get);

const makeRFQ = (id: number, status: string, status_display: string, extra = {}) => ({
  id,
  supplier_node: 1,
  supplier_node_name: 'Поставщик А',
  supplier_node_chain: [],
  buyer_org: 10,
  buyer_org_name: 'ООО Тест',
  buyer: 2,
  status,
  status_display,
  note: '',
  supplier_note: '',
  recommended_supplier: null,
  deadline: null,
  created_at: '2026-05-01T10:00:00Z',
  updated_at: '2026-05-01T10:00:00Z',
  items: [{ id: 1, product_name: 'Товар А', quantity: 5, unit_price: '1000.00', notes: '' }],
  ...extra,
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('RFQPage status handling', () => {
  it('shows SUBMITTED RFQ in pending section', async () => {
    mockGet.mockResolvedValue({ data: [makeRFQ(1, 'SUBMITTED', 'На рассмотрении')] });
    render(<MemoryRouter><RFQPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Ожидают обработки/i)).toBeInTheDocument());
    expect(screen.getByText('RFQ #1')).toBeInTheDocument();
  });

  it('does not show DRAFT RFQ in employee incoming section (draft is still with buyer)', async () => {
    mockGet.mockResolvedValue({ data: [makeRFQ(2, 'DRAFT', 'Черновик')] });
    render(<MemoryRouter><RFQPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Входящих заявок нет/i)).toBeInTheDocument());
    expect(screen.queryByText('RFQ #2')).not.toBeInTheDocument();
  });

  it('shows ACCEPTED RFQ in processed section', async () => {
    mockGet.mockResolvedValue({ data: [makeRFQ(3, 'ACCEPTED', 'Принята')] });
    render(<MemoryRouter><RFQPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Обработанные/i)).toBeInTheDocument());
    expect(screen.getByText('RFQ #3')).toBeInTheDocument();
  });

  it('shows REJECTED RFQ in processed section', async () => {
    mockGet.mockResolvedValue({ data: [makeRFQ(4, 'REJECTED', 'Отклонена')] });
    render(<MemoryRouter><RFQPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Обработанные/i)).toBeInTheDocument());
    expect(screen.getByText('RFQ #4')).toBeInTheDocument();
  });

  it('shows CANCELLED RFQ in processed section', async () => {
    mockGet.mockResolvedValue({ data: [makeRFQ(5, 'CANCELLED', 'Отменена')] });
    render(<MemoryRouter><RFQPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Обработанные/i)).toBeInTheDocument());
    expect(screen.getByText('RFQ #5')).toBeInTheDocument();
  });

  it('shows accept/reject buttons for SUBMITTED RFQ when expanded', async () => {
    mockGet.mockResolvedValue({ data: [makeRFQ(1, 'SUBMITTED', 'На рассмотрении')] });
    render(<MemoryRouter><RFQPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('RFQ #1')).toBeInTheDocument());
    fireEvent.click(screen.getByText('RFQ #1'));
    await waitFor(() => {
      expect(screen.getByText(/Принять/i)).toBeInTheDocument();
      expect(screen.getByText(/Отклонить/i)).toBeInTheDocument();
    });
  });

  it('does not show accept/reject buttons for ACCEPTED RFQ', async () => {
    mockGet.mockResolvedValue({ data: [makeRFQ(3, 'ACCEPTED', 'Принята')] });
    render(<MemoryRouter><RFQPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('RFQ #3')).toBeInTheDocument());
    fireEvent.click(screen.getByText('RFQ #3'));
    await waitFor(() => {
      expect(screen.queryByText('✓ Принять')).not.toBeInTheDocument();
    });
  });

  it('shows supplier_note in expanded view when present', async () => {
    mockGet.mockResolvedValue({
      data: [makeRFQ(1, 'ACCEPTED', 'Принята', { supplier_note: 'Доставка через 3 дня' })],
    });
    render(<MemoryRouter><RFQPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('RFQ #1')).toBeInTheDocument());
    fireEvent.click(screen.getByText('RFQ #1'));
    await waitFor(() => {
      expect(screen.getByText(/Ответ поставщика/i)).toBeInTheDocument();
      expect(screen.getByText(/Доставка через 3 дня/i)).toBeInTheDocument();
    });
  });

  it('shows recommended_supplier hint in expanded view when present', async () => {
    const rec = { id: 7, name: 'Склад Центральный', explanation: 'Ближайший склад 50 ед.' };
    mockGet.mockResolvedValue({
      data: [makeRFQ(1, 'SUBMITTED', 'На рассмотрении', { recommended_supplier: rec })],
    });
    render(<MemoryRouter><RFQPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText('RFQ #1')).toBeInTheDocument());
    fireEvent.click(screen.getByText('RFQ #1'));
    await waitFor(() => {
      expect(screen.getByText(/Рекомендован/i)).toBeInTheDocument();
      expect(screen.getByText('Склад Центральный')).toBeInTheDocument();
    });
  });

  it('shows empty state when no RFQs (employee sees incoming empty state)', async () => {
    mockGet.mockResolvedValue({ data: [] });
    render(<MemoryRouter><RFQPage /></MemoryRouter>);
    await waitFor(() => expect(screen.getByText(/Входящих заявок нет/i)).toBeInTheDocument());
  });
});
