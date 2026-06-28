import { useEffect, useState, useCallback } from 'react';
import { Card } from '../components/ui/Card';
import { Button } from '../components/ui/Button';
import { Table, Column } from '../components/ui/Table';
import { FormField, Input, Select, Textarea } from '../components/ui/Form';
import api from '../api/client';
import toast from 'react-hot-toast';
import {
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
} from 'recharts';

interface DemoRow {
  id: number;
  name: string;
  status: string;
  value: number;
}

interface AIPing {
  provider: string;
  key_configured: boolean;
  response: string;
  tokens_input: number;
  tokens_output: number;
  latency_ms: number;
}

interface AIStats {
  provider: string;
  key_configured: boolean;
  window_hours: number;
  total_calls: number;
  error_calls: number;
  avg_latency_ms: number;
  total_cost_usd: string;
}

interface AIHistoryDay {
  date: string;
  total_calls: number;
  error_calls: number;
}

interface AIHistory {
  days: AIHistoryDay[];
}

const DEMO_DATA: DemoRow[] = [
  { id: 1, name: 'Продукт A', status: 'active', value: 12000 },
  { id: 2, name: 'Продукт B', status: 'inactive', value: 8500 },
  { id: 3, name: 'Продукт C', status: 'active', value: 23000 },
  { id: 4, name: 'Продукт D', status: 'pending', value: 5600 },
];

const TABLE_COLS: Column<DemoRow>[] = [
  { key: 'id', header: '#', width: 48 },
  { key: 'name', header: 'Название' },
  {
    key: 'status',
    header: 'Статус',
    render: (row) => {
      const map: Record<string, string> = { active: '#22c55e', inactive: '#94a3b8', pending: '#f59e0b' };
      return (
        <span
          style={{
            display: 'inline-block',
            padding: '2px 8px',
            borderRadius: 20,
            fontSize: 11,
            fontWeight: 600,
            background: map[row.status] + '22',
            color: map[row.status],
          }}
        >
          {row.status}
        </span>
      );
    },
  },
  {
    key: 'value',
    header: 'Значение',
    render: (row) => `₽${row.value.toLocaleString('ru-RU')}`,
  },
];

const LINE_DATA = [
  { name: '1', a: 40, b: 24 },
  { name: '2', a: 30, b: 13 },
  { name: '3', a: 50, b: 38 },
  { name: '4', a: 27, b: 39 },
  { name: '5', a: 60, b: 48 },
  { name: '6', a: 45, b: 35 },
];

const PIE_DATA = [
  { name: 'Электроника', value: 42 },
  { name: 'Аксессуары', value: 28 },
  { name: 'Комплектующие', value: 19 },
  { name: 'Прочее', value: 11 },
];

const PIE_COLORS = ['#2563eb', '#7c3aed', '#22c55e', '#f59e0b'];

