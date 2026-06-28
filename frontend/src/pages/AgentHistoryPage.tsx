import { useCallback, useEffect, useState } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import api from '../api/client';

interface AgentStep {
  id: number;
  agent_name: string;
  status: string;
  output: string | null;
  order: number;
  created_at: string;
}

interface PipelineListItem {
  id: number;
  task: string;
  status: string;
  created_at: string;
  updated_at: string;
}

interface PipelineDetail {
  id: number;
  task: string;
  status: string;
  result: string | null;
  created_at: string;
  updated_at: string;
  steps: AgentStep[];
}

const STATUS_OPTIONS = [
  { value: '', label: 'Все статусы' },
  { value: 'PENDING', label: 'Ожидание' },
  { value: 'RUNNING', label: 'Выполняется' },
  { value: 'AWAITING_REPLY', label: 'Ожидает ответа' },
  { value: 'COMPLETED', label: 'Завершён' },
  { value: 'FAILED', label: 'Ошибка' },
];

const STATUS_LABEL: Record<string, string> = {
  PENDING: 'Ожидание',
  RUNNING: 'Выполняется',
  AWAITING_REPLY: 'Ожидает ответа',
  COMPLETED: 'Завершён',
  FAILED: 'Ошибка',
};

const STATUS_COLORS: Record<string, { bg: string; color: string }> = {
  PENDING: { bg: '#f1f5f9', color: '#64748b' },
  RUNNING: { bg: '#fef3c7', color: '#92400e' },
  AWAITING_REPLY: { bg: '#fff7ed', color: '#c2410c' },
  COMPLETED: { bg: '#dcfce7', color: '#166534' },
  FAILED: { bg: '#fee2e2', color: '#991b1b' },
};

const STEP_STATUS_COLOR: Record<string, string> = {
  PENDING: '#94a3b8',
  RUNNING: '#f59e0b',
  COMPLETED: '#22c55e',
  FAILED: '#ef4444',
};

const STEP_STATUS_ICON: Record<string, string> = {
  PENDING: '○',
  RUNNING: '⟳',
  COMPLETED: '✓',
  FAILED: '✗',
};

const ACTIVE_STATUSES = new Set(['RUNNING', 'AWAITING_REPLY']);

