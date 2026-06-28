import { describe, it, expect, vi } from 'vitest';
import { initSentryFromEnv } from '../sentry';

describe('initSentryFromEnv', () => {
  it('does not call Sentry.init when DSN is empty', () => {
    const initFn = vi.fn();
    const called = initSentryFromEnv({ VITE_SENTRY_DSN: '' }, initFn);
    expect(called).toBe(false);
    expect(initFn).not.toHaveBeenCalled();
  });

  it('does not call Sentry.init when DSN is undefined', () => {
    const initFn = vi.fn();
    const called = initSentryFromEnv({}, initFn);
    expect(called).toBe(false);
    expect(initFn).not.toHaveBeenCalled();
  });

  it('calls Sentry.init with DSN, environment, and parsed tracesSampleRate', () => {
    const initFn = vi.fn();
    const called = initSentryFromEnv(
      {
        VITE_SENTRY_DSN: 'https://abc@sentry.io/123',
        VITE_SENTRY_ENVIRONMENT: 'preprod',
        VITE_SENTRY_TRACES_SAMPLE_RATE: '0.25',
        MODE: 'production',
      },
      initFn,
    );
    expect(called).toBe(true);
    expect(initFn).toHaveBeenCalledOnce();
    expect(initFn).toHaveBeenCalledWith({
      dsn: 'https://abc@sentry.io/123',
      environment: 'preprod',
      tracesSampleRate: 0.25,
    });
  });

  it('falls back to MODE when VITE_SENTRY_ENVIRONMENT is missing', () => {
    const initFn = vi.fn();
    initSentryFromEnv(
      { VITE_SENTRY_DSN: 'https://abc@sentry.io/123', MODE: 'development' },
      initFn,
    );
    expect(initFn).toHaveBeenCalledWith(
      expect.objectContaining({ environment: 'development' }),
    );
  });

  it('defaults tracesSampleRate to 0.1 when not provided', () => {
    const initFn = vi.fn();
    initSentryFromEnv({ VITE_SENTRY_DSN: 'https://abc@sentry.io/123' }, initFn);
    expect(initFn).toHaveBeenCalledWith(
      expect.objectContaining({ tracesSampleRate: 0.1 }),
    );
  });

  it('falls back to 0.1 when tracesSampleRate is non-numeric (NaN)', () => {
    const initFn = vi.fn();
    initSentryFromEnv(
      {
        VITE_SENTRY_DSN: 'https://abc@sentry.io/123',
        VITE_SENTRY_TRACES_SAMPLE_RATE: 'not-a-number',
      },
      initFn,
    );
    expect(initFn).toHaveBeenCalledWith(
      expect.objectContaining({ tracesSampleRate: 0.1 }),
    );
  });

  it('does not pass release when VITE_SENTRY_RELEASE is missing', () => {
    const initFn = vi.fn();
    initSentryFromEnv({ VITE_SENTRY_DSN: 'https://abc@sentry.io/123' }, initFn);
    const opts = initFn.mock.calls[0][0] as Record<string, unknown>;
    expect(opts).not.toHaveProperty('release');
  });

  it('does not pass release when VITE_SENTRY_RELEASE is empty string', () => {
    const initFn = vi.fn();
    initSentryFromEnv(
      { VITE_SENTRY_DSN: 'https://abc@sentry.io/123', VITE_SENTRY_RELEASE: '' },
      initFn,
    );
    const opts = initFn.mock.calls[0][0] as Record<string, unknown>;
    expect(opts).not.toHaveProperty('release');
  });

  it('passes release when VITE_SENTRY_RELEASE is set', () => {
    const initFn = vi.fn();
    initSentryFromEnv(
      {
        VITE_SENTRY_DSN: 'https://abc@sentry.io/123',
        VITE_SENTRY_RELEASE: 'electronics-network@abc1234',
      },
      initFn,
    );
    expect(initFn).toHaveBeenCalledWith(
      expect.objectContaining({ release: 'electronics-network@abc1234' }),
    );
  });
});
