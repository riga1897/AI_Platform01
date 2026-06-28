import { useState, useEffect, useCallback, useRef, Fragment } from 'react';
import { useSearchParams } from 'react-router-dom';
import api from '../api/client';
import toast from 'react-hot-toast';

interface B2BClient {
  id: number;
  name: string;
  inn: string;
  price_tier: string;
  price_tier_display: string;
  discount_percent: number;
  members_count: number;
  is_active: boolean;
}

interface PaginatedB2BClients {
  count: number;
  next: string | null;
  previous: string | null;
  results: B2BClient[];
}

interface TierHistoryEntry {
  id: number;
  old_tier: string;
  old_tier_display: string;
  new_tier: string;
  new_tier_display: string;
  changed_by: string | null;
  changed_at: string;
}

interface TierHistoryResponse {
  organization_id: number;
  organization_name: string;
  count: number;
  results: TierHistoryEntry[];
}

const TIER_OPTIONS = [
  { value: 'RETAIL', label: 'Розничный (0%)', discount: 0 },
  { value: 'BRONZE', label: 'Бронза (−5%)', discount: 5 },
  { value: 'SILVER', label: 'Серебро (−10%)', discount: 10 },
  { value: 'GOLD', label: 'Золото (−15%)', discount: 15 },
];

const TIER_COLORS: Record<string, { bg: string; color: string; border: string }> = {
  RETAIL: { bg: '#f8fafc', color: '#64748b', border: '#e2e8f0' },
  BRONZE: { bg: '#fff7ed', color: '#c2410c', border: '#fed7aa' },
  SILVER: { bg: '#f1f5f9', color: '#475569', border: '#cbd5e1' },
  GOLD: { bg: '#fefce8', color: '#92400e', border: '#fde68a' },
};

const FILTER_TIERS = [
  { value: '', label: 'Все тиры' },
  { value: 'RETAIL', label: 'Розничный' },
  { value: 'BRONZE', label: 'Бронза' },
  { value: 'SILVER', label: 'Серебро' },
  { value: 'GOLD', label: 'Золото' },
];