function formatDate(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function StatusBadge({ status }: { status: string }) {
  const c = STATUS_COLORS[status] ?? { bg: '#f1f5f9', color: '#475569' };
  return (
    <span
      style={{
        padding: '3px 10px',
        borderRadius: 20,
        fontSize: 11,
        fontWeight: 600,
        background: c.bg,
        color: c.color,
        whiteSpace: 'nowrap',
      }}
    >
      {STATUS_LABEL[status] ?? status}
    </span>
  );
}

function StepRow({ step }: { step: AgentStep }) {
  const [expanded, setExpanded] = useState(false);
  const color = STEP_STATUS_COLOR[step.status] ?? '#94a3b8';
  const icon = STEP_STATUS_ICON[step.status] ?? '○';
  const hasOutput = Boolean(step.output);
  const snippet = step.output
    ? step.output.length > 120
      ? step.output.slice(0, 120) + '…'
      : step.output
    : null;

  return (
    <div style={{ ...s.stepRow, borderLeft: `3px solid ${color}` }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <span style={{ color, fontFamily: 'monospace', fontWeight: 700, fontSize: 14, width: 18, textAlign: 'center', flexShrink: 0 }}>{icon}</span>
        <span style={s.stepName}>{step.agent_name}</span>
        <span style={{ fontSize: 11, fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em', color }}>{STATUS_LABEL[step.status] ?? step.status}</span>
        {hasOutput && (
          <button style={s.expandBtn} onClick={() => setExpanded((v) => !v)}>
            {expanded ? '▲ Скрыть' : '▼ Подробнее'}
          </button>
        )}
      </div>
      {!expanded && snippet && (
        <p style={s.stepSnippet}>{snippet}</p>
      )}
      {expanded && step.output && (
        <pre style={s.stepOutput}>{step.output}</pre>
      )}
    </div>
  );
}

function PipelineDetailPanel({ pipelineId }: { pipelineId: number }) {
  const [detail, setDetail] = useState<PipelineDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [fetchError, setFetchError] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setFetchError(false);
    api
      .get<PipelineDetail>(`/api/v1/ai/agent/${pipelineId}/status/`)
      .then((r) => {
        if (!cancelled) setDetail(r.data);
      })
      .catch(() => {
        if (!cancelled) setFetchError(true);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [pipelineId]);

  const handleCopy = async () => {
    const text = detail?.result;
    if (!text) return;
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
    }
  };

  const data = detail;

  if (loading) {
    return <div style={{ padding: '12px 0', color: '#64748b', fontSize: 13 }}>Загрузка шагов…</div>;
  }

  if (fetchError || !data) {
    return <div style={{ padding: '12px 0', color: '#ef4444', fontSize: 13 }}>Не удалось загрузить детали пайплайна.</div>;
  }

  return (
    <div style={{ marginTop: 16 }}>
      {data.steps.length > 0 && (
        <div style={{ marginBottom: 16 }}>
          <div style={s.sectionTitle}>Шаги пайплайна</div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
            {[...data.steps]
              .sort((a, b) => a.order - b.order)
              .map((step) => (
                <StepRow key={step.id} step={step} />
              ))}
          </div>
        </div>
      )}

      {data.status === 'COMPLETED' && data.result && (
        <div>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 10 }}>
            <div style={s.sectionTitle}>Результат</div>
            <button style={s.copyBtn} onClick={handleCopy}>
              {copied ? '✓ Скопировано' : '📋 Копировать'}
            </button>
          </div>
          <pre style={s.result}>{data.result}</pre>
        </div>
      )}

      {data.status === 'FAILED' && data.result && (
        <div>
          <div style={s.sectionTitle}>Описание ошибки</div>
          <p style={{ color: '#ef4444', fontSize: 13, margin: 0 }}>{data.result}</p>
        </div>
      )}

      {data.steps.length === 0 && !data.result && (
        <p style={{ color: '#94a3b8', fontSize: 13, margin: 0 }}>Нет данных о шагах и результате.</p>
      )}
    </div>
  );
}

function HistoryRow({
  pipeline,
  onDelete,
}: {
  pipeline: PipelineListItem;
  onDelete: (id: number) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const taskPreview = pipeline.task.length > 100 ? pipeline.task.slice(0, 100) + '…' : pipeline.task;
  const isActive = ACTIVE_STATUSES.has(pipeline.status);
  const borderColor =
    pipeline.status === 'COMPLETED'
      ? '#22c55e'
      : pipeline.status === 'FAILED'
      ? '#ef4444'
      : pipeline.status === 'RUNNING'
      ? '#f59e0b'
      : '#e2e8f0';

  const handleDelete = async (e: React.MouseEvent) => {
    e.stopPropagation();
    if (!window.confirm('Удалить эту запись из истории?')) return;
    setDeleting(true);
    try {
      await api.delete(`/api/v1/ai/agent/${pipeline.id}/`);
      onDelete(pipeline.id);
    } catch {
      alert('Не удалось удалить запись. Попробуйте позже.');
    } finally {
      setDeleting(false);
    }
  };

  return (
    <div style={{ ...s.card, borderLeft: `4px solid ${borderColor}` }}>
      <div
        style={{ display: 'flex', alignItems: 'flex-start', gap: 12, cursor: 'pointer' }}
        onClick={() => setExpanded((v) => !v)}
      >
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ fontSize: 14, fontWeight: 600, color: '#1e293b', marginBottom: 4, wordBreak: 'break-word' }}>
            {taskPreview}
          </div>
          <div style={{ fontSize: 12, color: '#94a3b8' }}>{formatDate(pipeline.created_at)}</div>
        </div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexShrink: 0 }}>
          <StatusBadge status={pipeline.status} />
          <button
            style={{
              ...s.deleteBtn,
              ...(isActive || deleting ? s.deleteBtnDisabled : {}),
            }}
            onClick={handleDelete}
            disabled={isActive || deleting}
            title={isActive ? 'Нельзя удалить активный пайплайн' : 'Удалить запись'}
          >
            🗑 Удалить
          </button>
          <span style={{ fontSize: 13, color: '#94a3b8', userSelect: 'none' }}>
            {expanded ? '▲' : '▼'}
          </span>
        </div>
      </div>

      {expanded && <PipelineDetailPanel pipelineId={pipeline.id} />}
    </div>
  );
}

