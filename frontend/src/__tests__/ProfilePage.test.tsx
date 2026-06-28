import { describe, it, expect, vi, afterEach, beforeEach } from 'vitest';
import { render, screen, waitFor, fireEvent, cleanup } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import ProfilePage from '../pages/ProfilePage';
import api from '../api/client';

vi.mock('../api/client', () => ({
  default: {
    get: vi.fn(),
    patch: vi.fn(),
    post: vi.fn(),
    delete: vi.fn(),
  },
}));

vi.mock('react-hot-toast', () => ({
  default: { success: vi.fn(), error: vi.fn() },
}));

vi.mock('../components/ui/Card', () => ({
  Card: ({
    title,
    children,
  }: {
    title?: string;
    subtitle?: string;
    children: React.ReactNode;
  }) => (
    <div>
      {title && <div>{title}</div>}
      {children}
    </div>
  ),
}));

const mockGet = vi.mocked(api.get);
const mockPatch = vi.mocked(api.patch);
const mockPost = vi.mocked(api.post);
const mockDelete = vi.mocked(api.delete);

const baseProfile = {
  username: 'testuser',
  email: 'test@example.com',
  first_name: 'Иван',
  last_name: 'Иванов',
  phone: '+79001234567',
  account_type: 'B2C',
  two_factor_enabled: false,
  loyalty_points: 1500,
  consent_date: null,
  data_deletion_requested: false,
  organization: null,
};

const baseWishlist = {
  id: 1,
  consent_aggregate_demand: false,
};

const baseLoginHistory = {
  results: [
    {
      id: 10,
      ip_address: '127.0.0.1',
      user_agent: 'Mozilla/5.0',
      timestamp: '2026-05-01T12:00:00Z',
      success: true,
      failure_reason: null,
    },
    {
      id: 11,
      ip_address: '10.0.0.1',
      user_agent: 'curl/7.68',
      timestamp: '2026-04-30T08:00:00Z',
      success: false,
      failure_reason: 'Неверный пароль',
    },
  ],
};

function setupMocks(overrides: {
  profile?: object;
  wishlist?: object | null;
  history?: object | null;
} = {}) {
  const profile = overrides.profile ?? baseProfile;
  const wishlist = overrides.wishlist === undefined ? baseWishlist : overrides.wishlist;
  const history = overrides.history === undefined ? baseLoginHistory : overrides.history;

  mockGet.mockImplementation((url: string) => {
    if (url.includes('/api/v1/me/login-history/')) {
      if (history === null) return Promise.reject(new Error('404'));
      return Promise.resolve({ data: history });
    }
    if (url.includes('/api/v1/wishlist/')) {
      if (wishlist === null) return Promise.reject(new Error('404'));
      return Promise.resolve({ data: wishlist });
    }
    if (url.includes('/api/v1/me/')) {
      return Promise.resolve({ data: profile });
    }
    return Promise.resolve({ data: {} });
  });
}

function renderProfile() {
  return render(
    <MemoryRouter>
      <ProfilePage />
    </MemoryRouter>,
  );
}

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe('ProfilePage — загрузка', () => {
  it('shows loading state initially', () => {
    mockGet.mockReturnValue(new Promise(() => {}));
    renderProfile();
    expect(screen.getByText(/Загрузка профиля/i)).toBeInTheDocument();
  });

  it('renders profile heading after load', async () => {
    setupMocks();
    renderProfile();
    await waitFor(() => expect(screen.getByText('Мой профиль')).toBeInTheDocument());
  });

  it('displays username and email', async () => {
    setupMocks();
    renderProfile();
    await waitFor(() => {
      expect(screen.getByText('testuser')).toBeInTheDocument();
      expect(screen.getByText('test@example.com')).toBeInTheDocument();
    });
  });

  it('shows translated account type label', async () => {
    setupMocks();
    renderProfile();
    await waitFor(() => expect(screen.getByText('Частный покупатель')).toBeInTheDocument());
  });

  it('shows loyalty points formatted', async () => {
    setupMocks();
    renderProfile();
    await waitFor(() => expect(screen.getByText(/1\s*500\s*баллов/)).toBeInTheDocument());
  });

  it('calls all three API endpoints on mount', async () => {
    setupMocks();
    renderProfile();
    await waitFor(() => expect(screen.getByText('Мой профиль')).toBeInTheDocument());
    expect(mockGet).toHaveBeenCalledWith('/api/v1/me/');
    expect(mockGet).toHaveBeenCalledWith('/api/v1/wishlist/');
    expect(mockGet).toHaveBeenCalledWith('/api/v1/me/login-history/');
  });

  it('shows error toast when profile load fails', async () => {
    mockGet.mockRejectedValue(new Error('network'));
    const toast = await import('react-hot-toast');
    renderProfile();
    await waitFor(() => expect(toast.default.error).toHaveBeenCalledWith('Не удалось загрузить профиль'));
  });

  it('still renders profile when wishlist fetch fails', async () => {
    setupMocks({ wishlist: null });
    renderProfile();
    await waitFor(() => expect(screen.getByText('Мой профиль')).toBeInTheDocument());
  });

  it('still renders profile when login-history fetch fails', async () => {
    setupMocks({ history: null });
    renderProfile();
    await waitFor(() => expect(screen.getByText('Мой профиль')).toBeInTheDocument());
  });
});

