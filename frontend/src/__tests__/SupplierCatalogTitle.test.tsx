import { describe, it, expect, afterEach, vi } from 'vitest';
import { render, screen, cleanup, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn().mockResolvedValue({ data: [] }),
    post: vi.fn(),
  },
}));

vi.mock('react-hot-toast', () => ({
  default: { error: vi.fn(), success: vi.fn() },
}));

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({ user: { account_type: 'B2B', is_staff: false }, isLoading: false }),
}));

import SupplierCatalogPage from '../pages/SupplierCatalogPage';

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('SupplierCatalogPage header', () => {
  it('renders title "Каталог B2B" (consistent with sidebar)', async () => {
    render(
      <MemoryRouter>
        <SupplierCatalogPage />
      </MemoryRouter>,
    );
    await waitFor(() => {
      const h1 = screen.getByRole('heading', { level: 1 });
      expect(h1.textContent).toBe('Каталог B2B');
    });
    // Old wording must not leak back
    expect(screen.queryByText('Каталог поставщиков')).not.toBeInTheDocument();
  });
});
