import * as Sentry from '@sentry/react';

export interface SentryEnv {
  VITE_SENTRY_DSN?: string;
  VITE_SENTRY_ENVIRONMENT?: string;
  VITE_SENTRY_TRACES_SAMPLE_RATE?: string;
  VITE_SENTRY_RELEASE?: string;
  MODE?: string;
}

export function initSentryFromEnv(
  env: SentryEnv,
  initFn: typeof Sentry.init = Sentry.init,
): boolean {
  const dsn = env.VITE_SENTRY_DSN;
  if (!dsn) {
    return false;
  }
  const parsedRate = Number(env.VITE_SENTRY_TRACES_SAMPLE_RATE ?? 0.1);
  const tracesSampleRate = Number.isFinite(parsedRate) ? parsedRate : 0.1;
  const initOptions: Parameters<typeof Sentry.init>[0] = {
    dsn,
    environment: env.VITE_SENTRY_ENVIRONMENT ?? env.MODE,
    tracesSampleRate,
  };
  if (env.VITE_SENTRY_RELEASE) {
    initOptions.release = env.VITE_SENTRY_RELEASE;
  }
  initFn(initOptions);
  return true;
}
