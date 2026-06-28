import { useCallback, useEffect, useRef, useState } from 'react';
import { Link, useLocation } from 'react-router-dom';
import api, { tokenStorage } from '../api/client';
import toast from 'react-hot-toast';
import { calcProgress } from './agentUtils';
import type { AgentStep } from './agentUtils';
import StepRow from './StepRow';
import { ZonePageHero } from '../components/ZonePageHero';
import { Button } from '../components/ui/Button';

const EMPTY_LLM_ERROR_MARKER = 'received an empty response from the llm provider';

function isEmptyLLMResponseError(result: string | null): boolean {
  if (!result) return false;
  return result.toLowerCase().includes(EMPTY_LLM_ERROR_MARKER);
}

interface Pipeline {
  id: number;
  task: string;
  status: string;
  result: string | null;
  created_at: string;
  updated_at: string;
  steps: AgentStep[];
}

interface PipelineListItem {
  id: number;
  task: string;
  status: string;
  created_at: string;
  updated_at: string;
}

interface RunResponse {
  pipeline_id: number;
  status: string;
  message?: string;
  questions?: string[];
}

const STATUS_LABEL: Record<string, string> = {
  PENDING: 'Ожидание',
  RUNNING: 'Выполняется',
  AWAITING_REPLY: 'Ожидает ответа',
  COMPLETED: 'Завершён',
  FAILED: 'Ошибка',
};

const POLL_INTERVAL_MS = 2000;

function buildStreamUrl(pipelineId: number): string | null {
  const token = tokenStorage.getAccess();
  if (!token) return null;
  return `/api/v1/ai/agent/${pipelineId}/stream/?token=${encodeURIComponent(token)}`;
}

