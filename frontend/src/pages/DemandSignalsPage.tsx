import { useEffect, useState, useCallback } from 'react';
import api from '../api/client';
import toast from 'react-hot-toast';
import { Card } from '../components/ui/Card';
import { Table, Column } from '../components/ui/Table';

export interface DemandSignalRow {
  product_id: number;
  product_name: string;
  matched_users: number;
  high_priority_share: number;
  avg_target_price: number;
  currency: string;
  cities: string[];
  window_days: number;
}

export interface DemandSignalsResponse {
  results: DemandSignalRow[];
  total: number;
  window_days: number;
  min_count: number;
  unmatched_items_count: number;
}

const WINDOW_OPTIONS = [
  { value: 7, label: '7 дней' },
  { value: 30, label: '30 дней' },
  { value: 90, label: '90 дней' },
  { value: 365, label: 'Год' },
];

const COLUMNS: Column<DemandSignalRow>[] = [
  { key: 'product_name', header: 'Товар' },
  {
    key: 'matched_users',
    header: 'Уник. пользователей',
    render: (r) => <span style={{ fontWeight: 600 }}>{r.matched_users}</span>,
  },
  {
    key: 'high_priority_share',
    header: 'Доля HIGH',
    render: (r) => `${Math.round(r.high_priority_share * 100)}%`,
  },
  {
    key: 'avg_target_price',
    header: 'Ср. желаемая цена',
    render: (r) =>
      r.avg_target_price > 0
        ? `${r.avg_target_price.toLocaleString('ru-RU')} ${r.currency}`
        : '—',
  },
  {
    key: 'cities',
    header: 'Города',
    render: (r) => (r.cities.length > 0 ? r.cities.join(', ') : '—'),
  },
];

export default function DemandSignalsPage() {
  const [data, setData] = useState<DemandSignalsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [windowDays, setWindowDays] = useState(30);

  const load = useCallback((days: number) => {
    setLoading(true);
    setError('');
    api
      .get<DemandSignalsResponse>('/api/v1/analytics/demand-signals/', {
        params: { window_days: days },
      })
      .then((r) => setData(r.data))
      .catch(() => {
        setError('Не удалось загрузить агрегаты спроса.');
        toast.error('Не удалось загрузить агрегаты спроса.');
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    load(windowDays);
  }, [windowDays, load]);

  const isEmpty = !loading && !error && data !== null && data.results.length === 0;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
      <div>
        <h1 style={{ fontSize: 22, fontWeight: 700, color: '#1e293b', marginBottom: 4 }}>
          Спрос по сети
        </h1>
        <p style={{ fontSize: 14, color: '#64748b' }}>
          Обезличенные сигналы из вишлистов · k-anonymity ≥ {data?.min_count ?? 5}
        </p>
      </div>

      <Card title="Фильтры">
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <label style={{ fontSize: 13, color: '#64748b', fontWeight: 500 }}>Окно:</label>
          <select
            value={windowDays}
            onChange={(e) => setWindowDays(Number(e.target.value))}
            aria-label="Окно агрегации"
            style={{
              padding: '6px 10px',
              border: '1px solid #e2e8f0',
              borderRadius: 6,
              fontSize: 13,
              background: '#fff',
              color: '#1e293b',
            }}
          >
            {WINDOW_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </div>
      </Card>

      <Card title="Агрегаты по товарам" subtitle="Сортировка по числу уникальных пользователей">
        {error && (
          <div
            role="alert"
            style={{
              padding: 14,
              borderRadius: 8,
              background: '#fef2f2',
              border: '1px solid #fecaca',
              color: '#b91c1c',
              fontSize: 13,
            }}
          >
            {error}
          </div>
        )}
        {!error && isEmpty && (
          <div
            style={{
              padding: '32px 16px',
              textAlign: 'center',
              color: '#94a3b8',
              fontSize: 14,
            }}
          >
            Пока нет агрегатов — нужно ≥{data?.min_count ?? 5} пользователей с одинаковым товаром.
          </div>
        )}
        {!error && !isEmpty && (
          <Table
            columns={COLUMNS}
            data={data?.results ?? []}
            loading={loading}
            emptyText="Нет данных"
          />
        )}
        {data && data.unmatched_items_count > 0 && (
          <div
            style={{
              marginTop: 12,
              padding: '10px 12px',
              borderRadius: 6,
              background: '#fffbeb',
              border: '1px solid #fde68a',
              color: '#92400e',
              fontSize: 12,
            }}
          >
            {data.unmatched_items_count} позиций без привязки к каталогу — не попадают в агрегаты.
          </div>
        )}
      </Card>
    </div>
  );
}
