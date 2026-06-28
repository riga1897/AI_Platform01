import { useEffect, useState } from 'react';
import {
  BarChart,
  Bar,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Legend,
} from 'recharts';
import { Link } from 'react-router-dom';
import { Card, StatCard } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import api from '../api/client';
import toast from 'react-hot-toast';
import { ZonePageHero } from '../components/ZonePageHero';

interface TopProduct {
  product_id: number;
  product_name: string;
  total_qty: number;
  total_revenue: number;
}

interface NodeKPI {
  node_id: number;
  node_name: string;
  node_type: string;
  hierarchy_level: number;
  city: string;
  revenue: number;
  order_count: number;
  avg_order_value: number;
  top_products: TopProduct[];
}

interface FranchiseSummaryResponse {
  nodes: NodeKPI[];
  total: number;
}

interface ChartPoint {
  date: string;
  value: number;
}

interface ForecastResponse {
  node_id: number;
  node_name: string;
  period: string;
  history_points: ChartPoint[];
  forecast_points: ChartPoint[];
  forecast_text: string;
  fallback: boolean;
  provider: string;
  latency_ms: number;
}

interface CombinedChartPoint {
  date: string;
  history?: number;
  forecast?: number;
}

const PIE_COLORS = ['#2563eb', '#7c3aed', '#0891b2', '#059669', '#d97706', '#dc2626'];

const PERIOD_LABELS: Record<string, string> = {
  week: 'Неделя',
  month: 'Месяц',
  quarter: 'Квартал',
};

const NODE_TYPE_LABELS: Record<string, string> = {
  FACTORY: 'Завод',
  RETAIL_NETWORK: 'Розничная сеть',
  INDIVIDUAL_ENTREPRENEUR: 'ИП',
};

function formatRub(value: number): string {
  if (value >= 1_000_000) return `₽${(value / 1_000_000).toFixed(1)}М`;
  if (value >= 1_000) return `₽${(value / 1_000).toFixed(0)}К`;
  return `₽${value.toFixed(0)}`;
}

function buildChartData(
  history: ChartPoint[],
  forecast: ChartPoint[],
): CombinedChartPoint[] {
  const map = new Map<string, CombinedChartPoint>();
  for (const p of history) {
    map.set(p.date, { date: p.date, history: p.value });
  }
  for (const p of forecast) {
    const existing = map.get(p.date);
    if (existing) {
      existing.forecast = p.value;
    } else {
      map.set(p.date, { date: p.date, forecast: p.value });
    }
  }
  return Array.from(map.values()).sort((a, b) => a.date.localeCompare(b.date));
}