describe('ProfilePage — редактирование личных данных', () => {
  beforeEach(() => setupMocks());

  it('pre-fills form fields from profile data', async () => {
    renderProfile();
    await waitFor(() => {
      expect(screen.getByDisplayValue('Иван')).toBeInTheDocument();
      expect(screen.getByDisplayValue('Иванов')).toBeInTheDocument();
      expect(screen.getByDisplayValue('+79001234567')).toBeInTheDocument();
    });
  });

  it('does not show save button when form is not dirty', async () => {
    renderProfile();
    await waitFor(() => expect(screen.getByDisplayValue('Иван')).toBeInTheDocument());
    expect(screen.queryByText(/Сохранить изменения/i)).not.toBeInTheDocument();
  });

  it('shows save button after editing first_name', async () => {
    renderProfile();
    const input = await screen.findByDisplayValue('Иван');
    fireEvent.change(input, { target: { value: 'Пётр' } });
    expect(screen.getByText(/Сохранить изменения/i)).toBeInTheDocument();
  });

  it('calls PATCH /api/v1/me/ with updated form data on save', async () => {
    mockPatch.mockResolvedValue({ data: { ...baseProfile, first_name: 'Пётр' } });
    renderProfile();
    const input = await screen.findByDisplayValue('Иван');
    fireEvent.change(input, { target: { value: 'Пётр' } });
    fireEvent.click(screen.getByText(/Сохранить изменения/i));
    await waitFor(() =>
      expect(mockPatch).toHaveBeenCalledWith('/api/v1/me/', expect.objectContaining({ first_name: 'Пётр' })),
    );
  });

  it('shows success toast after saving profile', async () => {
    mockPatch.mockResolvedValue({ data: baseProfile });
    const toast = await import('react-hot-toast');
    renderProfile();
    const input = await screen.findByDisplayValue('Иван');
    fireEvent.change(input, { target: { value: 'Пётр' } });
    fireEvent.click(screen.getByText(/Сохранить изменения/i));
    await waitFor(() => expect(toast.default.success).toHaveBeenCalledWith('Данные сохранены'));
  });

  it('shows error toast when save fails', async () => {
    mockPatch.mockRejectedValue(new Error('fail'));
    const toast = await import('react-hot-toast');
    renderProfile();
    const input = await screen.findByDisplayValue('Иван');
    fireEvent.change(input, { target: { value: 'Пётр' } });
    fireEvent.click(screen.getByText(/Сохранить изменения/i));
    await waitFor(() => expect(toast.default.error).toHaveBeenCalledWith('Ошибка при сохранении данных'));
  });

  it('hides save button after successful save', async () => {
    mockPatch.mockResolvedValue({ data: { ...baseProfile, first_name: 'Пётр' } });
    renderProfile();
    const input = await screen.findByDisplayValue('Иван');
    fireEvent.change(input, { target: { value: 'Пётр' } });
    fireEvent.click(screen.getByText(/Сохранить изменения/i));
    await waitFor(() => expect(screen.queryByText(/Сохранить изменения/i)).not.toBeInTheDocument());
  });
});