export default function AgentHistoryPage() {
  const [pipelines, setPipelines] = useState<PipelineListItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [clearing, setClearing] = useState(false);
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();

  const statusFilter = searchParams.get('status') ?? '';
  const searchQuery = searchParams.get('search') ?? '';

  const [searchInput, setSearchInput] = useState(searchQuery);

  useEffect(() => {
    setSearchInput(searchQuery);
  }, [searchQuery]);

  const load = useCallback(async (status: string, search: string) => {
    setLoading(true);
    setError(null);
    try {
      const params: Record<string, string> = {};
      if (status) params.status = status;
      if (search) params.search = search;
      const res = await api.get<PipelineListItem[]>('/api/v1/ai/agent/', { params });
      setPipelines(res.data);
    } catch {
      setError('Не удалось загрузить историю запусков.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load(statusFilter, searchQuery);
  }, [load, statusFilter, searchQuery]);

  const handleStatusChange = (value: string) => {
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      if (value) {
        next.set('status', value);
      } else {
        next.delete('status');
      }
      return next;
    });
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      const trimmed = searchInput.trim();
      if (trimmed) {
        next.set('search', trimmed);
      } else {
        next.delete('search');
      }
      return next;
    });
  };

  const handleClearFilters = () => {
    setSearchInput('');
    setSearchParams({});
  };

  const hasActiveFilters = Boolean(statusFilter || searchQuery);

  const handleDeleteOne = useCallback((id: number) => {
    setPipelines((prev) => prev.filter((p) => p.id !== id));
  }, []);

  const handleClearAll = async () => {
    const nonActive = pipelines.filter((p) => !ACTIVE_STATUSES.has(p.status));
    if (nonActive.length === 0) {
      alert('Нет записей для удаления (активные пайплайны не удаляются).');
      return;
    }
    if (!window.confirm(`Удалить ${nonActive.length} запис${nonActive.length === 1 ? 'ь' : 'ей'} из истории? Активные пайплайны останутся.`)) return;
    setClearing(true);
    try {
      await api.delete('/api/v1/ai/agent/');
      setPipelines((prev) => prev.filter((p) => ACTIVE_STATUSES.has(p.status)));
    } catch {
      alert('Не удалось очистить историю. Попробуйте позже.');
    } finally {
      setClearing(false);
    }
  };

  const nonActiveCount = pipelines.filter((p) => !ACTIVE_STATUSES.has(p.status)).length;

  return (
    <div style={s.page}>
      <div style={s.header}>
        <div>
          <h1 style={s.title}>📜 История пайплайнов</h1>
          <p style={s.subtitle}>Все ваши предыдущие запуски мультиагентной системы</p>
        </div>
        <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
          {nonActiveCount > 0 && (
            <button
              style={{ ...s.clearBtn, ...(clearing ? s.clearBtnDisabled : {}) }}
              onClick={handleClearAll}
              disabled={clearing}
            >
              🗑 Очистить историю
            </button>
          )}
          <button style={s.refreshBtn} onClick={() => load(statusFilter, searchQuery)}>
            🔄 Обновить
          </button>
          <button style={s.newBtn} onClick={() => navigate('/agent')}>
            ▶ Новый запрос
          </button>
        </div>
      </div>

      <div style={s.filterBar}>
        <form style={s.searchForm} onSubmit={handleSearchSubmit}>
          <input
            style={s.searchInput}
            type="text"
            placeholder="Поиск по тексту задачи…"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
          />
          <button type="submit" style={s.searchBtn}>
            🔍
          </button>
        </form>
        <select
          style={s.statusSelect}
          value={statusFilter}
          onChange={(e) => handleStatusChange(e.target.value)}
        >
          {STATUS_OPTIONS.map((opt) => (
            <option key={opt.value} value={opt.value}>
              {opt.label}
            </option>
          ))}
        </select>
        {hasActiveFilters && (
          <button style={s.clearBtn} onClick={handleClearFilters}>
            ✕ Сбросить
          </button>
        )}
      </div>

      {loading && (
        <div style={s.stateBox}>
          <div style={{ fontSize: 28, marginBottom: 10 }}>⏳</div>
          <div style={{ color: '#64748b', fontSize: 14 }}>Загрузка истории…</div>
        </div>
      )}

      {!loading && error && (
        <div style={{ ...s.stateBox, borderColor: '#ef4444' }}>
          <div style={{ fontSize: 28, marginBottom: 10 }}>❌</div>
          <div style={{ color: '#ef4444', fontSize: 14 }}>{error}</div>
          <button style={{ ...s.refreshBtn, marginTop: 12 }} onClick={() => load(statusFilter, searchQuery)}>
            Повторить
          </button>
        </div>
      )}

      {!loading && !error && pipelines.length === 0 && (
        <div style={s.stateBox}>
          <div style={{ fontSize: 36, marginBottom: 12 }}>
            {hasActiveFilters ? '🔍' : '🤖'}
          </div>
          <div style={{ color: '#475569', fontSize: 15, fontWeight: 600, marginBottom: 6 }}>
            {hasActiveFilters ? 'Ничего не найдено' : 'История пуста'}
          </div>
          <div style={{ color: '#94a3b8', fontSize: 13, marginBottom: 16 }}>
            {hasActiveFilters
              ? 'Попробуйте изменить фильтры или очистить поиск.'
              : 'Вы ещё не запускали ни одного пайплайна.'}
          </div>
          {hasActiveFilters ? (
            <button style={s.refreshBtn} onClick={handleClearFilters}>
              Сбросить фильтры
            </button>
          ) : (
            <button style={s.newBtn} onClick={() => navigate('/agent')}>
              ▶ Запустить первый
            </button>
          )}
        </div>
      )}

      {!loading && !error && pipelines.length > 0 && (
        <div>
          <div style={{ fontSize: 12, color: '#94a3b8', marginBottom: 14 }}>
            {hasActiveFilters
              ? `Найдено: ${pipelines.length}`
              : `Всего запусков: ${pipelines.length}`}
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            {pipelines.map((p) => (
              <HistoryRow key={p.id} pipeline={p} onDelete={handleDeleteOne} />
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

const s: Record<string, React.CSSProperties> = {
  page: { maxWidth: 860, margin: '0 auto' },
  header: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    marginBottom: 20,
    gap: 16,
    flexWrap: 'wrap',
  },
  title: { fontSize: 24, fontWeight: 700, color: '#1e293b', margin: '0 0 6px' },
  subtitle: { fontSize: 14, color: '#64748b', margin: 0 },
  filterBar: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
    marginBottom: 20,
    flexWrap: 'wrap',
  },
  searchForm: {
    display: 'flex',
    flex: 1,
    minWidth: 200,
  },
  searchInput: {
    flex: 1,
    padding: '8px 12px',
    border: '1px solid #e2e8f0',
    borderRight: 'none',
    borderRadius: '8px 0 0 8px',
    fontSize: 13,
    color: '#1e293b',
    outline: 'none',
    background: '#fff',
  },
  searchBtn: {
    padding: '8px 12px',
    border: '1px solid #e2e8f0',
    borderLeft: 'none',
    borderRadius: '0 8px 8px 0',
    background: '#f8fafc',
    color: '#64748b',
    fontSize: 13,
    cursor: 'pointer',
  },
  statusSelect: {
    padding: '8px 12px',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    fontSize: 13,
    color: '#1e293b',
    background: '#fff',
    cursor: 'pointer',
    outline: 'none',
  },
  clearBtn: {
    padding: '8px 14px',
    borderRadius: 8,
    border: '1px solid #fca5a5',
    background: '#fff1f2',
    color: '#dc2626',
    fontSize: 12,
    fontWeight: 600,
    cursor: 'pointer',
    whiteSpace: 'nowrap',
  },
  card: {
    background: '#fff',
    borderRadius: 10,
    border: '1px solid #e2e8f0',
    padding: '16px 20px',
    boxShadow: '0 1px 3px rgba(0,0,0,0.04)',
  },
  stateBox: {
    display: 'flex',
    flexDirection: 'column',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '48px 24px',
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 12,
    textAlign: 'center',
  },
  refreshBtn: {
    padding: '8px 16px',
    borderRadius: 8,
    border: '1px solid #e2e8f0',
    background: '#fff',
    color: '#64748b',
    fontSize: 13,
    fontWeight: 500,
    cursor: 'pointer',
  },
  newBtn: {
    padding: '8px 18px',
    borderRadius: 8,
    border: 'none',
    background: '#2563eb',
    color: '#fff',
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
  },
  clearBtnDisabled: {
    opacity: 0.5,
    cursor: 'not-allowed',
  },
  deleteBtn: {
    padding: '4px 8px',
    borderRadius: 6,
    border: '1px solid #fca5a5',
    background: '#fff1f2',
    color: '#b91c1c',
    fontSize: 13,
    cursor: 'pointer',
    lineHeight: 1,
  },
  deleteBtnDisabled: {
    opacity: 0.35,
    cursor: 'not-allowed',
  },
  sectionTitle: {
    fontSize: 13,
    fontWeight: 700,
    color: '#1e293b',
    marginBottom: 10,
  },
  stepRow: {
    padding: '10px 14px',
    background: '#f8fafc',
    borderRadius: 8,
    border: '1px solid #e2e8f0',
  },
  stepName: { fontSize: 13, fontWeight: 600, color: '#1e293b' },
  stepSnippet: {
    margin: '6px 0 0',
    paddingLeft: 28,
    fontSize: 12,
    color: '#64748b',
    lineHeight: 1.5,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap',
  },
  expandBtn: {
    marginLeft: 8,
    padding: '2px 8px',
    background: 'transparent',
    border: '1px solid #d1d5db',
    borderRadius: 5,
    fontSize: 11,
    color: '#64748b',
    cursor: 'pointer',
  },
  stepOutput: {
    marginTop: 10,
    padding: '10px 12px',
    background: '#1e293b',
    color: '#e2e8f0',
    borderRadius: 7,
    fontSize: 12,
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word',
    maxHeight: 300,
    overflow: 'auto',
  },
  copyBtn: {
    padding: '5px 12px',
    borderRadius: 7,
    border: '1px solid #22c55e',
    background: '#f0fdf4',
    color: '#166534',
    fontSize: 12,
    fontWeight: 600,
    cursor: 'pointer',
  },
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
};
