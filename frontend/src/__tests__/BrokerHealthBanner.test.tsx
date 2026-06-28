import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { render, screen, waitFor, cleanup, act } from '@testing-library/react';
import { renderHook } from '@testing-library/react';
import BrokerHealthBanner from '../components/BrokerHealthBanner';
import { useBrokerHealth } from '../hooks/useBrokerHealth';

function mockFetch(data: object) {
  vi.spyOn(globalThis, 'fetch').mockResolvedValue({
    ok: true,
    json: async () => data,
  } as Response);
}

function renderBanner(isAdminOrEmployee: boolean) {
  return render(<BrokerHealthBanner isAdminOrEmployee={isAdminOrEmployee} />);
}

describe('BrokerHealthBanner', () => {
  beforeEach(() => {
    mockFetch({ status: 'ok', broker_type: 'redis' });
  });

  afterEach(() => {
    cleanup();
    vi.restoreAllMocks();
  });

  it('renders nothing for non-admin/employee users', () => {
    renderBanner(false);
    expect(screen.queryByTestId('broker-health-banner')).not.toBeInTheDocument();
  });

  it('renders nothing while loading (no banner yet)', () => {
    renderBanner(true);
    expect(screen.queryByTestId('broker-health-banner')).not.toBeInTheDocument();
  });

  it('renders nothing when status is ok', async () => {
    renderBanner(true);
    await waitFor(() =>
      expect(globalThis.fetch).toHaveBeenCalledWith('/worker-healthz/', expect.any(Object)),
    );
    expect(screen.queryByTestId('broker-health-banner')).not.toBeInTheDocument();
  });

  it('shows degraded warning banner when broker is sqla', async () => {
    mockFetch({ status: 'degraded', broker_type: 'sqla' });

    renderBanner(true);

    await waitFor(() => {
      expect(screen.getByTestId('broker-health-banner')).toBeInTheDocument();
    });

    const banner = screen.getByTestId('broker-health-banner');
    expect(banner.getAttribute('data-status')).toBe('degraded');
    expect(screen.getByTestId('broker-health-message').textContent).toContain('SQLAlchemy');
  });

  it('shows error banner when broker is unreachable', async () => {
    mockFetch({ status: 'error', broker_type: 'unknown' });

    renderBanner(true);

    await waitFor(() => {
      expect(screen.getByTestId('broker-health-banner')).toBeInTheDocument();
    });

    const banner = screen.getByTestId('broker-health-banner');
    expect(banner.getAttribute('data-status')).toBe('error');
    expect(screen.getByTestId('broker-health-message').textContent).toContain('недоступен');
  });

  it('shows error banner when fetch itself throws', async () => {
    vi.spyOn(globalThis, 'fetch').mockRejectedValue(new Error('Network failure'));

    renderBanner(true);

    await waitFor(() => {
      expect(screen.getByTestId('broker-health-banner')).toBeInTheDocument();
    });

    expect(screen.getByTestId('broker-health-banner').getAttribute('data-status')).toBe('error');
  });

  it('uses server-supplied detail message when present', async () => {
    const detail = 'Custom detail from server';
    mockFetch({ status: 'degraded', broker_type: 'sqla', detail });

    renderBanner(true);

    await waitFor(() => {
      expect(screen.getByTestId('broker-health-message').textContent).toBe(detail);
    });
  });
});

describe('useBrokerHealth — polling lifecycle', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    mockFetch({ status: 'ok', broker_type: 'redis' });
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('polls again after 30 s and clears interval on unmount', async () => {
    const clearIntervalSpy = vi.spyOn(globalThis, 'clearInterval');

    const { unmount } = renderHook(() => useBrokerHealth(true));

    await act(async () => {
      await Promise.resolve();
    });

    expect(globalThis.fetch).toHaveBeenCalledTimes(1);

    await act(async () => {
      vi.advanceTimersByTime(30_000);
      await Promise.resolve();
    });

    expect(globalThis.fetch).toHaveBeenCalledTimes(2);

    unmount();

    expect(clearIntervalSpy).toHaveBeenCalled();
  });

  it('does not poll when disabled', async () => {
    renderHook(() => useBrokerHealth(false));

    await act(async () => {
      vi.advanceTimersByTime(60_000);
      await Promise.resolve();
    });

    expect(globalThis.fetch).not.toHaveBeenCalled();
  });
});