function formatDate(isoString: string): string {
  try {
    const d = new Date(isoString);
    if (isNaN(d.getTime())) return '';
    return d.toLocaleString('ru-RU', {
      day: '2-digit',
      month: '2-digit',
      year: '2-digit',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return '';
  }
}

function truncateTask(task: string, maxLen = 80): string {
  return task.length > maxLen ? task.slice(0, maxLen) + '…' : task;
}

export default function AgentPage() {
  const location = useLocation();
  const [task, setTask] = useState('');
  const [loading, setLoading] = useState(false);
  const [pipeline, setPipeline] = useState<Pipeline | null>(null);
  const [diagQuestions, setDiagQuestions] = useState<string[]>([]);
  const [reply, setReply] = useState('');
  const [replyLoading, setReplyLoading] = useState(false);
  const [copied, setCopied] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const sseRef = useRef<EventSource | null>(null);

  const [history, setHistory] = useState<PipelineListItem[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(true);
  const prevPipelineStatusRef = useRef<string | null>(null);

  // Предзаполняем задачу из состояния навигации, например из карточек workspace.
  useEffect(() => {
    const state = location.state as { initialTask?: string } | null;
    if (state?.initialTask) {
      setTask(state.initialTask);
    }
  }, [location.state]);

  const stopPolling = useCallback(() => {
    if (pollRef.current !== null) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
  }, []);

  const stopSSE = useCallback(() => {
    if (sseRef.current !== null) {
      sseRef.current.close();
      sseRef.current = null;
    }
  }, []);

  const fetchHistory = useCallback(async () => {
    setHistoryLoading(true);
    try {
      const res = await api.get<PipelineListItem[]>('/api/v1/ai/agent/');
      const data = res.data;
      setHistory(Array.isArray(data) ? data : []);
    } catch {
      // Тихо игнорируем: история не критична.
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchHistory();
  }, [fetchHistory]);

  const fetchStatus = useCallback(async (id: number) => {
    try {
      const res = await api.get<Pipeline>(`/api/v1/ai/agent/${id}/status/`);
      const data = res.data;
      setPipeline(data);
      if (data.status === 'COMPLETED' || data.status === 'FAILED') {
        stopPolling();
        fetchHistory();
      }
    } catch {
      stopPolling();
      toast.error('Не удалось получить статус pipeline');
    }
  }, [stopPolling, fetchHistory]);

  const startPolling = useCallback((id: number) => {
    stopPolling();
    fetchStatus(id);
    pollRef.current = setInterval(() => fetchStatus(id), POLL_INTERVAL_MS);
  }, [fetchStatus, stopPolling]);

  const startSSE = useCallback((id: number, onFallback: () => void) => {
    stopSSE();

    if (typeof EventSource === 'undefined') {
      onFallback();
      return;
    }

    const url = buildStreamUrl(id);
    if (!url) {
      onFallback();
      return;
    }

    let connected = false;
    const es = new EventSource(url);
    sseRef.current = es;

    es.onopen = () => {
      connected = true;
    };

    es.onmessage = (ev: MessageEvent) => {
      connected = true;
      try {
        const data: Pipeline = JSON.parse(ev.data as string);
        setPipeline((prev) => ({ ...(prev ?? data), ...data }));
        if (data.status === 'COMPLETED' || data.status === 'FAILED') {
          es.close();
          sseRef.current = null;
          fetchHistory();
        }
      } catch {
        // Некорректный JSON: игнорируем отдельное событие.
      }
    };

    es.addEventListener('error', (ev: Event) => {
      es.close();
      sseRef.current = null;
      if (!connected) {
        // Соединение не установилось: переходим на polling.
        onFallback();
      }
      // Если соединение оборвалось в середине потока, переходим на polling
      // и продолжаем с последнего известного состояния.
      if (connected) {
        onFallback();
      }
      void ev;
    });

    es.addEventListener('timeout', () => {
      es.close();
      sseRef.current = null;
      onFallback();
    });
  }, [stopSSE, fetchHistory]);

  useEffect(() => {
    return () => {
      stopPolling();
      stopSSE();
    };
  }, [stopPolling, stopSSE]);

  useEffect(() => {
    const prevStatus = prevPipelineStatusRef.current;
    prevPipelineStatusRef.current = pipeline?.status ?? null;

    if (
      pipeline?.status === 'FAILED' &&
      prevStatus !== 'FAILED' &&
      isEmptyLLMResponseError(pipeline.result)
    ) {
      toast.error('AI-провайдер вернул пустой ответ. Попробуйте повторить запрос.');
    }
  }, [pipeline]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!task.trim()) return;
    setLoading(true);
    setDiagQuestions([]);
    setPipeline(null);
    stopSSE();
    try {
      const res = await api.post<RunResponse>('/api/v1/ai/agent/run/', { task });
      const data = res.data;
      if (data.questions && data.questions.length > 0) {
        setDiagQuestions(data.questions);
      }
      await fetchStatus(data.pipeline_id);
      // Сначала пробуем SSE, при недоступности или ошибке переходим на polling.
      startSSE(data.pipeline_id, () => startPolling(data.pipeline_id));
      fetchHistory();
    } catch {
      toast.error('Не удалось запустить pipeline');
    } finally {
      setLoading(false);
    }
  };

  const handleReply = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!pipeline || !reply.trim()) return;
    setReplyLoading(true);
    stopSSE();
    try {
      const res = await api.post<RunResponse>(`/api/v1/ai/agent/${pipeline.id}/reply/`, { reply });
      const data = res.data;
      setReply('');
      if (data.questions && data.questions.length > 0) {
        setDiagQuestions(data.questions);
      } else {
        setDiagQuestions([]);
      }
      // Сначала пробуем SSE, при недоступности или ошибке переходим на polling.
      startSSE(pipeline.id, () => startPolling(pipeline.id));
    } catch {
      toast.error('Не удалось отправить ответ');
    } finally {
      setReplyLoading(false);
    }
  };

  const handleCopy = async () => {
    if (!pipeline?.result) return;
    try {
      await navigator.clipboard.writeText(pipeline.result);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      toast.error('Не удалось скопировать');
    }
  };

  const handleReset = () => {
    stopPolling();
    stopSSE();
    setPipeline(null);
    setDiagQuestions([]);
    setTask('');
    setReply('');
    fetchHistory();
  };

  const handleRetry = () => {
    const savedTask = pipeline?.task ?? task;
    stopPolling();
    stopSSE();
    setPipeline(null);
    setDiagQuestions([]);
    setReply('');
    setTask(savedTask);
  };

  const handleCancel = async () => {
    if (!pipeline) return;
    try {
      await api.post(`/api/v1/ai/agent/${pipeline.id}/cancel/`);
      stopPolling();
      stopSSE();
      setPipeline(prev => prev ? { ...prev, status: 'FAILED', result: 'Отменено пользователем.' } : null);
      toast.success('Задача отменена');
      fetchHistory();
    } catch {
      toast.error('Не удалось отменить задачу');
    }
  };

  const handleDelete = async (id: number, e: React.MouseEvent) => {
    e.stopPropagation();
    try {
      await api.delete(`/api/v1/ai/agent/${id}/`);
      if (pipeline?.id === id) {
        stopPolling();
        stopSSE();
        setPipeline(null);
        setDiagQuestions([]);
        setTask('');
        setReply('');
      }
      setHistory((prev) => prev.filter((h) => h.id !== id));
      toast.success('Задача удалена');
    } catch {
      toast.error('Не удалось удалить задачу');
    }
  };

  const handleDeleteAll = async () => {
    try {
      await api.delete('/api/v1/ai/agent/');
      stopPolling();
      stopSSE();
      setPipeline(null);
      setDiagQuestions([]);
      setTask('');
      setReply('');
      // Рефетч вместо слепого сброса: RUNNING-пайплайны не удаляются на сервере
      // и должны остаться в истории.
      await fetchHistory();
      toast.success('История очищена');
    } catch {
      toast.error('Не удалось очистить историю');
    }
  };

  const handleHistoryClick = async (item: PipelineListItem) => {
    stopPolling();
    stopSSE();
    setDiagQuestions([]);
    setReply('');
    try {
      const res = await api.get<Pipeline>(`/api/v1/ai/agent/${item.id}/status/`);
      setPipeline(res.data);
      if (res.data.status === 'RUNNING' || res.data.status === 'PENDING') {
        startSSE(item.id, () => startPolling(item.id));
      } else if (res.data.status === 'AWAITING_REPLY') {
        startPolling(item.id);
      }
    } catch {
      toast.error('Не удалось загрузить pipeline из истории');
    }
  };

  const isAwaiting = pipeline?.status === 'AWAITING_REPLY';
  const isCompleted = pipeline?.status === 'COMPLETED';
  const isFailed = pipeline?.status === 'FAILED';
  const isActive = pipeline?.status === 'RUNNING' || pipeline?.status === 'PENDING';

  const progressPct = pipeline ? calcProgress(pipeline.steps) : 0;
  const showDeterminate = pipeline && pipeline.steps.length > 0;

  return (
    <div style={s.page}>
      <ZonePageHero
        zone="ai"
        eyebrow="Decision layer"
        title="AI Studio"
        subtitle="Слой принятия решений между витриной спроса, B2B-закупкой и операциями. Опишите бизнес-задачу — система соберет план, уточнит пробелы и вернет результат пайплайна."
      >
        <Link to="/agent-history" style={{ textDecoration: 'none' }}>
          <Button variant="secondary" aria-label="Открыть журнал запусков">
            История запусков
          </Button>
        </Link>
      </ZonePageHero>

      {!pipeline && (
        <div style={s.card}>
          <form onSubmit={handleSubmit}>
            <label style={s.label}>Задача</label>
            <textarea
              style={s.textarea}
              rows={5}
              placeholder="Например: проанализируй рынок смартфонов 2024 и предложи топ-3 стратегии для выхода на маркетплейсы..."
              value={task}
              onChange={(e) => setTask(e.target.value)}
              disabled={loading}
            />
            <button style={{ ...s.btn, ...(loading ? s.btnDisabled : {}) }} type="submit" disabled={loading}>
              {loading ? '⏳ Запуск…' : '▶ Запустить'}
            </button>
          </form>
        </div>
      )}

      {pipeline && (
        <div>
          <div style={s.pipelineMeta}>
            <div style={{ flex: 1 }}>
              <span style={s.metaLabel}>Задача: </span>
              <span style={s.metaValue}>{pipeline.task}</span>
            </div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <StatusBadge status={pipeline.status} />
              {isActive && (
                <button style={s.cancelBtn} onClick={handleCancel}>
                  ⏹ Отменить
                </button>
              )}
              <button style={s.resetBtn} onClick={handleReset}>
                ✕ Новая задача
              </button>
            </div>
          </div>

          {(isActive || isCompleted || isFailed) && (
            <div style={s.progressWrap}>
              <div style={s.progressBar}>
                {showDeterminate ? (
                  <div
                    style={{
                      ...s.progressInnerDeterminate,
                      width: `${isCompleted ? 100 : progressPct}%`,
                      background: isFailed ? '#ef4444' : isCompleted ? '#22c55e' : '#2563eb',
                    }}
                  />
                ) : (
                  <div style={s.progressInnerIndeterminate} />
                )}
              </div>
              {pipeline.steps.length > 0 && (
                <div style={s.progressLabel}>
                  {isCompleted
                    ? `Завершено: ${pipeline.steps.length} / ${pipeline.steps.length} шагов`
                    : isFailed
                    ? `Ошибка на шаге ${pipeline.steps.filter(s => s.status === 'COMPLETED').length + 1} из ${pipeline.steps.length}`
                    : `Выполнено ${pipeline.steps.filter(s => s.status === 'COMPLETED').length} из ${pipeline.steps.length} шагов`}
                </div>
              )}
            </div>
          )}

          {pipeline.steps.length > 0 && (
            <div style={s.card}>
              <div style={s.sectionTitle}>Шаги пайплайна</div>
              <div style={s.stepList}>
                {[...pipeline.steps]
                  .sort((a, b) => a.order - b.order)
                  .map((step) => (
                    <StepRow key={step.id} step={step} />
                  ))}
              </div>
            </div>
          )}

          {isAwaiting && diagQuestions.length > 0 && (
            <div style={{ ...s.card, borderLeftWidth: 4, borderLeftStyle: 'solid', borderLeftColor: '#f59e0b' }}>
              <div style={s.sectionTitle}>🔍 Уточняющие вопросы (Diagnost)</div>
              <ul style={s.questionList}>
                {diagQuestions.map((q, i) => (
                  <li key={i} style={s.questionItem}>{q}</li>
                ))}
              </ul>
              <form onSubmit={handleReply} style={{ marginTop: 16 }}>
                <label style={s.label}>Ваш ответ</label>
                <textarea
                  style={s.textarea}
                  rows={4}
                  placeholder="Ответьте на вопросы агента..."
                  value={reply}
                  onChange={(e) => setReply(e.target.value)}
                  disabled={replyLoading}
                />
                <button
                  style={{ ...s.btn, ...(replyLoading ? s.btnDisabled : {}) }}
                  type="submit"
                  disabled={replyLoading}
                >
                  {replyLoading ? '⏳ Отправка…' : '📨 Отправить ответ'}
                </button>
              </form>
            </div>
          )}

          {isAwaiting && diagQuestions.length === 0 && (
            <div style={{ ...s.card, borderLeftWidth: 4, borderLeftStyle: 'solid', borderLeftColor: '#f59e0b' }}>
              <div style={s.sectionTitle}>🔍 Ожидает вашего ответа</div>
              <form onSubmit={handleReply}>
                <label style={s.label}>Ваш ответ</label>
                <textarea
                  style={s.textarea}
                  rows={4}
                  placeholder="Ответьте на уточняющие вопросы..."
                  value={reply}
                  onChange={(e) => setReply(e.target.value)}
                  disabled={replyLoading}
                />
                <button
                  style={{ ...s.btn, ...(replyLoading ? s.btnDisabled : {}) }}
                  type="submit"
                  disabled={replyLoading}
                >
                  {replyLoading ? '⏳ Отправка…' : '📨 Отправить ответ'}
                </button>
              </form>
            </div>
          )}

          {isCompleted && (
            <div style={{ ...s.card, borderLeftWidth: 4, borderLeftStyle: 'solid', borderLeftColor: '#22c55e' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
                <div style={s.sectionTitle}>✅ Результат</div>
                <div style={{ display: 'flex', gap: 8 }}>
                  {pipeline.result && (
                    <button style={s.copyBtn} onClick={handleCopy}>
                      {copied ? '✓ Скопировано' : '📋 Копировать'}
                    </button>
                  )}
                  <button style={s.resetBtn} onClick={handleReset}>
                    ✕ Новая задача
                  </button>
                </div>
              </div>
              {pipeline.result ? (
                <pre style={s.result}>{pipeline.result}</pre>
              ) : (
                <p style={{ color: '#16a34a', margin: 0 }}>Pipeline completed successfully.</p>
              )}
            </div>
          )}

          {isFailed && (
            <div style={{ ...s.card, borderLeftWidth: 4, borderLeftStyle: 'solid', borderLeftColor: isEmptyLLMResponseError(pipeline.result) ? '#f59e0b' : '#ef4444' }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
                <div style={s.sectionTitle}>
                  {isEmptyLLMResponseError(pipeline.result)
                    ? '⚠️ Нет ответа от AI-провайдера'
                    : '❌ Ошибка выполнения'}
                </div>
                <button style={isEmptyLLMResponseError(pipeline.result) ? s.retryBtnWarning : s.retryBtn} onClick={handleRetry}>
                  🔄 Повторить
                </button>
              </div>
              {isEmptyLLMResponseError(pipeline.result) ? (
                <p style={{ color: '#92400e', margin: 0 }}>
                  AI-провайдер вернул пустой ответ. Проверьте настройки API-ключа и попробуйте снова.
                </p>
              ) : (
                <p style={{ color: '#ef4444', margin: 0 }}>
                  {pipeline.result || 'Произошла ошибка при выполнении задачи.'}
                </p>
              )}
            </div>
          )}
        </div>
      )}

      {/* History panel — always visible when there are past pipelines */}
      <div style={s.historyPanel} data-testid="pipeline-history-panel">
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <button
            style={s.historyToggle}
            onClick={() => setHistoryOpen((v) => !v)}
            aria-expanded={historyOpen}
          >
            <span style={s.historyToggleIcon}>{historyOpen ? '▾' : '▸'}</span>
            <span>История запусков</span>
            {history.length > 0 && (
              <span style={s.historyBadge}>{history.length}</span>
            )}
            {historyLoading && <span style={s.historySpinner}>⟳</span>}
          </button>
          {history.length > 0 && (
            <button style={s.clearAllBtn} onClick={handleDeleteAll} title="Очистить всю историю">
              🗑 Очистить всё
            </button>
          )}
        </div>

        {historyOpen && (
          <div style={s.historyList} data-testid="pipeline-history-list">
            {history.length === 0 && !historyLoading && (
              <div style={s.historyEmpty}>Нет предыдущих запусков</div>
            )}
            {history.map((item) => {
              const isSelected = pipeline?.id === item.id;
              return (
                <div
                  key={item.id}
                  style={{
                    ...s.historyItem,
                    ...(isSelected ? s.historyItemSelected : {}),
                    display: 'flex',
                    alignItems: 'stretch',
                    padding: 0,
                  }}
                >
                  <button
                    style={{ flex: 1, background: 'none', border: 'none', cursor: 'pointer', textAlign: 'left', padding: '10px 14px' }}
                    onClick={() => handleHistoryClick(item)}
                    data-testid={`history-item-${item.id}`}
                  >
                    <div style={s.historyItemTop}>
                      <HistoryStatusDot status={item.status} />
                      <span style={s.historyItemId}>#{item.id}</span>
                      <span style={s.historyItemTask}>{truncateTask(item.task)}</span>
                    </div>
                    <div style={s.historyItemMeta}>
                      <span style={s.historyItemStatus}>{STATUS_LABEL[item.status] ?? item.status}</span>
                      <span style={s.historyItemDate}>{formatDate(item.created_at)}</span>
                    </div>
                  </button>
                  <button
                    style={s.deleteItemBtn}
                    onClick={(e) => handleDelete(item.id, e)}
                    title="Удалить задачу"
                    aria-label="Удалить задачу"
                  >
                    ×
                  </button>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

function HistoryStatusDot({ status }: { status: string }) {
  const colors: Record<string, string> = {
    PENDING: '#94a3b8',
    RUNNING: '#f59e0b',
    AWAITING_REPLY: '#f97316',
    COMPLETED: '#22c55e',
    FAILED: '#ef4444',
  };
  return (
    <span
      style={{
        display: 'inline-block',
        width: 8,
        height: 8,
        borderRadius: '50%',
        background: colors[status] ?? '#94a3b8',
        flexShrink: 0,
        marginTop: 2,
      }}
    />
  );
}

function StatusBadge({ status }: { status: string }) {
  const colors: Record<string, { bg: string; color: string }> = {
    PENDING: { bg: '#f1f5f9', color: '#64748b' },
    RUNNING: { bg: '#fef3c7', color: '#92400e' },
    AWAITING_REPLY: { bg: '#fff7ed', color: '#c2410c' },
    COMPLETED: { bg: '#dcfce7', color: '#166534' },
    FAILED: { bg: '#fee2e2', color: '#991b1b' },
  };
  const c = colors[status] ?? { bg: '#f1f5f9', color: '#475569' };
  return (
    <span
      style={{
        padding: '4px 12px',
        borderRadius: 20,
        fontSize: 12,
        fontWeight: 600,
        background: c.bg,
        color: c.color,
      }}
    >
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}


const s: Record<string, React.CSSProperties> = {
  page: { maxWidth: 860, margin: '0 auto' },
  header: { marginBottom: 28 },
  title: { fontSize: 24, fontWeight: 700, color: '#1e293b', margin: '0 0 8px' },
  subtitle: { fontSize: 14, color: '#64748b', margin: 0 },
  card: {
    background: '#fff',
    borderRadius: 10,
    borderWidth: 1,
    borderStyle: 'solid',
    borderColor: '#e2e8f0',
    padding: '20px 24px',
    marginBottom: 20,
    boxShadow: '0 1px 3px rgba(0,0,0,0.04)',
  },
  pipelineMeta: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: 12,
    background: '#f8fafc',
    border: '1px solid #e2e8f0',
    borderRadius: 10,
    padding: '14px 20px',
    marginBottom: 16,
    flexWrap: 'wrap',
  },
  metaLabel: { fontSize: 13, color: '#64748b', fontWeight: 600 },
  metaValue: { fontSize: 13, color: '#1e293b' },
  progressWrap: { marginBottom: 20 },
  progressBar: {
    height: 6,
    background: '#e2e8f0',
    borderRadius: 4,
    overflow: 'hidden',
  },
  progressInnerDeterminate: {
    height: '100%',
    borderRadius: 4,
    transition: 'width 0.5s ease, background 0.3s ease',
  },
  progressInnerIndeterminate: {
    height: '100%',
    width: '40%',
    background: '#2563eb',
    borderRadius: 4,
    animation: 'progress-pulse 1.4s ease-in-out infinite',
  },
  progressLabel: {
    fontSize: 11,
    color: '#64748b',
    marginTop: 5,
    textAlign: 'right' as const,
  },
  label: { display: 'block', fontSize: 13, fontWeight: 600, color: '#374151', marginBottom: 8 },
  textarea: {
    width: '100%',
    padding: '10px 12px',
    borderRadius: 8,
    border: '1px solid #d1d5db',
    fontSize: 14,
    fontFamily: 'inherit',
    resize: 'vertical',
    boxSizing: 'border-box',
    outline: 'none',
    color: '#1e293b',
  },
  btn: {
    marginTop: 14,
    padding: '10px 24px',
    borderRadius: 8,
    border: 'none',
    background: '#2563eb',
    color: '#fff',
    fontSize: 14,
    fontWeight: 600,
    cursor: 'pointer',
  },
  btnDisabled: { opacity: 0.6, cursor: 'not-allowed' },
  resetBtn: {
    padding: '6px 14px',
    borderRadius: 7,
    border: '1px solid #e2e8f0',
    background: '#fff',
    color: '#64748b',
    fontSize: 12,
    fontWeight: 500,
    cursor: 'pointer',
  },
  cancelBtn: {
    padding: '6px 14px',
    borderRadius: 7,
    border: '1px solid #dc2626',
    background: '#fef2f2',
    color: '#dc2626',
    fontSize: 12,
    fontWeight: 600,
    cursor: 'pointer',
  },
  retryBtn: {
    padding: '6px 16px',
    borderRadius: 7,
    border: '1px solid #ef4444',
    background: '#fff5f5',
    color: '#dc2626',
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
  },
  retryBtnWarning: {
    padding: '6px 16px',
    borderRadius: 7,
    border: '1px solid #f59e0b',
    background: '#fffbeb',
    color: '#92400e',
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
  },
  copyBtn: {
    padding: '6px 14px',
    borderRadius: 7,
    border: '1px solid #22c55e',
    background: '#f0fdf4',
    color: '#166534',
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
  },
  sectionTitle: {
    fontSize: 14,
    fontWeight: 700,
    color: '#1e293b',
    marginBottom: 14,
  },
  stepList: { display: 'flex', flexDirection: 'column', gap: 8 },
  questionList: { paddingLeft: 20, margin: '0 0 4px', color: '#1e293b' },
  questionItem: { fontSize: 14, marginBottom: 6 },
  result: {
    background: '#f8fafc',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: '14px 16px',
    fontSize: 13,
    color: '#1e293b',
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word',
    maxHeight: 500,
    overflow: 'auto',
    margin: 0,
  },
  historyPanel: {
    marginTop: 32,
    background: '#fff',
    borderRadius: 10,
    border: '1px solid #e2e8f0',
    boxShadow: '0 1px 3px rgba(0,0,0,0.04)',
    overflow: 'hidden',
  },
  historyToggle: {
    width: '100%',
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    padding: '14px 20px',
    background: '#f8fafc',
    borderWidth: 0,
    borderBottomWidth: 1,
    borderBottomStyle: 'solid',
    borderBottomColor: '#e2e8f0',
    cursor: 'pointer',
    fontSize: 14,
    fontWeight: 600,
    color: '#1e293b',
    textAlign: 'left' as const,
  },
  historyToggleIcon: {
    fontSize: 12,
    color: '#64748b',
    width: 14,
    textAlign: 'center' as const,
  },
  historyBadge: {
    marginLeft: 'auto',
    background: '#e2e8f0',
    color: '#475569',
    borderRadius: 20,
    padding: '1px 8px',
    fontSize: 12,
    fontWeight: 600,
  },
  historySpinner: {
    fontSize: 14,
    color: '#94a3b8',
    animation: 'spin 1s linear infinite',
  },
  historyList: {
    display: 'flex',
    flexDirection: 'column' as const,
    gap: 0,
    maxHeight: 360,
    overflowY: 'auto' as const,
  },
  historyEmpty: {
    padding: '20px',
    fontSize: 13,
    color: '#94a3b8',
    textAlign: 'center' as const,
  },
  historyItem: {
    width: '100%',
    padding: '12px 20px',
    background: 'transparent',
    borderWidth: 0,
    borderBottomWidth: 1,
    borderBottomStyle: 'solid',
    borderBottomColor: '#f1f5f9',
    cursor: 'pointer',
    textAlign: 'left' as const,
    transition: 'background 0.15s',
  },
  historyItemSelected: {
    background: '#eff6ff',
    borderLeftWidth: 3,
    borderLeftStyle: 'solid',
    borderLeftColor: '#2563eb',
  },
  historyItemTop: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: 8,
    marginBottom: 4,
  },
  historyItemId: {
    fontSize: 11,
    fontWeight: 700,
    color: '#94a3b8',
    fontVariantNumeric: 'tabular-nums',
    flexShrink: 0,
  },
  historyItemTask: {
    fontSize: 13,
    color: '#1e293b',
    lineHeight: 1.4,
    wordBreak: 'break-word' as const,
  },
  historyItemMeta: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingLeft: 16,
  },
  historyItemStatus: {
    fontSize: 11,
    fontWeight: 600,
    color: '#64748b',
    textTransform: 'uppercase' as const,
    letterSpacing: '0.04em',
  },
  historyItemDate: {
    fontSize: 11,
    color: '#94a3b8',
  },
  deleteItemBtn: {
    flexShrink: 0,
    width: 32,
    background: 'transparent',
    borderWidth: 0,
    borderLeftWidth: 1,
    borderLeftStyle: 'solid',
    borderLeftColor: '#f1f5f9',
    cursor: 'pointer',
    fontSize: 18,
    color: '#cbd5e1',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 0,
    lineHeight: 1,
    transition: 'color 0.15s, background 0.15s',
  },
  clearAllBtn: {
    flexShrink: 0,
    background: 'transparent',
    border: 'none',
    cursor: 'pointer',
    fontSize: 12,
    color: '#94a3b8',
    padding: '4px 8px',
    borderRadius: 6,
    whiteSpace: 'nowrap' as const,
  },
};