export default function FranchiseDashboardPage() {
  const [nodes, setNodes] = useState<NodeKPI[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedNodeId, setSelectedNodeId] = useState<number | ''>('');
  const [forecastPeriod, setForecastPeriod] = useState<'week' | 'month' | 'quarter'>('month');
  const [forecast, setForecast] = useState<ForecastResponse | null>(null);
  const [forecastLoading, setForecastLoading] = useState(false);

  useEffect(() => {
    setLoading(true);
    api
      .get<FranchiseSummaryResponse>('/api/v1/franchise/summary/')
      .then((res) => {
        setNodes(res.data.nodes);
        if (res.data.nodes.length > 0 && selectedNodeId === '') {
          setSelectedNodeId(res.data.nodes[0].node_id);
        }
      })
      .catch(() => toast.error('Не удалось загрузить аналитику франшиз'))
      .finally(() => setLoading(false));
  }, []);

  const selectedNode = nodes.find((n) => n.node_id === selectedNodeId) ?? null;

  const totalRevenue = nodes.reduce((s, n) => s + n.revenue, 0);
  const totalOrders = nodes.reduce((s, n) => s + n.order_count, 0);
  const activeNodes = nodes.filter((n) => n.order_count > 0).length;

  const revenueBarData = [...nodes]
    .sort((a, b) => b.revenue - a.revenue)
    .slice(0, 8)
    .map((n) => ({
      name: n.node_name.length > 12 ? n.node_name.slice(0, 12) + '…' : n.node_name,
      revenue: n.revenue,
    }));

  const pieData = nodes
    .filter((n) => n.revenue > 0)
    .slice(0, 6)
    .map((n) => ({ name: n.node_name, value: n.revenue }));

  const handleForecast = async () => {
    if (!selectedNodeId) {
      toast.error('Выберите узел сети');
      return;
    }
    setForecastLoading(true);
    setForecast(null);
    try {
      const res = await api.get<ForecastResponse>('/api/v1/franchise/forecast/', {
        params: { node_id: selectedNodeId, period: forecastPeriod },
      });
      setForecast(res.data);
    } catch (err: unknown) {
      const anyErr = err as { response?: { data?: { detail?: string } } };
      const msg = anyErr?.response?.data?.detail ?? 'Ошибка при генерации прогноза';
      toast.error(msg);
    } finally {
      setForecastLoading(false);
    }
  };

  const chartData = forecast
    ? buildChartData(forecast.history_points, forecast.forecast_points)
    : [];

  const shortDate = (d: string) => d.slice(5);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <ZonePageHero
        zone="ops"
        eyebrow="Франшиза и регионы"
        title="Аналитика франчайзинговой сети"
        subtitle="Сравнивайте выручку узлов, доли рынка и прогноз спроса с помощью AI — чтобы вовремя пополнить склад и скорректировать промо."
      >
        <Link to="/dashboard" style={{ textDecoration: 'none' }}>
          <Button variant="primary">Общий дашборд</Button>
        </Link>
        <Link to="/network" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Дерево сети</Button>
        </Link>
      </ZonePageHero>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 16 }}>
        <StatCard label="Всего узлов" value={String(nodes.length)} icon="🏪" />
        <StatCard label="Активных узлов" value={String(activeNodes)} icon="✅" />
        <StatCard label="Всего заказов" value={String(totalOrders)} icon="📦" />
        <StatCard label="Общая выручка" value={formatRub(totalRevenue)} icon="💰" />
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr', gap: 20 }}>
        <Card title="Выручка по узлам (топ-8)" subtitle="Подтверждённые и доставленные заказы">
          {loading ? (
            <div style={styles.loader}>Загрузка…</div>
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={revenueBarData} margin={{ top: 5, right: 5, left: 0, bottom: 40 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
                <XAxis
                  dataKey="name"
                  tick={{ fontSize: 10, fill: '#94a3b8' }}
                  axisLine={false}
                  tickLine={false}
                  angle={-30}
                  textAnchor="end"
                />
                <YAxis
                  tick={{ fontSize: 10, fill: '#94a3b8' }}
                  axisLine={false}
                  tickLine={false}
                  tickFormatter={(v) => formatRub(v as number)}
                />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: 'none', borderRadius: 8, color: '#f1f5f9', fontSize: 12 }}
                  formatter={(v) => [formatRub(v as number), 'Выручка']}
                />
                <Bar dataKey="revenue" fill="#2563eb" radius={[4, 4, 0, 0]} name="Выручка" />
              </BarChart>
            </ResponsiveContainer>
          )}
        </Card>

        <Card title="Доля выручки" subtitle="По узлам сети">
          {loading ? (
            <div style={styles.loader}>Загрузка…</div>
          ) : pieData.length === 0 ? (
            <div style={{ ...styles.empty, padding: '24px 16px' }}>
              <div style={{ fontWeight: 600, color: '#334155', marginBottom: 8 }}>Нет данных для диаграммы</div>
              <div style={{ fontSize: 13, color: '#64748b', marginBottom: 12 }}>
                Как только узлы начнут продавать, появится распределение выручки — используйте фильтр периода выше.
              </div>
              <Link to="/employee/products" style={{ textDecoration: 'none' }}>
                <Button variant="secondary">Проверить ассортимент</Button>
              </Link>
            </div>
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie
                  data={pieData}
                  cx="50%"
                  cy="45%"
                  outerRadius={80}
                  dataKey="value"
                  nameKey="name"
                  label={false}
                >
                  {pieData.map((_, i) => (
                    <Cell key={i} fill={PIE_COLORS[i % PIE_COLORS.length]} />
                  ))}
                </Pie>
                <Legend
                  wrapperStyle={{ fontSize: 10 }}
                  formatter={(value: string) =>
                    value.length > 16 ? value.slice(0, 16) + '…' : value
                  }
                />
                <Tooltip
                  contentStyle={{ background: '#1e293b', border: 'none', borderRadius: 8, color: '#f1f5f9', fontSize: 12 }}
                  formatter={(v) => [formatRub(v as number), 'Выручка']}
                />
              </PieChart>
            </ResponsiveContainer>
          )}
        </Card>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
        <Card title="Узлы сети" subtitle="Выберите узел для деталей и прогноза">
          {loading ? (
            <div style={styles.loader}>Загрузка…</div>
          ) : nodes.length === 0 ? (
            <div style={styles.empty}>Нет узлов сети</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 300, overflowY: 'auto' }}>
              {nodes.map((node) => (
                <button
                  key={node.node_id}
                  onClick={() => setSelectedNodeId(node.node_id)}
                  style={{
                    ...styles.nodeBtn,
                    ...(selectedNodeId === node.node_id ? styles.nodeBtnActive : {}),
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <span style={{ fontWeight: 600, fontSize: 13 }}>{node.node_name}</span>
                    <span style={styles.typeBadge}>
                      {NODE_TYPE_LABELS[node.node_type] ?? node.node_type}
                    </span>
                  </div>
                  <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 2 }}>
                    {node.city} · {node.order_count} заказов · {formatRub(node.revenue)}
                  </div>
                </button>
              ))}
            </div>
          )}
        </Card>

        <Card
          title={selectedNode ? `Детали: ${selectedNode.node_name}` : 'Детали узла'}
          subtitle="KPI выбранного узла"
        >
          {!selectedNode ? (
            <div style={styles.empty}>Выберите узел слева</div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
              <div style={styles.kpiGrid}>
                <div style={styles.kpiItem}>
                  <span style={styles.kpiLabel}>Заказов</span>
                  <span style={styles.kpiValue}>{selectedNode.order_count}</span>
                </div>
                <div style={styles.kpiItem}>
                  <span style={styles.kpiLabel}>Выручка</span>
                  <span style={styles.kpiValue}>{formatRub(selectedNode.revenue)}</span>
                </div>
                <div style={styles.kpiItem}>
                  <span style={styles.kpiLabel}>Ср. чек</span>
                  <span style={styles.kpiValue}>{formatRub(selectedNode.avg_order_value)}</span>
                </div>
                <div style={styles.kpiItem}>
                  <span style={styles.kpiLabel}>Уровень</span>
                  <span style={styles.kpiValue}>{selectedNode.hierarchy_level}</span>
                </div>
              </div>
              {selectedNode.top_products.length > 0 && (
                <div>
                  <div style={{ fontSize: 11, color: '#64748b', fontWeight: 600, marginBottom: 6 }}>
                    ТОП ТОВАРЫ
                  </div>
                  {selectedNode.top_products.map((p, i) => (
                    <div key={p.product_id} style={styles.productRow}>
                      <span style={styles.productRank}>#{i + 1}</span>
                      <span style={{ flex: 1, fontSize: 12, color: '#334155' }}>{p.product_name}</span>
                      <span style={styles.productQty}>{p.total_qty} шт.</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </Card>
      </div>

      <Card title="AI-прогноз спроса" subtitle="История продаж и прогноз на выбранный период">
        <div style={{ display: 'flex', gap: 12, alignItems: 'center', marginBottom: 16, flexWrap: 'wrap' }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <label style={styles.label}>Узел сети</label>
            <select
              value={selectedNodeId}
              onChange={(e) => setSelectedNodeId(Number(e.target.value))}
              style={styles.select}
            >
              <option value="">— выберите узел —</option>
              {nodes.map((n) => (
                <option key={n.node_id} value={n.node_id}>
                  {n.node_name} ({n.city})
                </option>
              ))}
            </select>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <label style={styles.label}>Период прогноза</label>
            <select
              value={forecastPeriod}
              onChange={(e) => setForecastPeriod(e.target.value as 'week' | 'month' | 'quarter')}
              style={styles.select}
            >
              {Object.entries(PERIOD_LABELS).map(([val, label]) => (
                <option key={val} value={val}>{label}</option>
              ))}
            </select>
          </div>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
            <label style={{ ...styles.label, color: 'transparent' }}>.</label>
            <button
              onClick={handleForecast}
              disabled={forecastLoading || !selectedNodeId}
              style={{
                ...styles.forecastBtn,
                ...(forecastLoading || !selectedNodeId ? styles.forecastBtnDisabled : {}),
              }}
            >
              {forecastLoading ? 'Анализируем…' : '✨ Получить прогноз'}
            </button>
          </div>
        </div>

        {forecastLoading && (
          <div style={styles.forecastPlaceholder}>
            AI анализирует историю продаж…
          </div>
        )}

        {forecast && !forecastLoading && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
            {forecast.fallback && (
              <div style={styles.fallbackBanner}>
                Используется скользящая средняя — AI-сервис временно недоступен
              </div>
            )}

            <div>
              <div style={{ display: 'flex', gap: 20, marginBottom: 8, alignItems: 'center' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span style={{ display: 'inline-block', width: 24, height: 2, background: '#2563eb' }} />
                  <span style={{ fontSize: 11, color: '#64748b' }}>История продаж</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                  <span style={{ display: 'inline-block', width: 24, height: 2, background: '#f59e0b', borderTop: '2px dashed #f59e0b' }} />
                  <span style={{ fontSize: 11, color: '#64748b' }}>Прогноз</span>
                </div>
                <span style={{ marginLeft: 'auto', fontSize: 11, color: '#94a3b8' }}>
                  {forecast.provider} · {forecast.latency_ms} мс
                </span>
              </div>

              <ResponsiveContainer width="100%" height={220}>
                <LineChart data={chartData} margin={{ top: 5, right: 10, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" vertical={false} />
                  <XAxis
                    dataKey="date"
                    tick={{ fontSize: 9, fill: '#94a3b8' }}
                    axisLine={false}
                    tickLine={false}
                    tickFormatter={shortDate}
                    interval="preserveStartEnd"
                  />
                  <YAxis
                    tick={{ fontSize: 9, fill: '#94a3b8' }}
                    axisLine={false}
                    tickLine={false}
                    allowDecimals={false}
                  />
                  <Tooltip
                    contentStyle={{
                      background: '#1e293b',
                      border: 'none',
                      borderRadius: 8,
                      color: '#f1f5f9',
                      fontSize: 12,
                    }}
                    labelFormatter={(l) => `Дата: ${l}`}
                    formatter={(v, name) => [
                      `${v} ед.`,
                      name === 'history' ? 'История' : 'Прогноз',
                    ]}
                  />
                  <Line
                    type="monotone"
                    dataKey="history"
                    stroke="#2563eb"
                    strokeWidth={2}
                    dot={false}
                    connectNulls={false}
                    name="history"
                  />
                  <Line
                    type="monotone"
                    dataKey="forecast"
                    stroke="#f59e0b"
                    strokeWidth={2}
                    strokeDasharray="6 3"
                    dot={false}
                    connectNulls={false}
                    name="forecast"
                  />
                </LineChart>
              </ResponsiveContainer>
            </div>

            <div style={styles.forecastBox}>
              <div style={styles.forecastHeader}>
                <span style={styles.forecastTitle}>
                  {forecast.node_name} · {PERIOD_LABELS[forecast.period] ?? forecast.period}
                </span>
              </div>
              <p style={styles.forecastText}>{forecast.forecast_text}</p>
            </div>
          </div>
        )}

        {!forecast && !forecastLoading && (
          <div style={styles.forecastPlaceholder}>
            Выберите узел сети и период, затем нажмите «Получить прогноз»
          </div>
        )}
      </Card>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  loader: { padding: '20px 0', textAlign: 'center', color: '#94a3b8', fontSize: 14 },
  empty: { padding: '20px 0', textAlign: 'center', color: '#94a3b8', fontSize: 14 },
  nodeBtn: {
    background: 'transparent',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: '10px 12px',
    textAlign: 'left',
    cursor: 'pointer',
    transition: 'all 0.15s',
    width: '100%',
  },
  nodeBtnActive: {
    background: 'rgba(37,99,235,0.08)',
    borderColor: '#2563eb',
  },
  typeBadge: {
    fontSize: 10,
    background: '#f1f5f9',
    color: '#64748b',
    borderRadius: 4,
    padding: '2px 6px',
    fontWeight: 600,
  },
  kpiGrid: {
    display: 'grid',
    gridTemplateColumns: '1fr 1fr',
    gap: 10,
  },
  kpiItem: {
    background: '#f8fafc',
    borderRadius: 8,
    padding: '10px 12px',
    display: 'flex',
    flexDirection: 'column',
    gap: 2,
  },
  kpiLabel: {
    fontSize: 11,
    color: '#94a3b8',
    fontWeight: 600,
    textTransform: 'uppercase' as const,
    letterSpacing: '0.05em',
  },
  kpiValue: { fontSize: 18, fontWeight: 700, color: '#1e293b' },
  productRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    padding: '5px 0',
    borderBottom: '1px solid #f1f5f9',
  },
  productRank: { fontSize: 11, color: '#94a3b8', width: 20, flexShrink: 0 },
  productQty: { fontSize: 12, color: '#2563eb', fontWeight: 600, flexShrink: 0 },
  label: { fontSize: 12, color: '#64748b', fontWeight: 600 },
  select: {
    padding: '8px 12px',
    borderRadius: 7,
    border: '1px solid #e2e8f0',
    fontSize: 13,
    background: '#fff',
    color: '#1e293b',
    minWidth: 200,
  },
  forecastBtn: {
    padding: '9px 18px',
    background: '#2563eb',
    color: '#fff',
    border: 'none',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
  },
  forecastBtnDisabled: {
    background: '#94a3b8',
    cursor: 'not-allowed',
  },
  fallbackBanner: {
    background: '#fef3c7',
    border: '1px solid #fde68a',
    borderRadius: 8,
    padding: '8px 14px',
    fontSize: 12,
    color: '#92400e',
  },
  forecastBox: {
    background: '#f8fafc',
    border: '1px solid #e2e8f0',
    borderRadius: 10,
    padding: '16px 20px',
  },
  forecastHeader: {
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: 10,
    gap: 10,
    flexWrap: 'wrap' as const,
  },
  forecastTitle: { fontSize: 13, fontWeight: 700, color: '#1e293b' },
  forecastText: {
    fontSize: 14,
    color: '#334155',
    lineHeight: 1.7,
    margin: 0,
    whiteSpace: 'pre-wrap' as const,
  },
  forecastPlaceholder: {
    padding: '24px',
    textAlign: 'center',
    color: '#94a3b8',
    fontSize: 14,
    background: '#f8fafc',
    borderRadius: 10,
    border: '1px dashed #e2e8f0',
  },
};
