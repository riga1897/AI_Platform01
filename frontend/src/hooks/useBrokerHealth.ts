import { useState, useEffect, useRef } from 'react';

export type BrokerStatus = 'ok' | 'degraded' | 'error' | 'unknown';

export interface BrokerHealth {
  status: BrokerStatus;
  broker_type?: string;
  detail?: string;
  loading: boolean;
}

const POLL_INTERVAL_MS = 30_000;

export function useBrokerHealth(enabled: boolean = true): BrokerHealth {
  const [health, setHealth] = useState<BrokerHealth>({ status: 'unknown', loading: true });
  const lastErrorReported = useRef(false);

  useEffect(() => {
    if (!enabled) {
      setHealth({ status: 'unknown', loading: false });
      return;
    }

    let cancelled = false;

    async function fetchHealth() {
      try {
        const res = await fetch('/worker-healthz/', { cache: 'no-store' });
        const data = await res.json();
        if (!cancelled) {
          const status: BrokerStatus =
            data.status === 'ok' || data.status === 'degraded' || data.status === 'error'
              ? data.status
              : 'unknown';

          setHealth({
            status,
            broker_type: data.broker_type,
            detail: data.detail,
            loading: false,
          });

          if (status === 'error' && !lastErrorReported.current) {
            lastErrorReported.current = true;
            import('@sentry/react')
              .then((Sentry) => {
                Sentry.captureMessage('Celery broker is unreachable (status=error)', {
                  level: 'error',
                  tags: { broker_type: data.broker_type ?? 'unknown' },
                });
              })
              .catch(() => {});
          } else if (status !== 'error') {
            lastErrorReported.current = false;
          }
        }
      } catch {
        if (!cancelled) {
          setHealth({ status: 'error', loading: false });
          if (!lastErrorReported.current) {
            lastErrorReported.current = true;
            import('@sentry/react')
              .then((Sentry) => {
                Sentry.captureMessage('Celery broker health endpoint unreachable', {
                  level: 'error',
                  tags: { broker_type: 'unknown' },
                });
              })
              .catch(() => {});
          }
        }
      }
    }

    fetchHealth();
    const timer = setInterval(fetchHealth, POLL_INTERVAL_MS);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [enabled]);

  return health;
}
