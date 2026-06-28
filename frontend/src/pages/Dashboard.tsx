import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
} from 'recharts';
import { Card, StatCard } from '../components/ui/Card';
import { Table, Column } from '../components/ui/Table';
import api from '../api/client';
import toast from 'react-hot-toast';
import { useMarketplaceStatusPolling, MarketplaceStatus } from '../hooks/useMarketplaceStatusPolling';
import { ZonePageHero } from '../components/ZonePageHero';
import { Button } from '../components/ui/Button';

interface ApiRootLink {
  url: string;
}

interface ApiRoot {
  [key: string]: ApiRootLink | string;
}

interface OrderByMonth {
  month: string;
  count: number;
  revenue: number;
}

interface TopCity {
  city: string;
  count: number;
}

interface DashboardSummary {
  users_total: number;
  orders_total: number;
  suppliers_total: number;
  products_total: number;
  orders_by_month: OrderByMonth[];
  top_cities: TopCity[];
}

interface AIProviderStatus {
  provider: string;
  base_url: string;
  model: string;
  reachable: boolean;
  latency_ms: number | null;
}

interface EndpointRow {
  id: string;
  name: string;
  url: string;
}

const ENDPOINT_COLUMNS: Column<EndpointRow>[] = [
  { key: 'name', header: 'Эндпоинт' },
  {
    key: 'url',
    header: 'URL',
    render: (row) => (
      <a href={row.url} target="_blank" rel="noreferrer" style={{ color: '#2563eb' }}>
        {row.url}
      </a>
    ),
  },
];

function AIProviderBadge({ status }: { status: AIProviderStatus }) {
  const ok = status.reachable;
  const badgeColor = ok ? '#22c55e' : '#ef4444';
  const badgeBg = ok ? '#f0fdf4' : '#fef2f2';
  const badgeBorder = ok ? '#bbf7d0' : '#fecaca';

  return (
    <div className="ai-provider-badge">
      <div
        style={{
          display: 'inline-flex',
          alignItems: 'center',
          gap: 6,
          padding: '4px 10px',
          borderRadius: 20,
          background: badgeBg,
          border: `1px solid ${badgeBorder}`,
          fontSize: 13,
          fontWeight: 600,
          color: badgeColor,
          flexShrink: 0,
        }}
      >
        <span
          style={{
            width: 8,
            height: 8,
            borderRadius: '50%',
            background: badgeColor,
            display: 'inline-block',
          }}
        />
        {ok ? 'Доступен' : 'Недоступен'}
      </div>
      <span style={{ fontSize: 13, color: '#475569' }}>
        <strong>Провайдер:</strong> {status.provider}
      </span>
      <span style={{ fontSize: 13, color: '#475569' }}>
        <strong>Модель:</strong> {status.model}
      </span>
      {status.latency_ms !== null && (
        <span style={{ fontSize: 13, color: '#475569' }}>
          <strong>Задержка:</strong> {status.latency_ms} мс
        </span>
      )}
      {status.base_url && (
        <span
          style={{
            fontSize: 12,
            color: '#94a3b8',
            wordBreak: 'break-all',
          }}
        >
          {status.base_url}
        </span>
      )}
    </div>
  );
}

