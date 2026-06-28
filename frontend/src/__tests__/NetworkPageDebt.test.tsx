import { describe, it, expect, afterEach, vi } from 'vitest';
import { render, screen, cleanup, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn(),
  },
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

import api from '../api/client';
import NetworkPage from '../pages/NetworkPage';

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

const NODES = [
  {
    id: 1,
    name: 'ТехноПром',
    node_type: 'FACTORY',
    node_type_display: 'Завод',
    hierarchy_level: 0,
    supplier: null,
    supplier_name: null,
    supplier_chain: [],
    clients_count: 1,
    debt: '0.00',
    email: 'a@a',
    country: 'RU',
    city: 'Москва',
    street: '',
    house_number: '',
  },
  {
    id: 2,
    name: 'РозничнаяСеть',
    node_type: 'RETAIL_NETWORK',
    node_type_display: 'Розничная сеть',
    hierarchy_level: 1,
    supplier: 1,
    supplier_name: 'ТехноПром',
    supplier_chain: [
      { id: 1, name: 'ТехноПром', node_type: 'FACTORY', hierarchy_level: 0 },
    ],
    clients_count: 0,
    debt: '250000.00',
    email: 'b@b',
    country: 'RU',
    city: 'Спб',
    street: '',
    house_number: '',
  },
];

describe('NetworkPage debt label', () => {
  it('shows "долг перед «<supplier>»" badge for nodes with debt > 0', async () => {
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({ data: NODES });
    render(
      <MemoryRouter>
        <NetworkPage />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(screen.getByText(/долг перед «ТехноПром»/)).toBeInTheDocument();
    });
  });

  it('does not show debt badge for nodes with debt = 0', async () => {
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({ data: NODES });
    render(
      <MemoryRouter>
        <NetworkPage />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(screen.getByText('ТехноПром')).toBeInTheDocument();
    });
    // L0 factory has debt=0, no badge
    expect(screen.queryAllByText(/долг перед/).length).toBe(1);
  });

  it('renders detail-panel debt line with clickable supplier link', async () => {
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({ data: NODES });
    render(
      <MemoryRouter initialEntries={['/network?node=2']}>
        <NetworkPage />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(screen.getByText(/Долг перед поставщиком/)).toBeInTheDocument();
    });
    // Supplier link inside debt row should be a button labeled with the name
    const links = screen.getAllByRole('button', { name: /ТехноПром/ });
    expect(links.length).toBeGreaterThan(0);
  });

  it('falls back to "долг перед поставщиком" when supplier_name is missing', async () => {
    const orphan = [
      {
        ...NODES[1],
        id: 3,
        name: 'Сирота',
        supplier: 99,
        supplier_name: null,
        supplier_chain: [],
        debt: '100.00',
      },
    ];
    (api.get as ReturnType<typeof vi.fn>).mockResolvedValue({ data: orphan });
    render(
      <MemoryRouter>
        <NetworkPage />
      </MemoryRouter>,
    );
    await waitFor(() => {
      expect(screen.getByText(/долг перед поставщиком/)).toBeInTheDocument();
    });
  });
});
