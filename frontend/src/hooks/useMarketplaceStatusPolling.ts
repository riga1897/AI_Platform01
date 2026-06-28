import { useEffect, useRef, useState } from 'react';
import api from '../api/client';

export interface MarketplaceStatus {
  marketplace_id: string;
  name: string;
  configured: boolean;
  reachable: boolean | null;
  env_hint: string;
}

const POLL_INTERVAL_MS = 3 * 60 * 1000;

export function useMarketplaceStatusPolling(): MarketplaceStatus[] | null {
  const [statuses, setStatuses] = useState<MarketplaceStatus[] | null>(null);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const cancelledRef = useRef(false);

  useEffect(() => {
    cancelledRef.current = false;

    const fetchStatuses = () => {
      api
        .get<MarketplaceStatus[]>('/api/v1/marketplace/status/')
        .then((res) => {
          if (!cancelledRef.current) setStatuses(res.data);
        })
        .catch(() => {});
    };

    const startInterval = () => {
      if (timerRef.current !== null) return;
      fetchStatuses();
      timerRef.current = setInterval(fetchStatuses, POLL_INTERVAL_MS);
    };

    const stopInterval = () => {
      if (timerRef.current !== null) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    };

    const handleVisibilityChange = () => {
      if (document.hidden) {
        stopInterval();
      } else {
        startInterval();
      }
    };

    document.addEventListener('visibilitychange', handleVisibilityChange);

    if (!document.hidden) {
      startInterval();
    }

    return () => {
      cancelledRef.current = true;
      stopInterval();
      document.removeEventListener('visibilitychange', handleVisibilityChange);
    };
  }, []);

  return statuses;
}