const FILTER_ACTIVITY = [
  { value: '', label: 'Все' },
  { value: 'true', label: 'Активные' },
  { value: 'false', label: 'Неактивные' },
];

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString('ru-RU', {
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}

function TierHistoryPanel({ orgId }: { orgId: number }) {
  const [history, setHistory] = useState<TierHistoryEntry[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    api
      .get<TierHistoryResponse>(`/api/v1/b2b/clients/${orgId}/tier-history/`)
      .then(res => setHistory(res.data.results))
      .catch(() => toast.error('Не удалось загрузить историю тира'))
      .finally(() => setLoading(false));
  }, [orgId]);

  if (loading) {
    return <div style={historyStyles.loading}>Загрузка истории...</div>;
  }

  if (history.length === 0) {
    return <div style={historyStyles.empty}>История изменений отсутствует</div>;
  }

  return (
    <table style={historyStyles.table}>
      <thead>
        <tr>
          <th style={historyStyles.th}>Дата</th>
          <th style={historyStyles.th}>Было</th>
          <th style={historyStyles.th}>Стало</th>
          <th style={historyStyles.th}>Кто изменил</th>
        </tr>
      </thead>
      <tbody>
        {history.map(entry => {
          const oldStyle = TIER_COLORS[entry.old_tier] || TIER_COLORS.RETAIL;
          const newStyle = TIER_COLORS[entry.new_tier] || TIER_COLORS.RETAIL;
          return (
            <tr key={entry.id} style={historyStyles.row}>
              <td style={historyStyles.td}>{formatDate(entry.changed_at)}</td>
              <td style={historyStyles.td}>
                <span style={{ ...historyStyles.tierBadge, background: oldStyle.bg, color: oldStyle.color, border: `1px solid ${oldStyle.border}` }}>
                  {entry.old_tier_display}
                </span>
              </td>
              <td style={historyStyles.td}>
                <span style={{ ...historyStyles.tierBadge, background: newStyle.bg, color: newStyle.color, border: `1px solid ${newStyle.border}` }}>
                  {entry.new_tier_display}
                </span>
              </td>
              <td style={historyStyles.td}>
                <span style={historyStyles.changedBy}>{entry.changed_by ?? '—'}</span>
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

const PAGE_SIZE = 20;

type SortField = 'name' | 'members_count' | 'discount_percent';
type SortDir = 'asc' | 'desc';

function nextSort(
  current: { field: SortField; dir: SortDir } | null,
  field: SortField,
): { field: SortField; dir: SortDir } | null {
  if (!current || current.field !== field) return { field, dir: 'asc' };
  if (current.dir === 'asc') return { field, dir: 'desc' };
  return null;
}

function SortIcon({ field, sort }: { field: SortField; sort: { field: SortField; dir: SortDir } | null }) {
  if (!sort || sort.field !== field) {
    return <span style={{ opacity: 0.3, marginLeft: 4, fontSize: 10 }}>⇅</span>;
  }
  return <span style={{ marginLeft: 4, fontSize: 11, color: '#2563eb' }}>{sort.dir === 'asc' ? '↑' : '↓'}</span>;
}

export default function B2BClientsPage() {
  const [searchParams, setSearchParams] = useSearchParams();

  const [clients, setClients] = useState<B2BClient[]>([]);
  const [totalCount, setTotalCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [updating, setUpdating] = useState<Record<number, boolean>>({});
  const [expandedHistory, setExpandedHistory] = useState<Record<number, boolean>>({});

  const search = searchParams.get('search') ?? '';
  const priceTier = searchParams.get('price_tier') ?? '';
  const isActive = searchParams.get('is_active') ?? '';
  const rawPage = parseInt(searchParams.get('page') ?? '1', 10);
  const page = Number.isFinite(rawPage) && rawPage > 0 ? rawPage : 1;
  const orderingParam = searchParams.get('ordering') ?? '';

  const sort: { field: SortField; dir: SortDir } | null = (() => {
    if (!orderingParam) return null;
    const raw = orderingParam.replace(/^-/, '') as SortField;
    const validFields: SortField[] = ['name', 'members_count', 'discount_percent'];
    if (!validFields.includes(raw)) return null;
    return { field: raw, dir: orderingParam.startsWith('-') ? 'desc' : 'asc' };
  })();

  const [searchInput, setSearchInput] = useState(search);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));

  const setPage = (newPage: number) => {
    setSearchParams(prev => {
      const next = new URLSearchParams(prev);
      if (newPage <= 1) {
        next.delete('page');
      } else {
        next.set('page', String(newPage));
      }
      return next;
    }, { replace: true });
  };

  const setFilterParam = (key: string, value: string) => {
    setSearchParams(prev => {
      const next = new URLSearchParams(prev);
      if (value) {
        next.set(key, value);
      } else {
        next.delete(key);
      }
      next.delete('page');
      return next;
    }, { replace: true });
  };

  const handleSortClick = (field: SortField) => {
    const next = nextSort(sort, field);
    setSearchParams(prev => {
      const params = new URLSearchParams(prev);
      if (next) {
        params.set('ordering', next.dir === 'desc' ? `-${next.field}` : next.field);
      } else {
        params.delete('ordering');
      }
      params.delete('page');
      return params;
    }, { replace: true });
  };

  const handleSearchChange = (value: string) => {
    setSearchInput(value);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(() => {
      setFilterParam('search', value);
    }, 280);
  };

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const params: Record<string, string> = {};
      if (search) params.search = search;
      if (priceTier) params.price_tier = priceTier;
      if (isActive) params.is_active = isActive;
      if (orderingParam) params.ordering = orderingParam;
      params.page = String(page);
      params.page_size = String(PAGE_SIZE);

      const res = await api.get<PaginatedB2BClients>('/api/v1/b2b/clients/', { params });
      setClients(res.data.results);
      setTotalCount(res.data.count);
    } catch {
      toast.error('Не удалось загрузить список клиентов');
    } finally {
      setLoading(false);
    }
  }, [search, priceTier, isActive, orderingParam, page]);

  useEffect(() => { load(); }, [load]);

  const handleTierChange = async (orgId: number, newTier: string) => {
    setUpdating(prev => ({ ...prev, [orgId]: true }));
    const prevClients = clients;
    setClients(prev =>
      prev.map(c => {
        if (c.id !== orgId) return c;
        const opt = TIER_OPTIONS.find(o => o.value === newTier);
        return {
          ...c,
          price_tier: newTier,
          price_tier_display: opt?.label ?? newTier,
          discount_percent: opt?.discount ?? 0,
        };
      })
    );

    try {
      const res = await api.patch<B2BClient>(`/api/v1/b2b/clients/${orgId}/set-tier/`, {
        price_tier: newTier,
      });
      setClients(prev => prev.map(c => (c.id === orgId ? res.data : c)));
      setExpandedHistory(prev => ({ ...prev, [orgId]: false }));
      toast.success('Тир обновлён');
    } catch {
      setClients(prevClients);
      toast.error('Ошибка при смене тира');
    } finally {
      setUpdating(prev => ({ ...prev, [orgId]: false }));
    }
  };

  const toggleHistory = (orgId: number) => {
    setExpandedHistory(prev => ({ ...prev, [orgId]: !prev[orgId] }));
  };

  return (
    <div style={styles.root}>
      <div style={styles.header}>
        <div>
          <h1 style={styles.title}>B2B-клиенты</h1>
          <p style={styles.subtitle}>Управление ценовыми тирами организаций</p>
        </div>
        <div style={styles.countBadge}>{totalCount} орг.</div>
      </div>

      <div style={styles.filters}>
        <input
          type="text"
          placeholder="Поиск по названию..."
          value={searchInput}
          onChange={e => handleSearchChange(e.target.value)}
          style={styles.searchInput}
        />

        <div style={styles.pillGroup}>
          {FILTER_TIERS.map(opt => (
            <button
              key={opt.value}
              onClick={() => setFilterParam('price_tier', opt.value)}
              style={{
                ...styles.pill,
                ...(priceTier === opt.value ? styles.pillActive : {}),
              }}
            >
              {opt.label}
            </button>
          ))}
        </div>

        <div style={styles.pillGroup}>
          {FILTER_ACTIVITY.map(opt => (
            <button
              key={opt.value}
              onClick={() => setFilterParam('is_active', opt.value)}
              style={{
                ...styles.pill,
                ...(isActive === opt.value ? styles.pillActiveGreen : {}),
              }}
            >
              {opt.label}
            </button>
          ))}
        </div>
      </div>

      {loading ? (
        <div style={styles.empty}>Загрузка клиентов...</div>
      ) : clients.length === 0 ? (
        <div style={styles.emptyBox}>
          <div style={{ fontSize: 40, marginBottom: 12 }}>🏢</div>
          <div style={{ fontWeight: 600, color: '#334155', marginBottom: 6 }}>Нет B2B-клиентов</div>
          <div style={{ fontSize: 13, color: '#64748b' }}>
            {search || priceTier || isActive
              ? 'Нет организаций, соответствующих фильтрам'
              : 'B2B-организации появятся здесь после регистрации'}
          </div>
        </div>
      ) : (
        <div style={styles.tableWrapper}>
          <table style={styles.table}>
            <thead>
              <tr style={styles.tableHead}>
                <th style={styles.th}>
                  <button onClick={() => handleSortClick('name')} style={styles.sortBtn}>
                    Организация<SortIcon field="name" sort={sort} />
                  </button>
                </th>
                <th style={styles.th}>ИНН</th>
                <th style={{ ...styles.th, textAlign: 'center' }}>
                  <button onClick={() => handleSortClick('members_count')} style={{ ...styles.sortBtn, justifyContent: 'center' }}>
                    Сотрудников<SortIcon field="members_count" sort={sort} />
                  </button>
                </th>
                <th style={styles.th}>Ценовой тир</th>
                <th style={{ ...styles.th, textAlign: 'center' }}>
                  <button onClick={() => handleSortClick('discount_percent')} style={{ ...styles.sortBtn, justifyContent: 'center' }}>
                    Скидка<SortIcon field="discount_percent" sort={sort} />
                  </button>
                </th>
                <th style={{ ...styles.th, textAlign: 'center' }}>Статус</th>
                <th style={{ ...styles.th, textAlign: 'center' }}>История</th>
              </tr>
            </thead>
            <tbody>
              {clients.map((client, idx) => {
                const tierStyle = TIER_COLORS[client.price_tier] || TIER_COLORS.RETAIL;
                const isExpanded = !!expandedHistory[client.id];
                return (
                  <Fragment key={client.id}>
                    <tr
                      style={{ ...styles.tableRow, background: idx % 2 === 0 ? '#fff' : '#f8fafc' }}
                    >
                      <td style={styles.td}>
                        <span style={styles.orgName}>{client.name}</span>
                      </td>
                      <td style={styles.td}>
                        <span style={styles.inn}>{client.inn}</span>
                      </td>
                      <td style={{ ...styles.td, textAlign: 'center' }}>
                        <span style={styles.membersCount}>{client.members_count}</span>
                      </td>
                      <td style={styles.td}>
                        <select
                          value={client.price_tier}
                          onChange={e => handleTierChange(client.id, e.target.value)}
                          disabled={updating[client.id]}
                          style={{
                            ...styles.tierSelect,
                            background: tierStyle.bg,
                            color: tierStyle.color,
                            borderColor: tierStyle.border,
                            opacity: updating[client.id] ? 0.6 : 1,
                          }}
                        >
                          {TIER_OPTIONS.map(opt => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </td>
                      <td style={{ ...styles.td, textAlign: 'center' }}>
                        <span
                          style={{
                            ...styles.discountBadge,
                            background: client.discount_percent > 0 ? '#f0fdf4' : '#f8fafc',
                            color: client.discount_percent > 0 ? '#16a34a' : '#94a3b8',
                            border: `1px solid ${client.discount_percent > 0 ? '#bbf7d0' : '#e2e8f0'}`,
                          }}
                        >
                          {client.discount_percent > 0 ? `−${client.discount_percent}%` : '0%'}
                        </span>
                      </td>
                      <td style={{ ...styles.td, textAlign: 'center' }}>
                        <span
                          style={{
                            ...styles.statusDot,
                            background: client.is_active ? '#22c55e' : '#ef4444',
                          }}
                          title={client.is_active ? 'Активна' : 'Неактивна'}
                        />
                      </td>
                      <td style={{ ...styles.td, textAlign: 'center' }}>
                        <button
                          onClick={() => toggleHistory(client.id)}
                          style={{
                            ...styles.historyBtn,
                            background: isExpanded ? '#eff6ff' : '#f8fafc',
                            color: isExpanded ? '#2563eb' : '#64748b',
                            borderColor: isExpanded ? '#bfdbfe' : '#e2e8f0',
                          }}
                          title="История изменений тира"
                        >
                          {isExpanded ? '▲ Скрыть' : '▼ История'}
                        </button>
                      </td>
                    </tr>
                    {isExpanded && (
                      <tr style={{ background: '#f8fbff' }}>
                        <td colSpan={7} style={{ padding: '0 16px 12px 32px' }}>
                          <div style={historyStyles.panel}>
                            <div style={historyStyles.panelTitle}>
                              История изменений тира — {client.name}
                            </div>
                            <TierHistoryPanel orgId={client.id} />
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {!loading && totalPages > 1 && (
        <div style={styles.pagination}>
          <button
            onClick={() => setPage(page - 1)}
            disabled={page <= 1}
            style={{
              ...styles.pageBtn,
              ...(page <= 1 ? styles.pageBtnDisabled : {}),
            }}
          >
            ← Пред.
          </button>
          <span style={styles.pageInfo}>
            Страница {page} из {totalPages}
          </span>
          <button
            onClick={() => setPage(page + 1)}
            disabled={page >= totalPages}
            style={{
              ...styles.pageBtn,
              ...(page >= totalPages ? styles.pageBtnDisabled : {}),
            }}
          >
            След. →
          </button>
        </div>
      )}

      <div style={styles.legend}>
        <span style={styles.legendTitle}>Тиры и скидки:</span>
        {TIER_OPTIONS.map(opt => {
          const tc = TIER_COLORS[opt.value];
          return (
            <span
              key={opt.value}
              style={{
                padding: '3px 10px',
                borderRadius: 20,
                fontSize: 12,
                fontWeight: 600,
                background: tc.bg,
                color: tc.color,
                border: `1px solid ${tc.border}`,
              }}
            >
              {opt.label}
            </span>
          );
        })}
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  root: {
    maxWidth: 1100,
    margin: '0 auto',
    display: 'flex',
    flexDirection: 'column',
    gap: 24,
  },
  header: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'flex-start',
  },
  title: { fontSize: 22, fontWeight: 700, color: '#1e293b', margin: 0 },
  subtitle: { fontSize: 13, color: '#64748b', marginTop: 4, marginBottom: 0 },
  countBadge: {
    padding: '6px 14px',
    background: '#eff6ff',
    color: '#2563eb',
    border: '1px solid #bfdbfe',
    borderRadius: 20,
    fontSize: 13,
    fontWeight: 700,
  },
  filters: {
    display: 'flex',
    flexDirection: 'column',
    gap: 10,
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 12,
    padding: '16px',
  },
  searchInput: {
    width: '100%',
    padding: '9px 14px',
    borderRadius: 8,
    border: '1px solid #e2e8f0',
    fontSize: 14,
    color: '#1e293b',
    outline: 'none',
    boxSizing: 'border-box',
  },
  pillGroup: {
    display: 'flex',
    gap: 6,
    flexWrap: 'wrap',
  },
  pill: {
    padding: '5px 14px',
    borderRadius: 20,
    border: '1px solid #e2e8f0',
    background: '#f8fafc',
    color: '#64748b',
    fontSize: 13,
    fontWeight: 500,
    cursor: 'pointer',
    transition: 'all 0.15s',
  },
  pillActive: {
    background: '#eff6ff',
    color: '#2563eb',
    border: '1px solid #bfdbfe',
    fontWeight: 700,
  },
  pillActiveGreen: {
    background: '#f0fdf4',
    color: '#16a34a',
    border: '1px solid #bbf7d0',
    fontWeight: 700,
  },
  empty: {
    textAlign: 'center',
    color: '#94a3b8',
    padding: '60px 0',
    fontSize: 15,
  },
  emptyBox: {
    textAlign: 'center',
    padding: '40px',
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 12,
  },
  tableWrapper: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 12,
    overflow: 'hidden',
    boxShadow: '0 1px 3px rgba(0,0,0,0.05)',
  },
  table: {
    width: '100%',
    borderCollapse: 'collapse',
  },
  tableHead: {
    background: '#f8fafc',
    borderBottom: '2px solid #e2e8f0',
  },
  th: {
    padding: '12px 16px',
    fontSize: 11,
    fontWeight: 700,
    color: '#64748b',
    textTransform: 'uppercase',
    letterSpacing: '0.05em',
    textAlign: 'left',
  },
  tableRow: {
    borderBottom: '1px solid #f1f5f9',
    transition: 'background 0.1s',
  },
  td: {
    padding: '14px 16px',
    fontSize: 14,
    color: '#334155',
    verticalAlign: 'middle',
  },
  orgName: {
    fontWeight: 600,
    color: '#1e293b',
  },
  inn: {
    fontSize: 12,
    color: '#94a3b8',
    fontFamily: 'monospace',
  },
  membersCount: {
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    minWidth: 28,
    height: 28,
    borderRadius: '50%',
    background: '#eff6ff',
    color: '#2563eb',
    fontSize: 13,
    fontWeight: 700,
  },
  tierSelect: {
    padding: '6px 10px',
    borderRadius: 8,
    border: '1px solid',
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    outline: 'none',
    minWidth: 160,
  },
  discountBadge: {
    display: 'inline-block',
    padding: '3px 10px',
    borderRadius: 20,
    fontSize: 13,
    fontWeight: 700,
  },
  statusDot: {
    display: 'inline-block',
    width: 10,
    height: 10,
    borderRadius: '50%',
  },
  historyBtn: {
    padding: '4px 10px',
    borderRadius: 6,
    border: '1px solid',
    fontSize: 11,
    fontWeight: 600,
    cursor: 'pointer',
    outline: 'none',
    transition: 'all 0.15s',
  },
  sortBtn: {
    display: 'inline-flex',
    alignItems: 'center',
    background: 'none',
    border: 'none',
    padding: 0,
    cursor: 'pointer',
    fontSize: 'inherit',
    fontWeight: 'inherit',
    color: 'inherit',
    textTransform: 'inherit',
    letterSpacing: 'inherit',
    outline: 'none',
    width: '100%',
  },
  pagination: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 16,
  },
  pageBtn: {
    padding: '7px 18px',
    borderRadius: 8,
    border: '1px solid #e2e8f0',
    background: '#fff',
    color: '#334155',
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    outline: 'none',
    transition: 'all 0.15s',
  },
  pageBtnDisabled: {
    color: '#94a3b8',
    cursor: 'not-allowed',
    background: '#f8fafc',
  },
  pageInfo: {
    fontSize: 13,
    fontWeight: 600,
    color: '#475569',
  },
  legend: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    flexWrap: 'wrap',
  },
  legendTitle: {
    fontSize: 12,
    color: '#64748b',
    fontWeight: 600,
  },
};

const historyStyles: Record<string, React.CSSProperties> = {
  panel: {
    background: '#fff',
    border: '1px solid #dbeafe',
    borderRadius: 8,
    padding: '12px 16px',
    marginTop: 4,
  },
  panelTitle: {
    fontSize: 12,
    fontWeight: 700,
    color: '#2563eb',
    marginBottom: 8,
    textTransform: 'uppercase',
    letterSpacing: '0.04em',
  },
  table: {
    width: '100%',
    borderCollapse: 'collapse',
    fontSize: 12,
  },
  th: {
    padding: '6px 10px',
    fontWeight: 700,
    color: '#64748b',
    textAlign: 'left',
    borderBottom: '1px solid #e2e8f0',
    fontSize: 11,
    textTransform: 'uppercase',
  },
  row: {
    borderBottom: '1px solid #f1f5f9',
  },
  td: {
    padding: '6px 10px',
    color: '#334155',
    verticalAlign: 'middle',
  },
  tierBadge: {
    display: 'inline-block',
    padding: '2px 8px',
    borderRadius: 12,
    fontSize: 11,
    fontWeight: 600,
  },
  changedBy: {
    fontFamily: 'monospace',
    fontSize: 11,
    color: '#64748b',
  },
  loading: {
    fontSize: 12,
    color: '#94a3b8',
    padding: '8px 0',
  },
  empty: {
    fontSize: 12,
    color: '#94a3b8',
    fontStyle: 'italic',
    padding: '8px 0',
  },
};
