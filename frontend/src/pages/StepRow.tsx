import { useState, useEffect } from 'react';
import type { AgentStep } from './agentUtils';

const STATUS_LABEL: Record<string, string> = {
  PENDING: 'Ожидание',
  RUNNING: 'Выполняется',
  AWAITING_REPLY: 'Ожидает ответа',
  COMPLETED: 'Завершён',
  FAILED: 'Ошибка',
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

function formatElapsed(createdAt: string, completedAt: string | null): string | null {
  if (!completedAt) return null;
  const rawMs = new Date(completedAt).getTime() - new Date(createdAt).getTime();
  if (isNaN(rawMs)) return null;
  const ms = Math.max(0, rawMs);
  const secs = ms / 1000;
  if (secs < 60) return `${secs.toFixed(1)} с`;
  const mins = Math.floor(secs / 60);
  const remainSecs = (secs % 60).toFixed(0);
  return `${mins} мин ${remainSecs} с`;
}


function formatElapsedLive(startIso: string, nowMs: number): string {
  try {
    const startMs = new Date(startIso).getTime();
    if (isNaN(startMs)) return '';
    const totalSec = Math.max(0, (nowMs - startMs) / 1000);
    if (totalSec < 60) return `${totalSec.toFixed(1)} с`;
    const m = Math.floor(totalSec / 60);
    const s = (totalSec % 60).toFixed(0);
    return `${m} мин ${s} с`;
  } catch {
    return '';
  }
}

const s: Record<string, React.CSSProperties> = {
  stepRow: {
    padding: '10px 14px',
    background: '#f8fafc',
    borderRadius: 8,
    border: '1px solid #e2e8f0',
  },
  stepIcon: {
    width: 18,
    textAlign: 'center' as const,
    flexShrink: 0,
    fontSize: 14,
  },
  stepName: { fontSize: 13, fontWeight: 600, color: '#1e293b' },
  stepStatus: { fontSize: 11, fontWeight: 700, textTransform: 'uppercase' as const, letterSpacing: '0.05em' },
  stepElapsed: { fontSize: 11, color: '#94a3b8', fontVariantNumeric: 'tabular-nums', marginLeft: 2 },
  stepRunningTime: { fontSize: 11, color: '#2563eb', fontVariantNumeric: 'tabular-nums', marginLeft: 2 },
  stepSnippet: {
    margin: '6px 0 0',
    paddingLeft: 28,
    fontSize: 12,
    color: '#64748b',
    lineHeight: 1.5,
    overflow: 'hidden',
    textOverflow: 'ellipsis',
    whiteSpace: 'nowrap' as const,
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
};

export default function StepRow({ step }: { step: AgentStep }) {
  const [expanded, setExpanded] = useState(false);
  const isRunning = step.status === 'RUNNING';
  const [nowMs, setNowMs] = useState(() => Date.now());

  useEffect(() => {
    if (!isRunning) return;
    const id = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(id);
  }, [isRunning]);

  const color = STEP_STATUS_COLOR[step.status] ?? '#94a3b8';
  const icon = STEP_STATUS_ICON[step.status] ?? '○';
  const hasOutput = Boolean(step.output);
  const snippet = step.output
    ? step.output.length > 120
      ? step.output.slice(0, 120) + '…'
      : step.output
    : null;

  const isDone = step.status === 'COMPLETED' || step.status === 'FAILED';
  const elapsed = isDone ? formatElapsed(step.created_at, step.completed_at) : null;

  return (
    <div style={{ ...s.stepRow, borderLeft: `3px solid ${color}` }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
        <span style={{ ...s.stepIcon, color, fontFamily: 'monospace', fontWeight: 700 }}>{icon}</span>
        <span style={s.stepName}>{step.agent_name}</span>
        <span style={{ ...s.stepStatus, color }}>{STATUS_LABEL[step.status] ?? step.status}</span>
        {elapsed && (
          <span style={s.stepElapsed}>{elapsed}</span>
        )}
        {isRunning && (
          <span style={s.stepRunningTime} data-testid="step-elapsed">
            {'выполняется '}
            {formatElapsedLive(step.created_at, nowMs)}
            {'…'}
          </span>
        )}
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