describe('ProfilePage — согласие 152-ФЗ', () => {
  it('shows "Принять" button when consent_date is null', async () => {
    setupMocks({ profile: { ...baseProfile, consent_date: null } });
    renderProfile();
    await waitFor(() => expect(screen.getByRole('button', { name: /Принять/i })).toBeInTheDocument());
  });

  it('shows accepted badge when consent_date is set', async () => {
    setupMocks({ profile: { ...baseProfile, consent_date: '2026-01-15T10:00:00Z' } });
    renderProfile();
    await waitFor(() => expect(screen.getByText(/✓ Принято/)).toBeInTheDocument());
    expect(screen.getByRole('button', { name: /Отозвать/i })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: /^Принять$/i })).not.toBeInTheDocument();
  });

  it('calls POST /api/v1/me/consent/ when "Принять" is clicked', async () => {
    setupMocks({ profile: { ...baseProfile, consent_date: null } });
    mockPost.mockResolvedValue({});
    renderProfile();
    const btn = await screen.findByRole('button', { name: /Принять/i });
    fireEvent.click(btn);
    await waitFor(() => expect(mockPost).toHaveBeenCalledWith('/api/v1/me/consent/'));
  });

  it('shows success toast after accepting consent', async () => {
    setupMocks({ profile: { ...baseProfile, consent_date: null } });
    mockPost.mockResolvedValue({});
    const toast = await import('react-hot-toast');
    renderProfile();
    const btn = await screen.findByRole('button', { name: /Принять/i });
    fireEvent.click(btn);
    await waitFor(() => expect(toast.default.success).toHaveBeenCalledWith('Согласие принято'));
  });

  it('shows demo notice after consent withdrawal confirmation', async () => {
    setupMocks({ profile: { ...baseProfile, consent_date: '2026-01-15T10:00:00Z' } });
    const toast = await import('react-hot-toast');
    renderProfile();
    const btn = await screen.findByRole('button', { name: /Отозвать/i });
    fireEvent.click(btn);
    fireEvent.click(await screen.findByRole('button', { name: /Отозвать согласие/i }));
    expect(toast.default.success).toHaveBeenCalledWith(
      'Демо: заявка на отзыв согласия зарегистрирована. Аккаунт в MVP не блокируется.',
    );
    expect(screen.getByText('Не принято')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /^Принять$/i })).toBeInTheDocument();
  });
});

describe('ProfilePage — согласие вишлиста', () => {
  it('shows wishlist consent toggle when wishlist is present', async () => {
    setupMocks({ wishlist: { ...baseWishlist, consent_aggregate_demand: false } });
    renderProfile();
    await waitFor(() => expect(screen.getByText(/Участие в аналитике спроса/i)).toBeInTheDocument());
    expect(screen.getByRole('checkbox', { name: /Участвовать в обезличенной аналитике/i })).not.toBeChecked();
  });

  it('shows checked state when consent_aggregate_demand is true', async () => {
    setupMocks({ wishlist: { ...baseWishlist, consent_aggregate_demand: true } });
    renderProfile();
    await waitFor(() =>
      expect(screen.getByRole('checkbox', { name: /Участвовать в обезличенной аналитике/i })).toBeChecked(),
    );
  });

  it('does not show wishlist section when wishlist fetch fails', async () => {
    setupMocks({ wishlist: null });
    renderProfile();
    await waitFor(() => expect(screen.getByText('Мой профиль')).toBeInTheDocument());
    expect(screen.queryByText(/Участие в аналитике спроса/i)).not.toBeInTheDocument();
  });

  it('calls PATCH /api/v1/wishlist/ when toggle is clicked', async () => {
    setupMocks({ wishlist: { ...baseWishlist, consent_aggregate_demand: false } });
    mockPatch.mockResolvedValue({ data: { ...baseWishlist, consent_aggregate_demand: true } });
    renderProfile();
    const checkbox = await screen.findByRole('checkbox', { name: /Участвовать в обезличенной аналитике/i });
    fireEvent.click(checkbox);
    await waitFor(() =>
      expect(mockPatch).toHaveBeenCalledWith('/api/v1/wishlist/', { consent_aggregate_demand: true }),
    );
  });

  it('shows success toast after enabling wishlist consent', async () => {
    setupMocks({ wishlist: { ...baseWishlist, consent_aggregate_demand: false } });
    mockPatch.mockResolvedValue({ data: { ...baseWishlist, consent_aggregate_demand: true } });
    const toast = await import('react-hot-toast');
    renderProfile();
    const checkbox = await screen.findByRole('checkbox', { name: /Участвовать в обезличенной аналитике/i });
    fireEvent.click(checkbox);
    await waitFor(() =>
      expect(toast.default.success).toHaveBeenCalledWith('Участие в аналитике включено'),
    );
  });

  it('shows success toast after disabling wishlist consent', async () => {
    setupMocks({ wishlist: { ...baseWishlist, consent_aggregate_demand: true } });
    mockPatch.mockResolvedValue({ data: { ...baseWishlist, consent_aggregate_demand: false } });
    const toast = await import('react-hot-toast');
    renderProfile();
    const checkbox = await screen.findByRole('checkbox', { name: /Участвовать в обезличенной аналитике/i });
    fireEvent.click(checkbox);
    await waitFor(() =>
      expect(toast.default.success).toHaveBeenCalledWith('Участие в аналитике отключено'),
    );
  });
});

