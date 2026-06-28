import { describe, it, expect, vi, beforeEach } from 'vitest';

vi.mock('@sentry/react', () => ({
  init: vi.fn(),
}));

import * as Sentry from '@sentry/react';
import { initSentryFromEnv } from '../sentry';

describe('initSentryFromEnv with mocked @sentry/react', () => {
  beforeEach(() => {
    vi.mocked(Sentry.init).mockClear();
  });

  it('does NOT call Sentry.init when DSN is empty (default initFn)', () => {
    const called = initSentryFromEnv({ VITE_SENTRY_DSN: '' });
    expect(called).toBe(false);
    expect(Sentry.init).not.toHaveBeenCalled();
  });

  it('does NOT call Sentry.init when DSN is undefined (default initFn)', () => {
    const called = initSentryFromEnv({});
    expect(called).toBe(false);
    expect(Sentry.init).not.toHaveBeenCalled();
  });

  it('calls Sentry.init with DSN when DSN is provided (default initFn)', () => {
    const called = initSentryFromEnv({
      VITE_SENTRY_DSN: 'https://abc@sentry.io/123',
      VITE_SENTRY_ENVIRONMENT: 'prod',
      VITE_SENTRY_RELEASE: 'electronics-network@abc1234',
    });
    expect(called).toBe(true);
    expect(Sentry.init).toHaveBeenCalledOnce();
    expect(Sentry.init).toHaveBeenCalledWith(
      expect.objectContaining({
        dsn: 'https://abc@sentry.io/123',
        environment: 'prod',
        release: 'electronics-network@abc1234',
      }),
    );
  });
});
