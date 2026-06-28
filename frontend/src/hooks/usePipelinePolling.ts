import { useEffect, useRef } from 'react';
import api from '../api/client';

export interface PipelineStep {
  id: number;
  agent_name: string;
  status: string;
  output: string | null;
  order: number;
  created_at: string;
  completed_at: string | null;
}

export interface PipelineStatusResponse {
  id: number;
  status: string;
  steps: PipelineStep[];
  task: string;
  result: string | null;
  created_at: string;
  updated_at: string;
}

export interface PipelineResultResponse {
  pipeline_id: number;
  status: string;
  result: string;
  task: string;
  completed_at: string;
}

const POLL_INTERVAL_MS = 2000;
const TERMINAL_STATUSES = new Set(['COMPLETED', 'FAILED']);

interface UsePipelinePollingOptions {
  pipelineId: number | null;
  onStatusUpdate?: (data: PipelineStatusResponse) => void;
  onComplete: (result: string) => void;
  onError: (message: string) => void;
}

export function usePipelinePolling({
  pipelineId,
  onStatusUpdate,
  onComplete,
  onError,
}: UsePipelinePollingOptions): void {
  const intervalRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const activeRef = useRef(true);

  useEffect(() => {
    if (pipelineId === null) return;

    activeRef.current = true;

    const poll = async () => {
      if (!activeRef.current) return;
      try {
        const statusRes = await api.get<PipelineStatusResponse>(
          `/api/v1/ai/agent/${pipelineId}/status/`,
        );
        const data = statusRes.data;

        if (!activeRef.current) return;

        if (onStatusUpdate) {
          onStatusUpdate(data);
        }

        if (TERMINAL_STATUSES.has(data.status)) {
          if (intervalRef.current !== null) {
            clearInterval(intervalRef.current);
            intervalRef.current = null;
          }

          if (data.status === 'COMPLETED') {
            try {
              const resultRes = await api.get<PipelineResultResponse>(
                `/api/v1/ai/agent/${pipelineId}/result/`,
              );
              if (activeRef.current) {
                onComplete(resultRes.data.result ?? '');
              }
            } catch {
              if (activeRef.current) {
                onComplete(data.result ?? '');
              }
            }
          } else {
            if (activeRef.current) {
              onError('Агентный пайплайн завершился с ошибкой. Попробуйте переформулировать запрос.');
            }
          }
        }
      } catch {
        if (activeRef.current) {
          onError('Ошибка при получении статуса анализа.');
          if (intervalRef.current !== null) {
            clearInterval(intervalRef.current);
            intervalRef.current = null;
          }
        }
      }
    };

    poll();
    intervalRef.current = setInterval(poll, POLL_INTERVAL_MS);

    return () => {
      activeRef.current = false;
      if (intervalRef.current !== null) {
        clearInterval(intervalRef.current);
        intervalRef.current = null;
      }
    };
  }, [pipelineId]);
}
