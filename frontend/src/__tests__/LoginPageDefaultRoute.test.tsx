import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter, Route, Routes, useLocation } from 'react-router-dom';
import LoginPage from '../auth/LoginPage';

const mockLogin = vi.fn();

vi.mock('../auth/AuthContext', () => ({
  useAuth: () => ({
    user: null,
    login: mockLogin,
  }),
}));

vi.mock('react-hot-toast', () => ({
  default: {
    error: vi.fn(),
  },
}));

afterEach(() => {
  cleanup();
  mockLogin.mockReset();
});

function LocationProbe() {
  const location = useLocation();
  return <div data-testid="location">{location.pathname}</div>;
}

describe('LoginPage default route', () => {
  it('sends users to the portal instead of legacy ops dashboard when no return path is provided', async () => {
    mockLogin.mockResolvedValueOnce(undefined);

    render(
      <MemoryRouter initialEntries={['/login']}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/" element={<div>Portal</div>} />
          <Route path="/dashboard" element={<div>Legacy dashboard</div>} />
          <Route path="/ops/dashboard" element={<div>Ops dashboard</div>} />
        </Routes>
        <LocationProbe />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'admin@example.com' } });
    fireEvent.change(screen.getByLabelText('Пароль'), { target: { value: 'change-me' } });
    fireEvent.click(screen.getByRole('button', { name: 'Войти' }));

    await waitFor(() => expect(mockLogin).toHaveBeenCalledWith('admin@example.com', 'change-me'));
    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/'));
    expect(screen.getByText('Portal')).toBeInTheDocument();
    expect(screen.queryByText('Ops dashboard')).not.toBeInTheDocument();
  });

  it('still respects an explicit protected-route return path', async () => {
    mockLogin.mockResolvedValueOnce(undefined);

    render(
      <MemoryRouter initialEntries={[{ pathname: '/login', state: { from: '/cross-reference' } }]}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/cross-reference" element={<div>Cross reference</div>} />
        </Routes>
        <LocationProbe />
      </MemoryRouter>,
    );

    fireEvent.change(screen.getByLabelText('Email'), { target: { value: 'admin@example.com' } });
    fireEvent.change(screen.getByLabelText('Пароль'), { target: { value: 'change-me' } });
    fireEvent.click(screen.getByRole('button', { name: 'Войти' }));

    await waitFor(() => expect(screen.getByTestId('location')).toHaveTextContent('/cross-reference'));
    expect(screen.getByText('Cross reference')).toBeInTheDocument();
  });
});
