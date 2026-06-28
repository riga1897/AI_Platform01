import { useEffect, useState } from 'react';
import api from '../api/client';

let cachedRagEnabled: boolean | null = null;
let ragConfigCachedAt = 0;
let ragConfigRequest: Promise<boolean> | null = null;
const RAG_CONFIG_CACHE_TTL_MS = 60_000;

function fetchRagEnabled(): Promise<boolean> {
  if (cachedRagEnabled !== null && Date.now() - ragConfigCachedAt < RAG_CONFIG_CACHE_TTL_MS) {
    return Promise.resolve(cachedRagEnabled as boolean);
  }
  if (!ragConfigRequest) {
    ragConfigRequest = api
      .get<{ enabled: boolean }>('/api/v1/ai/rag/config/')
      .then((r) => {
        const enabled = Boolean(r.data?.enabled);
        cachedRagEnabled = enabled;
        ragConfigCachedAt = Date.now();
        return enabled;
      })
      .catch(() => {
        cachedRagEnabled = false;
        ragConfigCachedAt = Date.now();
        return false;
      })
      .finally(() => {
        ragConfigRequest = null;
      });
  }
  return ragConfigRequest;
}

export function useRagEnabled(): boolean {
  const [enabled, setEnabled] = useState<boolean>(cachedRagEnabled ?? true);
  useEffect(() => {
    let cancelled = false;
    fetchRagEnabled().then((value) => {
      if (!cancelled) setEnabled(value);
    });
    return () => {
      cancelled = true;
    };
  }, []);
  return enabled;
}