describe('ProfilePage — история входов', () => {
  it('shows login history entries', async () => {
    setupMocks();
    renderProfile();
    await waitFor(() => expect(screen.getByText(/IP: 127\.0\.0\.1/)).toBeInTheDocument());
  });

  it('shows "Успешно" for successful logins and "Ошибка" for failures', async () => {
    setupMocks();
    renderProfile();
    await waitFor(() => {
      expect(screen.getByText('Успешно')).toBeInTheDocument();
      expect(screen.getByText('Ошибка')).toBeInTheDocument();
    });
  });

  it('shows failure reason when present', async () => {
    setupMocks();
    renderProfile();
    await waitFor(() => expect(screen.getByText(/Неверный пароль/)).toBeInTheDocument());
  });

  it('shows empty history message when no entries', async () => {
    setupMocks({ history: { results: [] } });
    renderProfile();
    await waitFor(() =>
      expect(screen.getByText(/История входов недоступна/i)).toBeInTheDocument(),
    );
  });

  it('shows 2FA status when disabled', async () => {
    setupMocks({ profile: { ...baseProfile, two_factor_enabled: false } });
    renderProfile();
    await waitFor(() => expect(screen.getByText(/✗ Отключена/)).toBeInTheDocument());
  });

  it('shows 2FA status when enabled', async () => {
    setupMocks({ profile: { ...baseProfile, two_factor_enabled: true } });
    renderProfile();
    await waitFor(() => expect(screen.getByText(/✓ Включена/)).toBeInTheDocument());
  });
});

describe('ProfilePage — модал удаления аккаунта', () => {
  beforeEach(() => setupMocks());

  it('does not show delete modal by default', async () => {
    renderProfile();
    await waitFor(() => expect(screen.getByText('Мой профиль')).toBeInTheDocument());
    expect(screen.queryByText(/Запросить удаление аккаунта/i)).not.toBeInTheDocument();
  });

  it('opens delete modal when "Запросить удаление" is clicked', async () => {
    renderProfile();
    const btn = await screen.findByText('Запросить удаление');
    fireEvent.click(btn);
    expect(screen.getByText(/Вы уверены/i)).toBeInTheDocument();
  });

  it('closes delete modal on "Отмена" click', async () => {
    renderProfile();
    const btn = await screen.findByText('Запросить удаление');
    fireEvent.click(btn);
    expect(screen.getByText(/Вы уверены/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /Отмена/i }));
    await waitFor(() =>
      expect(screen.queryByText(/Вы уверены/i)).not.toBeInTheDocument(),
    );
  });

  it('calls DELETE /api/v1/me/ when deletion is confirmed', async () => {
    mockDelete.mockResolvedValue({});
    renderProfile();
    const openBtn = await screen.findByText('Запросить удаление');
    fireEvent.click(openBtn);
    fireEvent.click(screen.getByRole('button', { name: /Подтвердить удаление/i }));
    await waitFor(() => expect(mockDelete).toHaveBeenCalledWith('/api/v1/me/'));
  });

  it('shows success toast after deletion confirmation', async () => {
    mockDelete.mockResolvedValue({});
    const toast = await import('react-hot-toast');
    renderProfile();
    const openBtn = await screen.findByText('Запросить удаление');
    fireEvent.click(openBtn);
    fireEvent.click(screen.getByRole('button', { name: /Подтвердить удаление/i }));
    await waitFor(() =>
      expect(toast.default.success).toHaveBeenCalledWith(
        expect.stringContaining('Запрос на удаление аккаунта принят'),
      ),
    );
  });

  it('shows error toast when deletion fails', async () => {
    mockDelete.mockRejectedValue(new Error('fail'));
    const toast = await import('react-hot-toast');
    renderProfile();
    const openBtn = await screen.findByText('Запросить удаление');
    fireEvent.click(openBtn);
    fireEvent.click(screen.getByRole('button', { name: /Подтвердить удаление/i }));
    await waitFor(() =>
      expect(toast.default.error).toHaveBeenCalledWith('Ошибка при отправке запроса на удаление'),
    );
  });

  it('closes modal after successful deletion', async () => {
    mockDelete.mockResolvedValue({});
    renderProfile();
    const openBtn = await screen.findByText('Запросить удаление');
    fireEvent.click(openBtn);
    fireEvent.click(screen.getByRole('button', { name: /Подтвердить удаление/i }));
    await waitFor(() =>
      expect(screen.queryByText(/Вы уверены/i)).not.toBeInTheDocument(),
    );
  });

  it('shows deletion requested banner when data_deletion_requested is true', async () => {
    setupMocks({ profile: { ...baseProfile, data_deletion_requested: true } });
    renderProfile();
    await waitFor(() =>
      expect(screen.getByText(/Запрос на удаление принят/i)).toBeInTheDocument(),
    );
    expect(screen.queryByText('Запросить удаление')).not.toBeInTheDocument();
  });
});