function AIStatusCard() {
  const [ping, setPing] = useState<AIPing | null>(null);
  const [stats, setStats] = useState<AIStats | null>(null);
  const [pingError, setPingError] = useState<string | null>(null);
  const [statsError, setStatsError] = useState<string | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    setPingError(null);
    setStatsError(null);
    let isAdmin = true;
    try {
      const r = await api.get<AIStats>('/api/v1/ai/status/');
      setStats(r.data);
      setForbidden(false);
    } catch (e) {
      const err = e as { response?: { status?: number } };
      if (err.response?.status === 403) {
        isAdmin = false;
        setForbidden(true);
        setStats(null);
        setPing(null);
      } else {
        setStatsError('Не удалось получить сводку.');
      }
    }

    if (!isAdmin) {
      setLoading(false);
      return;
    }

    try {
      const r = await api.get<AIPing>('/api/v1/ai/ping/');
      setPing(r.data);
    } catch (e) {
      const err = e as { response?: { status?: number; data?: { detail?: string } } };
      const sc = err.response?.status;
      if (sc === 503) {
        setPingError('AI-провайдер недоступен или ключ не настроен.');
      } else if (sc === 401) {
        setPingError('Требуется авторизация.');
      } else {
        setPingError(err.response?.data?.detail ?? 'Ошибка вызова AI.');
      }
      setPing(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  if (forbidden) {
    return (
      <Card title="Статус AI">
        <div style={{ color: '#64748b', fontSize: 13 }}>
          Доступно только администраторам.
        </div>
      </Card>
    );
  }

  const pingOk = ping && !pingError;

  return (
    <Card
      title="Статус AI"
      subtitle="Здоровье LLM-провайдера и сводка за 24 часа"
      actions={
        <Button variant="secondary" size="sm" onClick={refresh} loading={loading}>
          Проверить сейчас
        </Button>
      }
    >
      {(() => {
        const keyConfigured = ping?.key_configured ?? stats?.key_configured;
        const keyKnown = keyConfigured !== undefined;
        return (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(180px, 1fr))', gap: 16 }}>
            <StatusItem label="Провайдер" value={ping?.provider ?? stats?.provider ?? '—'} />
            <StatusItem
              label="Ключ"
              value={!keyKnown ? '—' : keyConfigured ? 'настроен' : 'не настроен'}
              tone={!keyKnown ? undefined : keyConfigured ? 'ok' : 'warn'}
            />
            <StatusItem
              label="Ping"
              value={pingOk ? 'OK' : pingError ? 'Ошибка' : '…'}
              tone={pingOk ? 'ok' : pingError ? 'err' : undefined}
            />
            <StatusItem
              label="Задержка"
              value={ping ? `${ping.latency_ms} мс` : '—'}
            />
            <StatusItem
              label="Токены ping (in/out)"
              value={ping ? `${ping.tokens_input} / ${ping.tokens_output}` : '—'}
            />
          </div>
        );
      })()}

      {pingError && (
        <div
          style={{
            marginTop: 12,
            padding: '10px 12px',
            background: '#fef2f2',
            border: '1px solid #fecaca',
            color: '#b91c1c',
            borderRadius: 8,
            fontSize: 13,
          }}
        >
          {pingError}
        </div>
      )}

      <div
        style={{
          marginTop: 16,
          paddingTop: 16,
          borderTop: '1px solid #f1f5f9',
        }}
      >
        <div style={{ fontSize: 12, color: '#64748b', marginBottom: 8, fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
          Сводка за 24 часа
        </div>
        {forbidden ? (
          <div style={{ color: '#64748b', fontSize: 13 }}>Доступно только администраторам.</div>
        ) : statsError ? (
          <div style={{ color: '#b91c1c', fontSize: 13 }}>{statsError}</div>
        ) : stats ? (
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(150px, 1fr))', gap: 16 }}>
            <StatusItem label="Всего вызовов" value={stats.total_calls.toString()} />
            <StatusItem
              label="С ошибкой"
              value={stats.error_calls.toString()}
              tone={stats.error_calls > 0 ? 'warn' : 'ok'}
            />
            <StatusItem label="Средняя задержка" value={`${stats.avg_latency_ms} мс`} />
            <StatusItem label="Стоимость, USD" value={Number(stats.total_cost_usd).toFixed(4)} />
          </div>
        ) : (
          <div style={{ color: '#94a3b8', fontSize: 13 }}>Загрузка…</div>
        )}
      </div>
    </Card>
  );
}

function StatusItem({
  label,
  value,
  tone,
}: {
  label: string;
  value: string;
  tone?: 'ok' | 'warn' | 'err';
}) {
  const colors: Record<string, string> = {
    ok: '#16a34a',
    warn: '#d97706',
    err: '#dc2626',
  };
  return (
    <div>
      <div style={{ fontSize: 11, color: '#64748b', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.04em', marginBottom: 4 }}>
        {label}
      </div>
      <div style={{ fontSize: 15, fontWeight: 600, color: tone ? colors[tone] : '#1e293b' }}>{value}</div>
    </div>
  );
}

function AIHistoryChart() {
  const [history, setHistory] = useState<AIHistory | null>(null);
  const [forbidden, setForbidden] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const r = await api.get<AIHistory>('/api/v1/ai/history/');
      setHistory(r.data);
      setForbidden(false);
    } catch (e) {
      const err = e as { response?: { status?: number } };
      if (err.response?.status === 403) {
        setForbidden(true);
      } else {
        setError('Не удалось загрузить историю вызовов.');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  if (forbidden) return null;

  const chartData = history?.days.map((d) => ({
    date: d.date.slice(5),
    Вызовы: d.total_calls,
    Ошибки: d.error_calls,
  })) ?? [];

  return (
    <Card
      title="История AI-вызовов за 7 дней"
      subtitle="Динамика вызовов и ошибок по дням"
      actions={
        <Button variant="secondary" size="sm" onClick={load} loading={loading}>
          Обновить
        </Button>
      }
    >
      {error ? (
        <div style={{ color: '#b91c1c', fontSize: 13 }}>{error}</div>
      ) : loading ? (
        <div style={{ color: '#94a3b8', fontSize: 13 }}>Загрузка…</div>
      ) : (
        <ResponsiveContainer width="100%" height={220}>
          <LineChart data={chartData} margin={{ top: 8, right: 8, left: 0, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
            <XAxis
              dataKey="date"
              tick={{ fontSize: 11, fill: '#94a3b8' }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              allowDecimals={false}
              tick={{ fontSize: 11, fill: '#94a3b8' }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              contentStyle={{
                background: '#1e293b',
                border: 'none',
                borderRadius: 8,
                color: '#f1f5f9',
                fontSize: 12,
              }}
            />
            <Line
              type="monotone"
              dataKey="Вызовы"
              stroke="#2563eb"
              strokeWidth={2}
              dot={{ r: 3, fill: '#2563eb' }}
              activeDot={{ r: 5 }}
            />
            <Line
              type="monotone"
              dataKey="Ошибки"
              stroke="#dc2626"
              strokeWidth={2}
              dot={{ r: 3, fill: '#dc2626' }}
              activeDot={{ r: 5 }}
            />
          </LineChart>
        </ResponsiveContainer>
      )}
      {!loading && !error && history && (
        <div style={{ display: 'flex', gap: 20, marginTop: 8, justifyContent: 'flex-end' }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: '#64748b' }}>
            <div style={{ width: 12, height: 3, background: '#2563eb', borderRadius: 2 }} />
            Вызовы
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: '#64748b' }}>
            <div style={{ width: 12, height: 3, background: '#dc2626', borderRadius: 2 }} />
            Ошибки
          </div>
        </div>
      )}
    </Card>
  );
}

export default function ComponentsDemo() {
  const [formData, setFormData] = useState({ name: '', category: '', notes: '' });

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    toast.success(`Форма отправлена: ${formData.name}`);
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <div>
        <h1 style={{ fontSize: 22, fontWeight: 700, color: '#1e293b', marginBottom: 4 }}>Компоненты</h1>
        <p style={{ fontSize: 14, color: '#64748b' }}>Демонстрация базовых UI-компонентов</p>
      </div>

      <AIStatusCard />

      <AIHistoryChart />

      <Card title="Кнопки">
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
          <Button variant="primary">Primary</Button>
          <Button variant="secondary">Secondary</Button>
          <Button variant="danger">Danger</Button>
          <Button variant="ghost">Ghost</Button>
          <Button variant="primary" size="sm">Small</Button>
          <Button variant="primary" size="lg">Large</Button>
          <Button variant="primary" loading>Загрузка</Button>
          <Button variant="primary" icon="➕">С иконкой</Button>
          <Button variant="primary" onClick={() => toast.success('Успешно!')} icon="✓">
            Toast успех
          </Button>
          <Button variant="danger" onClick={() => toast.error('Ошибка!')} icon="✗">
            Toast ошибка
          </Button>
        </div>
      </Card>

      <Card title="Таблица">
        <Table columns={TABLE_COLS} data={DEMO_DATA} />
      </Card>

      <Card title="Форма">
        <form onSubmit={handleSubmit} style={{ display: 'flex', flexDirection: 'column', gap: 16, maxWidth: 480 }}>
          <FormField label="Название" required>
            <Input
              placeholder="Введите название"
              value={formData.name}
              onChange={(e) => setFormData((p) => ({ ...p, name: e.target.value }))}
            />
          </FormField>
          <FormField label="Категория">
            <Select
              value={formData.category}
              onChange={(e) => setFormData((p) => ({ ...p, category: e.target.value }))}
            >
              <option value="">Выберите категорию</option>
              <option value="electronics">Электроника</option>
              <option value="accessories">Аксессуары</option>
              <option value="components">Комплектующие</option>
            </Select>
          </FormField>
          <FormField label="Примечания">
            <Textarea
              placeholder="Дополнительная информация…"
              value={formData.notes}
              onChange={(e) => setFormData((p) => ({ ...p, notes: e.target.value }))}
            />
          </FormField>
          <div>
            <Button type="submit" variant="primary">Сохранить</Button>
          </div>
        </form>
      </Card>

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 20 }}>
        <Card title="Линейный график (Recharts)">
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={LINE_DATA} margin={{ top: 5, right: 5, left: 0, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
              <XAxis dataKey="name" tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <YAxis tick={{ fontSize: 11, fill: '#94a3b8' }} axisLine={false} tickLine={false} />
              <Tooltip
                contentStyle={{ background: '#1e293b', border: 'none', borderRadius: 8, color: '#f1f5f9', fontSize: 12 }}
              />
              <Line type="monotone" dataKey="a" stroke="#2563eb" strokeWidth={2} dot={false} name="Серия A" />
              <Line type="monotone" dataKey="b" stroke="#7c3aed" strokeWidth={2} dot={false} name="Серия B" />
            </LineChart>
          </ResponsiveContainer>
        </Card>

        <Card title="Круговая диаграмма (Recharts)">
          <ResponsiveContainer width="100%" height={200}>
            <PieChart>
              <Pie data={PIE_DATA} cx="50%" cy="50%" innerRadius={50} outerRadius={80} paddingAngle={3} dataKey="value">
                {PIE_DATA.map((_, index) => (
                  <Cell key={`cell-${index}`} fill={PIE_COLORS[index % PIE_COLORS.length]} />
                ))}
              </Pie>
              <Tooltip
                contentStyle={{ background: '#1e293b', border: 'none', borderRadius: 8, color: '#f1f5f9', fontSize: 12 }}
              />
            </PieChart>
          </ResponsiveContainer>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, marginTop: 8, justifyContent: 'center' }}>
            {PIE_DATA.map((entry, i) => (
              <div key={entry.name} style={{ display: 'flex', alignItems: 'center', gap: 4, fontSize: 11, color: '#64748b' }}>
                <div style={{ width: 8, height: 8, borderRadius: '50%', background: PIE_COLORS[i] }} />
                {entry.name}
              </div>
            ))}
          </div>
        </Card>
      </div>
    </div>
  );
}