function MarketplaceStatusWidget({ statuses }: { statuses: MarketplaceStatus[] }) {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
      {statuses.map((mp) => {
        const dotColor = !mp.configured
          ? '#94a3b8'
          : mp.reachable === false
            ? '#f59e0b'
            : '#22c55e';
        const label = !mp.configured
          ? 'Не настроен'
          : mp.reachable === false
            ? 'Нет связи'
            : 'Подключён';
        return (
          <div key={mp.marketplace_id} className="mp-status-row">
            <span
              style={{
                width: 10,
                height: 10,
                borderRadius: '50%',
                background: dotColor,
                flexShrink: 0,
                display: 'inline-block',
              }}
            />
            <span className="mp-status-name">{mp.name}</span>
            <span
              style={{
                fontSize: 12,
                color:
                  !mp.configured ? '#94a3b8' : mp.reachable === false ? '#b45309' : '#166534',
              }}
            >
              {label}
            </span>
            {!mp.configured && mp.env_hint && (
              <span style={{ fontSize: 11, color: '#94a3b8' }}>
                — нужно:{' '}
                <code
                  style={{
                    background: '#f1f5f9',
                    padding: '1px 4px',
                    borderRadius: 3,
                    fontSize: 11,
                  }}
                >
                  {mp.env_hint}
                </code>
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}

function OrdersByMonthChart({ data }: { data: OrderByMonth[] }) {
  if (data.length === 0) {
    return (
      <p style={{ fontSize: 13, color: '#94a3b8', textAlign: 'center', padding: '24px 0' }}>
        Нет данных за последние 6 месяцев
      </p>
    );
  }
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <div>
        <p style={{ fontSize: 12, color: '#64748b', marginBottom: 8 }}>Количество заказов</p>
        <ResponsiveContainer width="100%" height={180}>
          <BarChart data={data} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
            <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#64748b' }} />
            <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
            <Tooltip
              formatter={(value: number) => [value, 'Заказов']}
              contentStyle={{ fontSize: 12 }}
            />
            <Bar dataKey="count" fill="#3b82f6" radius={[3, 3, 0, 0]} name="Заказов" />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <div>
        <p style={{ fontSize: 12, color: '#64748b', marginBottom: 8 }}>Выручка (руб.)</p>
        <ResponsiveContainer width="100%" height={180}>
          <BarChart data={data} margin={{ top: 4, right: 8, left: 0, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
            <XAxis dataKey="month" tick={{ fontSize: 11, fill: '#64748b' }} />
            <YAxis tick={{ fontSize: 11, fill: '#64748b' }} />
            <Tooltip
              formatter={(value: number) => [value.toLocaleString('ru-RU'), '₽']}
              contentStyle={{ fontSize: 12 }}
            />
            <Bar dataKey="revenue" fill="#22c55e" radius={[3, 3, 0, 0]} name="Выручка" />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function TopCitiesChart({ data }: { data: TopCity[] }) {
  if (data.length === 0) {
    return (
      <p style={{ fontSize: 13, color: '#94a3b8', textAlign: 'center', padding: '24px 0' }}>
        Нет данных по городам
      </p>
    );
  }
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart
        data={data}
        layout="vertical"
        margin={{ top: 4, right: 16, left: 8, bottom: 0 }}
      >
        <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" horizontal={false} />
        <XAxis type="number" allowDecimals={false} tick={{ fontSize: 11, fill: '#64748b' }} />
        <YAxis
          type="category"
          dataKey="city"
          width={100}
          tick={{ fontSize: 11, fill: '#64748b' }}
        />
        <Tooltip
          formatter={(value: number) => [value, 'Заказов']}
          contentStyle={{ fontSize: 12 }}
        />
        <Bar dataKey="count" fill="#8b5cf6" radius={[0, 3, 3, 0]} name="Заказов" />
      </BarChart>
    </ResponsiveContainer>
  );
}

export default function Dashboard() {
  const [summary, setSummary] = useState<DashboardSummary | null>(null);
  const [endpoints, setEndpoints] = useState<EndpointRow[]>([]);
  const [loadingApi, setLoadingApi] = useState(true);
  const [aiStatus, setAiStatus] = useState<AIProviderStatus | null>(null);
  const marketplaceStatuses = useMarketplaceStatusPolling();

  useEffect(() => {
    api
      .get<DashboardSummary>('/api/v1/analytics/dashboard-summary/')
      .then((res) => setSummary(res.data))
      .catch(() => toast.error('Не удалось загрузить статистику дашборда.'));
  }, []);

  useEffect(() => {
    api
      .get<ApiRoot>('/api/v1/')
      .then((res) => {
        const rows: EndpointRow[] = Object.entries(res.data)
          .filter(([, v]) => typeof v === 'object' && v !== null && 'url' in v)
          .map(([key, v]) => ({
            id: key,
            name: key,
            url: (v as ApiRootLink).url,
          }));
        setEndpoints(rows);
      })
      .catch(() => toast.error('Не удалось загрузить API root'))
      .finally(() => setLoadingApi(false));
  }, []);

  useEffect(() => {
    api
      .get<AIProviderStatus>('/api/v1/ai/provider-status/')
      .then((res) => setAiStatus(res.data))
      .catch(() => {});
  }, []);

  const fmt = (n: number | undefined) => (n === undefined ? '—' : n.toLocaleString('ru-RU'));

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <ZonePageHero
        zone="ops"
        eyebrow="Операционная панель"
        title="Дашборд"
        subtitle="Сводка по сети: пользователи, заказы и AI-провайдер. Ниже — детальная аналитика; быстрые ссылки ведут к узлам, маркетплейсам и франшизе."
      >
        <Link to="/ops/network" style={{ textDecoration: 'none' }}>
          <Button variant="primary">Сеть поставщиков</Button>
        </Link>
        <Link to="/ops/marketplaces" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Маркетплейсы</Button>
        </Link>
        <Link to="/ops/franchise" style={{ textDecoration: 'none' }}>
          <Button variant="ghost">Франшиза</Button>
        </Link>
      </ZonePageHero>

      <div className="stat-grid">
        <StatCard
          label="Пользователей"
          value={fmt(summary?.users_total)}
          icon="👥"
        />
        <StatCard
          label="Заказов"
          value={fmt(summary?.orders_total)}
          icon="📦"
        />
        <StatCard
          label="Поставщиков"
          value={fmt(summary?.suppliers_total)}
          icon="🏭"
        />
        <StatCard
          label="Товаров"
          value={fmt(summary?.products_total)}
          icon="🗂️"
        />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 16 }}>
        <Card
          title="Заказы и выручка за 6 месяцев"
          subtitle="По месяцам — количество заказов и выручка"
        >
          <OrdersByMonthChart data={summary?.orders_by_month ?? []} />
        </Card>
        <Card
          title="Топ городов по заказам"
          subtitle="5 городов с наибольшим числом заказов"
        >
          <TopCitiesChart data={summary?.top_cities ?? []} />
        </Card>
      </div>

      {aiStatus !== null && (
        <Card title="AI-провайдер" subtitle="Текущий провайдер и доступность">
          <AIProviderBadge status={aiStatus} />
        </Card>
      )}

      {marketplaceStatuses !== null && (
        <Card title="Маркетплейсы" subtitle="Статус подключений к торговым площадкам">
          <MarketplaceStatusWidget statuses={marketplaceStatuses} />
        </Card>
      )}

      <Card title="API эндпоинты" subtitle="Доступные ресурсы /api/v1/">
        <Table
          columns={ENDPOINT_COLUMNS}
          data={endpoints}
          loading={loadingApi}
          emptyText="API root не вернул ссылки"
        />
      </Card>
    </div>
  );
}
