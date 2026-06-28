import { useState, useRef, useEffect } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import toast from 'react-hot-toast';
import {
  type AIChatContext,
  getChatPresentation,
} from './aiChatContext';
import { buildChatPayload } from './aiChatPayload';
import { markdownToHtml } from '../utils/markdownToHtml';
import type { ShopProduct } from '../shop/types';
import { usePipelinePolling } from '../hooks/usePipelinePolling';
import type { PipelineStatusResponse } from '../hooks/usePipelinePolling';
import BusinessMetaPanel from './BusinessMetaPanel';
import type { BusinessMeta } from './BusinessMetaPanel';

interface Message {
  role: 'user' | 'assistant';
  content: string;
  products?: ProductCard[];
  pipelineId?: number;
  pipelineStatus?: string;
  pipelineSteps?: PipelineStatusResponse['steps'];
  isPipelinePlaceholder?: boolean;
  messageId?: number;
  vote?: 'up' | 'down' | null;
  businessMeta?: BusinessMeta | null;
}

interface ProductCard {
  id: number;
  name: string;
  price: string;
  currency: string;
  stock: number;
  brand: string;
  category: string;
  description: string;
}

interface SessionSummary {
  session_id: string;
  context: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

interface Props {
  context?: AIChatContext;
  product?: ShopProduct | null;
  productId?: number | null;
}

const STEP_STATUS_ICON: Record<string, string> = {
  COMPLETED: '✓',
  FAILED: '✗',
  RUNNING: '⟳',
  PENDING: '○',
};

const STEP_STATUS_COLOR: Record<string, string> = {
  COMPLETED: '#22c55e',
  FAILED: '#ef4444',
  RUNNING: '#2563eb',
  PENDING: '#94a3b8',
};

const CONTEXT_LABELS: Record<string, string> = {
  shop: 'Магазин',
  wishlist: 'Вишлист',
  b2b: 'B2B',
  rfq: 'RFQ',
  org: 'Организация',
  franchise: 'Франшиза',
  dashboard: 'Дашборд',
  payguard: 'PayGuard',
  xref: 'Инженер аналогов',
  profitguard: 'Контроль прибыли',
  general: 'Общий',
  '': 'Общий',
};

function formatStepTime(isoString: string): string {
  try {
    const d = new Date(isoString);
    if (isNaN(d.getTime())) return '';
    return d.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit', second: '2-digit' });
  } catch {
    return '';
  }
}

function formatElapsedShort(startIso: string, nowMs: number): string {
  try {
    const startMs = new Date(startIso).getTime();
    if (isNaN(startMs)) return '';
    const sec = Math.max(0, Math.floor((nowMs - startMs) / 1000));
    if (sec < 60) return `${sec}s`;
    const m = Math.floor(sec / 60);
    const s = sec % 60;
    return `${m}m ${s}s`;
  } catch {
    return '';
  }
}

function formatSessionDate(isoString: string): string {
  try {
    const d = new Date(isoString);
    if (isNaN(d.getTime())) return '';
    const now = new Date();
    const isToday =
      d.getDate() === now.getDate() &&
      d.getMonth() === now.getMonth() &&
      d.getFullYear() === now.getFullYear();
    if (isToday) {
      return d.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' });
    }
    return d.toLocaleDateString('ru-RU', { day: '2-digit', month: '2-digit', year: '2-digit' });
  } catch {
    return '';
  }
}

const LS_SESSION_KEY = 'ai_chat_session_id';
const getSeenKey = (sid: string) => `ai_chat_seen_${sid}`;

export default function AIChatWidget({ context, product, productId: productIdProp }: Props) {
  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [attachment, setAttachment] = useState<File | null>(null);
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [activePipelineId, setActivePipelineId] = useState<number | null>(null);
  const [copiedMsgIdx, setCopiedMsgIdx] = useState<number | null>(null);
  const [nowMs, setNowMs] = useState(() => Date.now());
  const [unreadCount, setUnreadCount] = useState(0);
  const [showHistory, setShowHistory] = useState(false);
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [sessionsLoading, setSessionsLoading] = useState(false);
  const [loadingSessionId, setLoadingSessionId] = useState<string | null>(null);
  const [deletingSessionId, setDeletingSessionId] = useState<string | null>(null);

  const bottomRef = useRef<HTMLDivElement>(null);
  const fileRef = useRef<HTMLInputElement>(null);

  const MAX_ATTACHMENT_BYTES = 5 * 1024 * 1024;

  useEffect(() => {
    const stored = localStorage.getItem(LS_SESSION_KEY);
    if (stored) setSessionId(stored);
  }, []);

  useEffect(() => {
    if (sessionId) localStorage.setItem(LS_SESSION_KEY, sessionId);
  }, [sessionId]);

  useEffect(() => {
    if (!sessionId) return;
    if (open) {
      api.get<{ message_count: number }>(`/api/v1/ai/sessions/${sessionId}/`)
        .then(r => {
          const count = r.data.message_count ?? 0;
          localStorage.setItem(getSeenKey(sessionId), String(count));
          setUnreadCount(0);
        })
        .catch(() => {});
    } else {
      api.get<{ message_count: number }>(`/api/v1/ai/sessions/${sessionId}/`)
        .then(r => {
          const count = r.data.message_count ?? 0;
          const seen = parseInt(localStorage.getItem(getSeenKey(sessionId)) ?? '0', 10);
          setUnreadCount(Math.max(0, count - seen));
        })
        .catch(() => {});
    }
  }, [open, sessionId]);

  useEffect(() => {
    if (activePipelineId === null) return;
    const id = setInterval(() => setNowMs(Date.now()), 1000);
    return () => clearInterval(id);
  }, [activePipelineId]);

  const onPickFile = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0] ?? null;
    if (f && f.size > MAX_ATTACHMENT_BYTES) {
      toast.error('Файл больше 5 МБ.');
      e.target.value = '';
      return;
    }
    setAttachment(f);
  };

  const presentation = getChatPresentation(context ?? 'general');
  const greeting = product
    ? `Привет! Готов ответить на вопросы о ${product.name} 🛒`
    : presentation.greeting;

  useEffect(() => {
    if (open && bottomRef.current) {
      bottomRef.current.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, open]);

  const loadSessions = async () => {
    setSessionsLoading(true);
    try {
      const r = await api.get<SessionSummary[]>('/api/v1/ai/sessions/');
      setSessions(r.data);
    } catch {
      toast.error('Не удалось загрузить историю сессий.');
    } finally {
      setSessionsLoading(false);
    }
  };

  const handleToggleHistory = () => {
    const next = !showHistory;
    setShowHistory(next);
    if (next) {
      loadSessions();
    }
  };

  const handleNewChat = () => {
    setMessages([]);
    setSessionId(null);
    localStorage.removeItem(LS_SESSION_KEY);
    setShowHistory(false);
    setUnreadCount(0);
  };

  const handleLoadSession = async (sid: string) => {
    setLoadingSessionId(sid);
    try {
      const r = await api.get<{
        session_id: string;
        messages: { role: string; content: string; message_id?: number }[];
      }>(`/api/v1/ai/sessions/${sid}/`);
      const loaded: Message[] = r.data.messages.map(m => ({
        role: m.role as 'user' | 'assistant',
        content: m.content,
        messageId: m.message_id,
        vote: null,
      }));
      setMessages(loaded);
      setSessionId(sid);
      setShowHistory(false);
    } catch {
      toast.error('Не удалось загрузить сессию.');
    } finally {
      setLoadingSessionId(null);
    }
  };

  const handleDeleteSession = async (sid: string) => {
    setDeletingSessionId(sid);
    try {
      await api.delete(`/api/v1/ai/sessions/${sid}/`);
      setSessions(prev => {
        const next = prev.filter(s => s.session_id !== sid);
        // Если история стала пустой — автоматически возвращаемся в чат.
        if (next.length === 0) setShowHistory(false);
        return next;
      });
      if (sessionId === sid) {
        setSessionId(null);
        setMessages([]);
      }
      toast.success('Сессия удалена.');
    } catch {
      toast.error('Не удалось удалить сессию.');
    } finally {
      setDeletingSessionId(null);
    }
  };

  usePipelinePolling({
    pipelineId: activePipelineId,
    onStatusUpdate: (data) => {
      setMessages(prev =>
        prev.map(msg =>
          msg.pipelineId === data.id
            ? { ...msg, pipelineStatus: data.status, pipelineSteps: data.steps }
            : msg,
        ),
      );
    },
    onComplete: (result) => {
      setActivePipelineId(null);
      setMessages(prev =>
        prev.map(msg =>
          msg.isPipelinePlaceholder && msg.pipelineId === activePipelineId
            ? { ...msg, content: result, isPipelinePlaceholder: false, pipelineStatus: 'COMPLETED' }
            : msg,
        ),
      );
    },
    onError: (errorMsg) => {
      setActivePipelineId(null);
      setMessages(prev =>
        prev.map(msg =>
          msg.isPipelinePlaceholder && msg.pipelineId === activePipelineId
            ? { ...msg, content: `⚠️ ${errorMsg}`, isPipelinePlaceholder: false, pipelineStatus: 'FAILED' }
            : msg,
        ),
      );
    },
  });

  const sendFeedback = async (msgIndex: number, vote: 'up' | 'down') => {
    const msg = messages[msgIndex];
    if (!msg || !msg.messageId) return;
    const newVote = msg.vote === vote ? null : vote;
    setMessages(prev =>
      prev.map((m, i) => (i === msgIndex ? { ...m, vote: newVote } : m)),
    );
    try {
      await api.post('/api/v1/ai/chat/feedback/', {
        message_id: msg.messageId,
        vote,
      });
    } catch {
      setMessages(prev =>
        prev.map((m, i) => (i === msgIndex ? { ...m, vote: msg.vote } : m)),
      );
    }
  };

  const sendMessage = async () => {
    const text = input.trim();
    if (!text || loading) return;

    const userMsg: Message = { role: 'user', content: text };
    setMessages(prev => [...prev, userMsg]);
    setInput('');
    setLoading(true);

    try {
      const effectiveProductId = product?.id ?? productIdProp ?? undefined;
      const payload: Record<string, unknown> = {
        ...buildChatPayload(text, messages, context, effectiveProductId),
        ...(sessionId ? { session_id: sessionId } : {}),
      };
      let r: {
        data: {
          answer?: string;
          reply?: string;
          session_id?: string;
          session_key?: string;
          products?: ProductCard[];
          pipeline_id?: number;
          status?: string;
          message_id?: number;
          business_meta?: BusinessMeta | null;
        };
        status?: number;
      };
      if (attachment) {
        const fd = new FormData();
        fd.append('message', String(payload.message));
        if (payload.context) fd.append('context', String(payload.context));
        if (payload.history) fd.append('history', JSON.stringify(payload.history));
        if (payload.product_id !== undefined) fd.append('product_id', String(payload.product_id));
        if (sessionId) fd.append('session_id', sessionId);
        fd.append('attachment', attachment);
        r = await api.post('/api/v1/ai/chat/', fd, {
          headers: { 'Content-Type': 'multipart/form-data' },
        });
        setAttachment(null);
        if (fileRef.current) fileRef.current.value = '';
      } else {
        r = await api.post('/api/v1/ai/chat/', payload);
      }

      const newSessionId = r.data.session_id ?? r.data.session_key;
      if (newSessionId) setSessionId(newSessionId);

      const pipelineId = r.data.pipeline_id ?? null;
      const messageId = r.data.message_id ?? undefined;

      if (pipelineId !== null && pipelineId !== undefined) {
        const placeholderContent = r.data.answer ?? r.data.reply ?? '🔍 Анализирую...';
        const placeholderMsg: Message = {
          role: 'assistant',
          content: placeholderContent,
          pipelineId,
          pipelineStatus: 'RUNNING',
          pipelineSteps: [],
          isPipelinePlaceholder: true,
          messageId,
          vote: null,
        };
        setMessages(prev => [...prev, placeholderMsg]);
        setActivePipelineId(pipelineId);
      } else {
        const assistantContent = r.data.answer ?? r.data.reply ?? '';
        const products = r.data.products ?? [];
        const businessMeta = r.data.business_meta ?? null;
        setMessages(prev => [
          ...prev,
          { role: 'assistant', content: assistantContent, products, messageId, vote: null, businessMeta },
        ]);
      }
    } catch {
      toast.error('AI недоступен. Проверьте настройки провайдера.');
      setMessages(prev => prev.slice(0, -1));
    } finally {
      setLoading(false);
    }
  };

  const handleCopyBubble = async (content: string, idx: number) => {
    try {
      await navigator.clipboard.writeText(content);
      setCopiedMsgIdx(idx);
      toast.success('Скопировано!');
      setTimeout(() => setCopiedMsgIdx(prev => (prev === idx ? null : prev)), 2000);
    } catch {
      toast.error('Не удалось скопировать');
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendMessage();
    }
  };

  const groupedSessions = sessions.reduce<Record<string, SessionSummary[]>>((acc, s) => {
    const key = s.context || '';
    if (!acc[key]) acc[key] = [];
    acc[key].push(s);
    return acc;
  }, {});

  return (
    <>
      <button
        onClick={() => setOpen(v => !v)}
        style={styles.fab}
        title={presentation.title}
        aria-label="Открыть чат"
      >
        {open ? '✕' : '🤖'}
        {!open && unreadCount > 0 && (
          <span style={styles.badge} data-testid="chat-unread-badge">
            {unreadCount > 99 ? '99+' : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div style={styles.panel}>
          <div style={styles.header}>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
              <span style={{ fontWeight: 700, fontSize: 14, color: '#fff' }}>🤖 {presentation.title}</span>
              <div style={{ display: 'flex', gap: 6 }}>
                <button
                  type="button"
                  onClick={handleNewChat}
                  style={{ ...styles.historyBtn, background: 'rgba(255,255,255,0.12)' }}
                  title="Новый диалог"
                  aria-label="Начать новый диалог"
                  data-testid="new-chat-btn"
                >
                  ✏️ Новый
                </button>
                <button
                  type="button"
                  onClick={handleToggleHistory}
                  style={{
                    ...styles.historyBtn,
                    background: showHistory ? '#2563eb' : 'rgba(255,255,255,0.12)',
                  }}
                  title="История сессий"
                  aria-label="Показать историю сессий"
                  data-testid="history-toggle-btn"
                >
                  🕐 История
                </button>
              </div>
            </div>
            <span style={{ fontSize: 11, color: '#93c5fd' }}>{presentation.scope}</span>
            {product && (
              <span style={{ fontSize: 11, color: '#bfdbfe', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }} data-testid="chat-header-product-name">
                Сейчас: {product.name}
              </span>
            )}
          </div>

          {showHistory ? (
            <div style={styles.historyPanel} data-testid="history-panel">
              {sessionsLoading ? (
                <div style={styles.historyEmpty}>Загрузка...</div>
              ) : sessions.length === 0 ? (
                <div style={styles.historyEmpty}>История диалогов пуста.</div>
              ) : (
                Object.entries(groupedSessions).map(([ctx, ctxSessions]) => (
                  <div key={ctx} data-testid={`history-group-${ctx || 'general'}`}>
                    <div style={styles.historyGroupLabel}>
                      {CONTEXT_LABELS[ctx] ?? ctx}
                    </div>
                    {ctxSessions.map(s => (
                      <div
                        key={s.session_id}
                        style={{
                          ...styles.historyItem,
                          ...(sessionId === s.session_id ? styles.historyItemActive : {}),
                        }}
                        data-testid={`history-session-${s.session_id}`}
                      >
                        <button
                          type="button"
                          onClick={() => handleLoadSession(s.session_id)}
                          disabled={loadingSessionId === s.session_id}
                          style={styles.historyItemBtn}
                          aria-label={`Загрузить сессию от ${formatSessionDate(s.updated_at)}`}
                        >
                          <span style={styles.historyItemDate}>
                            {formatSessionDate(s.updated_at)}
                          </span>
                          <span style={styles.historyItemCount}>
                            {s.message_count} сообщ.
                          </span>
                          {loadingSessionId === s.session_id && (
                            <span style={{ fontSize: 10, color: '#94a3b8' }}>⟳</span>
                          )}
                        </button>
                        <button
                          type="button"
                          onClick={() => handleDeleteSession(s.session_id)}
                          disabled={deletingSessionId === s.session_id}
                          style={styles.historyDeleteBtn}
                          aria-label="Удалить сессию"
                          title="Удалить сессию"
                          data-testid={`history-delete-${s.session_id}`}
                        >
                          {deletingSessionId === s.session_id ? '⟳' : '✕'}
                        </button>
                      </div>
                    ))}
                  </div>
                ))
              )}
            </div>
          ) : (
            <>
              <div style={styles.messages}>
                {messages.length === 0 && (
                  <div style={styles.emptyChat}>{greeting}</div>
                )}
                {messages.map((msg, i) => (
                  <div key={i} style={{ alignSelf: msg.role === 'user' ? 'flex-end' : 'flex-start', maxWidth: '95%' }}>
                    <div
                      style={{
                        ...styles.bubble,
                        alignSelf: msg.role === 'user' ? 'flex-end' : 'flex-start',
                        background: msg.role === 'user' ? '#2563eb' : '#f1f5f9',
                        color: msg.role === 'user' ? '#fff' : '#1e293b',
                        borderBottomRightRadius: msg.role === 'user' ? 4 : 12,
                        borderBottomLeftRadius: msg.role === 'assistant' ? 4 : 12,
                      }}
                    >
                      {msg.role === 'assistant' && msg.isPipelinePlaceholder ? (
                        <div>
                          <div style={styles.bubbleText} data-testid="pipeline-placeholder">
                            {msg.content}
                          </div>
                          {msg.pipelineSteps && msg.pipelineSteps.length > 0 && (() => {
                            const total = msg.pipelineSteps!.length;
                            const done = msg.pipelineSteps!.filter(
                              s => s.status === 'COMPLETED' || s.status === 'FAILED',
                            ).length;
                            const pct = Math.round((done / total) * 100);
                            return (
                              <div style={styles.progressWrapper} data-testid="pipeline-progress">
                                <div style={styles.progressHeader}>
                                  <span style={styles.progressLabel} data-testid="pipeline-progress-label">
                                    {done}/{total} шагов
                                  </span>
                                  <span style={styles.progressPct} data-testid="pipeline-progress-pct">
                                    {pct}%
                                  </span>
                                </div>
                                <div style={styles.progressTrack} aria-label={`Прогресс: ${pct}%`}>
                                  <div
                                    style={{
                                      ...styles.progressBar,
                                      width: `${pct}%`,
                                      background: pct === 100 ? '#22c55e' : '#2563eb',
                                    }}
                                    data-testid="pipeline-progress-bar"
                                  />
                                </div>
                              </div>
                            );
                          })()}
                          {msg.pipelineSteps && msg.pipelineSteps.length > 0 && (
                            <div style={styles.pipelineSteps} data-testid="pipeline-steps">
                              {msg.pipelineSteps.map(step => (
                                <div key={step.id} style={styles.pipelineStep}>
                                  <span style={{ ...styles.stepIcon, color: STEP_STATUS_COLOR[step.status] ?? '#94a3b8' }}>
                                    {STEP_STATUS_ICON[step.status] ?? '○'}
                                  </span>
                                  <span style={styles.stepName}>{step.agent_name}</span>
                                  {step.completed_at ? (
                                    <span style={styles.stepTimestamp}>{formatStepTime(step.completed_at)}</span>
                                  ) : step.status === 'RUNNING' ? (
                                    <span style={{ ...styles.stepTimestamp, color: '#2563eb' }}>
                                      {'started at '}
                                      <span data-testid="step-started-at">{formatStepTime(step.created_at)}</span>
                                      {' '}
                                      <span data-testid="step-elapsed">+{formatElapsedShort(step.created_at, nowMs)}</span>
                                    </span>
                                  ) : null}
                                </div>
                              ))}
                            </div>
                          )}
                          {msg.pipelineStatus === 'RUNNING' && (
                            <div style={styles.pipelineRunning} data-testid="pipeline-running">
                              ⟳ Выполняется...
                            </div>
                          )}
                        </div>
                      ) : msg.role === 'assistant' ? (
                        <>
                          <div
                            style={styles.bubbleText}
                            dangerouslySetInnerHTML={{ __html: markdownToHtml(msg.content) }}
                          />
                          {msg.businessMeta && (
                            <BusinessMetaPanel meta={msg.businessMeta} />
                          )}
                          {msg.pipelineId && msg.pipelineSteps && msg.pipelineSteps.length > 0 && (
                            <div style={styles.pipelineTimeline} data-testid="pipeline-timeline">
                              {msg.pipelineSteps.map(step => (
                                <div key={step.id} style={styles.timelineStep}>
                                  <span style={{ color: STEP_STATUS_COLOR[step.status] ?? '#94a3b8', fontSize: 11, width: 14, textAlign: 'center', flexShrink: 0 }}>
                                    {STEP_STATUS_ICON[step.status] ?? '○'}
                                  </span>
                                  <span style={styles.stepName}>{step.agent_name}</span>
                                  {step.completed_at && (
                                    <span style={styles.stepTimestamp}>{formatStepTime(step.completed_at)}</span>
                                  )}
                                </div>
                              ))}
                            </div>
                          )}
                          {msg.pipelineId && (msg.pipelineStatus === 'COMPLETED' || msg.pipelineStatus === 'FAILED') && (
                            <div style={styles.bubbleActions}>
                              <button
                                onClick={() => handleCopyBubble(msg.content, i)}
                                style={styles.copyBubbleBtn}
                                data-testid="pipeline-copy-btn"
                                aria-label="Копировать результат"
                              >
                                {copiedMsgIdx === i ? '✓ Скопировано' : '📋 Копировать'}
                              </button>
                              <Link
                                to={`/ai/agent/${msg.pipelineId}`}
                                style={styles.reportLink}
                                data-testid="pipeline-report-link"
                              >
                                Открыть полный отчёт →
                              </Link>
                            </div>
                          )}
                        </>
                      ) : (
                        <pre style={styles.bubbleText}>{msg.content}</pre>
                      )}
                    </div>
                    {msg.role === 'assistant' && !msg.isPipelinePlaceholder && msg.messageId && (
                      <div style={styles.feedbackRow} data-testid="feedback-row">
                        <button
                          type="button"
                          onClick={() => sendFeedback(i, 'up')}
                          style={{
                            ...styles.feedbackBtn,
                            background: msg.vote === 'up' ? '#dcfce7' : 'transparent',
                            color: msg.vote === 'up' ? '#16a34a' : '#94a3b8',
                          }}
                          aria-label="Полезно"
                          title="Полезный ответ"
                          data-testid="feedback-up"
                        >
                          👍
                        </button>
                        <button
                          type="button"
                          onClick={() => sendFeedback(i, 'down')}
                          style={{
                            ...styles.feedbackBtn,
                            background: msg.vote === 'down' ? '#fee2e2' : 'transparent',
                            color: msg.vote === 'down' ? '#dc2626' : '#94a3b8',
                          }}
                          aria-label="Не полезно"
                          title="Неполезный ответ"
                          data-testid="feedback-down"
                        >
                          👎
                        </button>
                      </div>
                    )}
                    {msg.role === 'assistant' && msg.products && msg.products.length > 0 && (
                      <div style={styles.productList} data-testid="product-cards">
                        {msg.products.map(p => (
                          <Link
                            key={p.id}
                            to={`/shop/products/${p.id}`}
                            style={{ textDecoration: 'none', color: 'inherit' }}
                            data-testid={`product-card-link-${p.id}`}
                          >
                            <div style={styles.productCard} data-testid={`product-card-${p.id}`}>
                              <div style={styles.productName}>{p.name}</div>
                              {p.brand && <div style={styles.productBrand}>{p.brand}</div>}
                              <div style={styles.productPrice}>
                                {p.price} {p.currency}
                              </div>
                              {p.category && (
                                <div style={styles.productCategory}>{p.category}</div>
                              )}
                              {p.description && (
                                <div style={styles.productDesc}>{p.description}</div>
                              )}
                              <div style={{ fontSize: 10, color: '#64748b', marginTop: 2 }}>
                                В наличии: {p.stock} шт.
                              </div>
                            </div>
                          </Link>
                        ))}
                      </div>
                    )}
                  </div>
                ))}
                {loading && (
                  <div style={{ ...styles.bubble, alignSelf: 'flex-start', background: '#f1f5f9' }}>
                    <span style={{ fontSize: 18 }}>⋯</span>
                  </div>
                )}
                <div ref={bottomRef} />
              </div>

              {attachment && (
                <div style={styles.attachmentRow}>
                  <span>📎 {attachment.name} ({Math.round(attachment.size / 1024)} КБ)</span>
                  <button
                    type="button"
                    onClick={() => {
                      setAttachment(null);
                      if (fileRef.current) fileRef.current.value = '';
                    }}
                    style={styles.attachmentClear}
                    aria-label="Убрать вложение"
                  >
                    ✕
                  </button>
                </div>
              )}
              <div style={styles.inputRow}>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".txt,.pdf,text/plain,application/pdf"
                  onChange={onPickFile}
                  style={{ display: 'none' }}
                  data-testid="ai-chat-file-input"
                />
                <button
                  type="button"
                  onClick={() => fileRef.current?.click()}
                  disabled={loading}
                  style={styles.attachBtn}
                  title="Прикрепить файл"
                  aria-label="Прикрепить файл"
                >
                  📎
                </button>
                <textarea
                  value={input}
                  onChange={e => setInput(e.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder={presentation.placeholder}
                  rows={2}
                  style={styles.textarea}
                  disabled={loading}
                />
                <button
                  onClick={sendMessage}
                  disabled={loading || !input.trim()}
                  style={styles.sendBtn}
                  aria-label="Отправить"
                >
                  ➤
                </button>
              </div>
            </>
          )}
        </div>
      )}
    </>
  );
}

const styles: Record<string, React.CSSProperties> = {
  fab: {
    position: 'fixed',
    bottom: 28,
    right: 28,
    width: 54,
    height: 54,
    borderRadius: '50%',
    background: '#2563eb',
    color: '#fff',
    fontSize: 24,
    border: 'none',
    cursor: 'pointer',
    boxShadow: '0 4px 16px rgba(37,99,235,0.4)',
    zIndex: 1000,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    transition: 'transform 0.15s',
  },
  badge: {
    position: 'absolute',
    top: -4,
    right: -4,
    background: '#ef4444',
    color: '#fff',
    borderRadius: '50%',
    minWidth: 20,
    height: 20,
    fontSize: 11,
    fontWeight: 700,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    pointerEvents: 'none',
    padding: '0 4px',
    lineHeight: 1,
    boxSizing: 'border-box',
  },
  panel: {
    position: 'fixed',
    bottom: 94,
    right: 28,
    width: 360,
    height: 480,
    background: '#fff',
    borderRadius: 16,
    boxShadow: '0 8px 40px rgba(0,0,0,0.18)',
    display: 'flex',
    flexDirection: 'column',
    zIndex: 999,
    overflow: 'hidden',
    border: '1px solid #e2e8f0',
  },
  header: {
    background: '#1e293b',
    padding: '14px 18px',
    display: 'flex',
    flexDirection: 'column',
    gap: 4,
    flexShrink: 0,
  },
  historyBtn: {
    border: 'none',
    borderRadius: 6,
    padding: '3px 8px',
    fontSize: 11,
    color: '#fff',
    cursor: 'pointer',
    fontWeight: 600,
    transition: 'background 0.15s',
  },
  historyPanel: {
    flex: 1,
    overflowY: 'auto',
    padding: '10px 12px',
    display: 'flex',
    flexDirection: 'column',
    gap: 2,
    background: '#f8fafc',
  },
  historyEmpty: {
    textAlign: 'center',
    fontSize: 13,
    color: '#94a3b8',
    padding: '40px 10px',
  },
  historyGroupLabel: {
    fontSize: 10,
    fontWeight: 700,
    color: '#64748b',
    textTransform: 'uppercase',
    letterSpacing: '0.05em',
    padding: '8px 4px 4px',
  },
  historyItem: {
    display: 'flex',
    alignItems: 'center',
    gap: 4,
    borderRadius: 8,
    marginBottom: 2,
    background: '#fff',
    border: '1px solid #e2e8f0',
    overflow: 'hidden',
  },
  historyItemActive: {
    border: '1px solid #2563eb',
    background: '#eff6ff',
  },
  historyItemBtn: {
    flex: 1,
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    padding: '8px 10px',
    background: 'transparent',
    border: 'none',
    cursor: 'pointer',
    textAlign: 'left' as const,
    minWidth: 0,
  },
  historyItemDate: {
    fontSize: 12,
    color: '#1e293b',
    fontWeight: 500,
    flexShrink: 0,
  },
  historyItemCount: {
    fontSize: 11,
    color: '#94a3b8',
    marginLeft: 'auto',
    flexShrink: 0,
  },
  historyDeleteBtn: {
    background: 'transparent',
    border: 'none',
    color: '#94a3b8',
    cursor: 'pointer',
    fontSize: 12,
    padding: '8px 10px',
    flexShrink: 0,
    transition: 'color 0.15s',
  },
  messages: {
    flex: 1,
    overflowY: 'auto',
    padding: '14px 14px',
    display: 'flex',
    flexDirection: 'column',
    gap: 10,
  },
  emptyChat: {
    textAlign: 'center',
    fontSize: 13,
    color: '#94a3b8',
    padding: '30px 10px',
    lineHeight: 1.6,
  },
  bubble: {
    maxWidth: '80%',
    padding: '10px 14px',
    borderRadius: 12,
    fontSize: 13,
    lineHeight: 1.5,
  },
  bubbleText: {
    margin: 0,
    fontFamily: 'inherit',
    fontSize: 13,
    whiteSpace: 'pre-wrap',
    lineHeight: 1.5,
  },
  progressWrapper: {
    marginTop: 8,
    marginBottom: 2,
  },
  progressHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 4,
  },
  progressLabel: {
    fontSize: 11,
    fontWeight: 600,
    color: '#475569',
  },
  progressPct: {
    fontSize: 11,
    color: '#94a3b8',
  },
  progressTrack: {
    height: 5,
    borderRadius: 4,
    background: '#e2e8f0',
    overflow: 'hidden',
  },
  progressBar: {
    height: '100%',
    borderRadius: 4,
    transition: 'width 0.4s ease, background 0.4s ease',
  },
  pipelineSteps: {
    marginTop: 8,
    display: 'flex',
    flexDirection: 'column',
    gap: 3,
    borderTop: '1px solid #e2e8f0',
    paddingTop: 6,
  },
  pipelineStep: {
    display: 'flex',
    alignItems: 'center',
    gap: 6,
    fontSize: 11,
    color: '#475569',
  },
  stepIcon: {
    fontSize: 12,
    width: 14,
    textAlign: 'center',
    flexShrink: 0,
  },
  stepName: {
    fontSize: 11,
    color: '#64748b',
    flex: 1,
  },
  stepTimestamp: {
    fontSize: 10,
    color: '#94a3b8',
    flexShrink: 0,
  },
  pipelineRunning: {
    fontSize: 11,
    color: '#2563eb',
    marginTop: 4,
    fontStyle: 'italic',
  },
  pipelineTimeline: {
    marginTop: 8,
    display: 'flex',
    flexDirection: 'column',
    gap: 3,
    borderTop: '1px solid #e2e8f0',
    paddingTop: 6,
  },
  timelineStep: {
    display: 'flex',
    alignItems: 'center',
    gap: 6,
    fontSize: 11,
    color: '#475569',
  },
  bubbleActions: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
    marginTop: 8,
    flexWrap: 'wrap' as const,
  },
  copyBubbleBtn: {
    padding: '3px 10px',
    borderRadius: 6,
    border: '1px solid #22c55e',
    background: '#f0fdf4',
    color: '#166534',
    fontSize: 11,
    fontWeight: 600,
    cursor: 'pointer',
    flexShrink: 0,
  },
  reportLink: {
    display: 'inline-block',
    fontSize: 11,
    color: '#2563eb',
    textDecoration: 'none',
    fontWeight: 600,
  },
  inputRow: {
    display: 'flex',
    gap: 8,
    padding: '10px 12px',
    borderTop: '1px solid #f1f5f9',
    alignItems: 'flex-end',
    flexShrink: 0,
  },
  textarea: {
    flex: 1,
    resize: 'none',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: '8px 10px',
    fontSize: 13,
    color: '#1e293b',
    fontFamily: 'inherit',
    lineHeight: 1.4,
  },
  attachmentRow: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 6,
    padding: '6px 12px',
    background: '#f1f5f9',
    fontSize: 11,
    color: '#475569',
    borderTop: '1px solid #e2e8f0',
  },
  attachmentClear: {
    background: 'transparent',
    border: 'none',
    color: '#ef4444',
    cursor: 'pointer',
    fontSize: 14,
    lineHeight: 1,
  },
  attachBtn: {
    width: 36,
    height: 36,
    borderRadius: 8,
    background: '#e2e8f0',
    color: '#1e293b',
    border: 'none',
    fontSize: 16,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  sendBtn: {
    width: 36,
    height: 36,
    borderRadius: 8,
    background: '#2563eb',
    color: '#fff',
    border: 'none',
    fontSize: 16,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
  },
  feedbackRow: {
    display: 'flex',
    gap: 4,
    marginTop: 4,
    marginLeft: 2,
  },
  feedbackBtn: {
    border: 'none',
    borderRadius: 6,
    padding: '2px 6px',
    fontSize: 13,
    cursor: 'pointer',
    lineHeight: 1,
    transition: 'background 0.15s',
  },
  productList: {
    display: 'flex',
    flexDirection: 'column',
    gap: 6,
    marginTop: 6,
  },
  productCard: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: '8px 10px',
    fontSize: 12,
    color: '#1e293b',
    boxShadow: '0 1px 4px rgba(0,0,0,0.06)',
  },
  productName: {
    fontWeight: 600,
    fontSize: 13,
    marginBottom: 2,
  },
  productBrand: {
    fontSize: 11,
    color: '#64748b',
    marginBottom: 2,
  },
  productPrice: {
    fontWeight: 700,
    color: '#2563eb',
    fontSize: 13,
    marginBottom: 2,
  },
  productCategory: {
    fontSize: 10,
    color: '#94a3b8',
    marginBottom: 2,
  },
  productDesc: {
    fontSize: 11,
    color: '#475569',
    lineHeight: 1.4,
    marginTop: 2,
  },
};
