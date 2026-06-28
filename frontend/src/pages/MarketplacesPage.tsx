import { useCallback, useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import toast from 'react-hot-toast';
import { useAuth } from '../auth/AuthContext';
import { isUserAdminOrEmployee } from '../layouts/navHelpers';
import { useMarketplaceStatusPolling } from '../hooks/useMarketplaceStatusPolling';
import { ZonePageHero } from '../components/ZonePageHero';
import { Button } from '../components/ui/Button';

interface ConfiguredMarketplace {
  marketplace_id: string;
  name: string;
  token_set: boolean;
}

interface PriceSnapshot {
  id: number;
  marketplace: string;
  sku: string;
  name: string;
  brand: string;
  query: string;
  price: string;
  price_original: string | null;
  rating: number | null;
  reviews_count: number | null;
  url: string;
  timestamp: string;
}

interface SyncLog {
  id: number;
  marketplace: string;
  status: string;
  imported_count: number;
  error_count: number;
  message: string;
  created_at: string;
}

interface CheckPricesResult {
  marketplace: string;
  saved: number;
}

const ALL_MARKETPLACE_IDS = [
  'wb', 'ozon', 'yandex_market', 'megamarket', 'aliexpress', 'avito', 'kazan_express',
];


export default function MarketplacesPage() {
  const { user } = useAuth();
  const isEmployee = isUserAdminOrEmployee(user);

  const [tab, setTab] = useState<'status' | 'prices' | 'logs'>('status');
  const [marketplaces, setMarketplaces] = useState<ConfiguredMarketplace[]>([]);
  const polledStatuses = useMarketplaceStatusPolling();
  const marketplaceStatuses = polledStatuses ?? [];
  const [activeMarketplace, setActiveMarketplace] = useState(ALL_MARKETPLACE_IDS[0]);
  const [logsRefreshKey, setLogsRefreshKey] = useState(0);

  useEffect(() => {
    api
      .get<ConfiguredMarketplace[]>('/api/v1/marketplace/configured/')
      .then((r) => {
        setMarketplaces(r.data);
        const first = r.data.find((m) => m.token_set);
        if (first) setActiveMarketplace(first.marketplace_id);
      })
      .catch(() => toast.error('Не удалось загрузить список маркетплейсов.'));
  }, []);

  const handleImportDone = useCallback(() => {
    setLogsRefreshKey((k) => k + 1);
  }, []);

  if (!isEmployee) {
    return (
      <div style={{ padding: 32 }}>
        <h2>Хаб маркетплейсов</h2>
        <p style={{ color: '#94a3b8' }}>Доступно только сотрудникам и администраторам.</p>
      </div>
    );
  }

  const activeInfo = marketplaces.find((m) => m.marketplace_id === activeMarketplace);

  return (
    <div style={{ padding: 24, display: 'flex', flexDirection: 'column', gap: 0 }}>
      <ZonePageHero
        zone="ops"
        eyebrow="Каналы продаж"
        title="Хаб маркетплейсов"
        subtitle="Статусы интеграций, импорт каталогов и мониторинг цен. Настройка токенов остаётся на backend — здесь операционный контроль."
      >
        <Link to="/dashboard" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Дашборд</Button>
        </Link>
        <Link to="/network" style={{ textDecoration: 'none' }}>
          <Button variant="ghost">Сеть узлов</Button>
        </Link>
      </ZonePageHero>

      {/* Маркетплейс-табы */}
      <div style={{ display: 'flex', gap: 0, borderBottom: '1px solid #e2e8f0', marginBottom: 20, overflowX: 'auto' }}>
        {marketplaces.map((mp) => {
          const st = marketplaceStatuses.find((s) => s.marketplace_id === mp.marketplace_id);
          const dotColor = st
            ? !st.configured
              ? '#94a3b8'
              : st.reachable === false
                ? '#f59e0b'
                : '#22c55e'
            : mp.token_set
              ? '#22c55e'
              : '#94a3b8';
          return (
            <button
              key={mp.marketplace_id}
              onClick={() => setActiveMarketplace(mp.marketplace_id)}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: 6,
                padding: '8px 16px',
                border: 'none',
                borderBottom: activeMarketplace === mp.marketplace_id ? '2px solid #2563eb' : '2px solid transparent',
                background: 'none',
                cursor: 'pointer',
                fontSize: 13,
                fontWeight: activeMarketplace === mp.marketplace_id ? 700 : 400,
                color: activeMarketplace === mp.marketplace_id ? '#2563eb' : '#64748b',
                whiteSpace: 'nowrap',
              }}
            >
              <span
                style={{
                  width: 8,
                  height: 8,
                  borderRadius: '50%',
                  background: dotColor,
                  display: 'inline-block',
                  flexShrink: 0,
                }}
              />
              {mp.name}
            </button>
          );
        })}
      </div>

      {/* Предупреждение о незаполненном токене */}
      {activeInfo && !activeInfo.token_set && (
        <div style={{
          background: '#fefce8',
          border: '1px solid #fde047',
          borderRadius: 8,
          padding: '10px 14px',
          marginBottom: 16,
          fontSize: 13,
          color: '#713f12',
        }}>
          Маркетплейс <strong>{activeInfo.name}</strong> не настроен.
          {(() => {
            const hint = marketplaceStatuses.find(
              (s) => s.marketplace_id === activeInfo.marketplace_id
            )?.env_hint;
            return hint ? (
              <>
                {' '}Заполните переменную окружения{' '}
                <code style={{ background: '#fef08a', padding: '1px 4px', borderRadius: 3 }}>
                  {hint}
                </code>{' '}
                в Replit Secrets, затем перезапустите приложение.
              </>
            ) : (
              <> Заполните нужные переменные окружения в Replit Secrets, затем перезапустите приложение.</>
            );
          })()}
        </div>
      )}

      {/* Секция-табы */}
      <div style={{ display: 'flex', gap: 8, marginBottom: 16 }}>
        {(['status', 'prices', 'logs'] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            style={{
              padding: '6px 14px',
              borderRadius: 6,
              border: '1px solid',
              borderColor: tab === t ? '#2563eb' : '#e2e8f0',
              background: tab === t ? '#eff6ff' : '#fff',
              color: tab === t ? '#1d4ed8' : '#64748b',
              fontSize: 13,
              cursor: 'pointer',
            }}
          >
            {t === 'status' ? 'Статус' : t === 'prices' ? 'Цены' : 'Логи импорта'}
          </button>
        ))}
      </div>

      {tab === 'status' && (
        <ImportSection
          marketplace={activeMarketplace}
          tokenSet={activeInfo?.token_set ?? false}
          onImportDone={handleImportDone}
        />
      )}
      {tab === 'prices' && (
        <PriceCheckSection
          defaultMarketplace={activeMarketplace}
          marketplaces={marketplaces}
        />
      )}
      {tab === 'logs' && (
        <SyncLogsSection marketplace={activeMarketplace} refreshKey={logsRefreshKey} />
      )}
    </div>
  );
}

function ImportSection({
  marketplace,
  tokenSet,
  onImportDone,
}: {
  marketplace: string;
  tokenSet: boolean;
  onImportDone?: () => void;
}) {
  const [busy, setBusy] = useState(false);
  const [lastLog, setLastLog] = useState<SyncLog | null>(null);

  const runImport = async () => {
    setBusy(true);
    try {
      const r = await api.post<SyncLog>('/api/v1/marketplace/import/', { marketplace, limit: 100 });
      setLastLog(r.data);
      if (r.data.status === 'success') {
        toast.success(`Импортировано ${r.data.imported_count} товаров.`);
      } else if (r.data.status === 'partial') {
        toast(`Частично: ${r.data.imported_count} имп., ${r.data.error_count} ошибок.`);
      } else {
        toast.error(`Ошибка: ${r.data.message}`);
      }
      onImportDone?.();
    } catch {
      toast.error('Ошибка импорта.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section style={card}>
      <h3 style={{ marginTop: 0 }}>Импорт товаров</h3>
      <p style={{ color: '#64748b', fontSize: 13 }}>
        Запустить импорт каталога продавца из <strong>{marketplace}</strong> в базу данных платформы.
        {!tokenSet && ' (Требуется токен — см. предупреждение выше.)'}
      </p>
      <button
        onClick={runImport}
        disabled={busy || !tokenSet}
        style={{
          ...btnPrimary,
          opacity: !tokenSet ? 0.5 : 1,
          cursor: !tokenSet ? 'not-allowed' : 'pointer',
        }}
      >
        {busy ? 'Импорт…' : 'Запустить импорт'}
      </button>
      {lastLog && (
        <div style={{ marginTop: 12, fontSize: 13, color: '#374151' }}>
          Статус: <strong style={{ color: lastLog.status === 'success' ? '#166534' : lastLog.status === 'failed' ? '#991b1b' : '#92400e' }}>{lastLog.status}</strong>
          {' · '}Импортировано: <strong>{lastLog.imported_count}</strong>
          {' · '}Ошибок: <strong>{lastLog.error_count}</strong>
          {lastLog.message && <> · <span style={{ color: '#64748b' }}>{lastLog.message}</span></>}
        </div>
      )}
    </section>
  );
}

function PriceCheckSection({
  defaultMarketplace,
  marketplaces,
}: {
  defaultMarketplace: string;
  marketplaces: ConfiguredMarketplace[];
}) {
  const [marketplace, setMarketplace] = useState(defaultMarketplace);
  const [query, setQuery] = useState('');
  const [limit, setLimit] = useState(10);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<CheckPricesResult | null>(null);
  const [snaps, setSnaps] = useState<PriceSnapshot[]>([]);

  useEffect(() => {
    api
      .get<{ results: PriceSnapshot[] }>(
        `/api/v1/marketplace/price-snapshots/?marketplace=${marketplace}&page_size=10`,
      )
      .then((r) => setSnaps(r.data.results ?? []))
      .catch(() => {});
  }, [marketplace]);

  const run = async () => {
    if (!query.trim()) {
      toast.error('Введите поисковый запрос.');
      return;
    }
    setBusy(true);
    setResult(null);
    setSnaps([]);
    try {
      const r = await api.post<CheckPricesResult>('/api/v1/marketplace/check-prices/', {
        marketplace,
        query: query.trim(),
        limit,
      });
      setResult(r.data);
      toast.success(`Сохранено ${r.data.saved} снимков цен.`);

      if (r.data.saved > 0) {
        const snapsR = await api.get<{ results: PriceSnapshot[] }>(
          `/api/v1/marketplace/price-snapshots/?marketplace=${marketplace}&query=${encodeURIComponent(query.trim())}&page_size=${limit}`,
        );
        setSnaps(snapsR.data.results ?? []);
      }
    } catch {
      toast.error('Ошибка при мониторинге цен.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <section style={card}>
      <h3 style={{ marginTop: 0 }}>Мониторинг цен</h3>
      <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 12 }}>
        <select value={marketplace} onChange={(e) => setMarketplace(e.target.value)} style={inputStyle}>
          {marketplaces.map((m) => (
            <option key={m.marketplace_id} value={m.marketplace_id}>
              {m.name}
            </option>
          ))}
        </select>
        <input
          type="text"
          placeholder="Поисковый запрос, напр. iPhone 15"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          style={{ ...inputStyle, flex: 1, minWidth: 200 }}
          onKeyDown={(e) => e.key === 'Enter' && run()}
        />
        <input
          type="number"
          min={1}
          max={100}
          value={limit}
          onChange={(e) => setLimit(Number(e.target.value))}
          style={{ ...inputStyle, width: 70 }}
        />
        <button onClick={run} disabled={busy} style={btnPrimary}>
          {busy ? 'Поиск…' : 'Искать'}
        </button>
      </div>
      {result && (
        <p style={{ fontSize: 13, color: '#166534' }}>
          Сохранено снимков: <strong>{result.saved}</strong>
        </p>
      )}
      {snaps.length > 0 && (
        <div style={{ overflowX: 'auto' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
            <thead>
              <tr style={{ background: '#f1f5f9' }}>
                <th style={th}>SKU</th>
                <th style={th}>Название</th>
                <th style={th}>Бренд</th>
                <th style={th}>Цена, ₽</th>
                <th style={th}>Без скидки</th>
                <th style={th}>Рейтинг</th>
                <th style={th}>Отзывов</th>
              </tr>
            </thead>
            <tbody>
              {snaps.map((r) => (
                <tr key={r.id}>
                  <td style={td}>
                    {r.url ? (
                      <a href={r.url} target="_blank" rel="noopener noreferrer">
                        {r.sku}
                      </a>
                    ) : (
                      r.sku
                    )}
                  </td>
                  <td style={td}>{r.name}</td>
                  <td style={td}>{r.brand || '—'}</td>
                  <td style={td}>{Number(r.price).toLocaleString('ru-RU')}</td>
                  <td style={td}>
                    {r.price_original ? Number(r.price_original).toLocaleString('ru-RU') : '—'}
                  </td>
                  <td style={td}>{r.rating ?? '—'}</td>
                  <td style={td}>{r.reviews_count ?? '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function SyncLogsSection({
  marketplace,
  refreshKey = 0,
}: {
  marketplace: string;
  refreshKey?: number;
}) {
  const [logs, setLogs] = useState<SyncLog[]>([]);
  const [loading, setLoading] = useState(false);

  const fetchLogs = useCallback(() => {
    setLoading(true);
    api
      .get<{ results: SyncLog[] }>(`/api/v1/marketplace/sync-logs/?marketplace=${marketplace}&page_size=20`)
      .then((r) => setLogs(r.data.results ?? []))
      .catch(() => {})
      .finally(() => setLoading(false));
  }, [marketplace]);

  useEffect(() => {
    fetchLogs();
  }, [fetchLogs, refreshKey]);

  const totalImported = logs.reduce((s, l) => s + l.imported_count, 0);
  const totalErrors = logs.reduce((s, l) => s + l.error_count, 0);

  return (
    <section style={card}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 12 }}>
        <h3 style={{ margin: 0 }}>Логи импорта — {marketplace}</h3>
        <button
          onClick={fetchLogs}
          disabled={loading}
          style={{ ...btnPrimary, padding: '4px 12px', fontSize: 12 }}
        >
          {loading ? '…' : 'Обновить'}
        </button>
      </div>

      {logs.length > 0 && (
        <div style={{ fontSize: 12, color: '#64748b', marginBottom: 10 }}>
          Итого по {logs.length} запускам: импортировано{' '}
          <strong style={{ color: '#166534' }}>{totalImported}</strong>, ошибок{' '}
          <strong style={{ color: totalErrors > 0 ? '#991b1b' : '#166534' }}>{totalErrors}</strong>
        </div>
      )}

      {logs.length === 0 ? (
        <p style={{ color: '#94a3b8', fontSize: 13 }}>Синхронизаций ещё не было.</p>
      ) : (
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <thead>
            <tr style={{ background: '#f1f5f9' }}>
              <th style={th}>Статус</th>
              <th style={th}>Импорт.</th>
              <th style={th}>Ошибок</th>
              <th style={th}>Сообщение</th>
              <th style={th}>Дата</th>
            </tr>
          </thead>
          <tbody>
            {logs.map((l) => (
              <tr key={l.id}>
                <td
                  style={{
                    ...td,
                    color:
                      l.status === 'success'
                        ? '#166534'
                        : l.status === 'failed'
                          ? '#991b1b'
                          : '#92400e',
                    fontWeight: 600,
                  }}
                >
                  {l.status}
                </td>
                <td style={td}>{l.imported_count}</td>
                <td style={td}>{l.error_count}</td>
                <td style={{ ...td, color: '#64748b' }}>{l.message || '—'}</td>
                <td style={td}>{new Date(l.created_at).toLocaleString('ru-RU')}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}

const card: React.CSSProperties = {
  background: '#fff',
  border: '1px solid #e2e8f0',
  borderRadius: 12,
  padding: 18,
};

const inputStyle: React.CSSProperties = {
  border: '1px solid #cbd5e1',
  borderRadius: 6,
  padding: '8px 10px',
  fontSize: 13,
};

const btnPrimary: React.CSSProperties = {
  background: '#2563eb',
  color: '#fff',
  border: 'none',
  borderRadius: 6,
  padding: '8px 16px',
  fontSize: 13,
  cursor: 'pointer',
};

const th: React.CSSProperties = {
  textAlign: 'left',
  padding: '6px 8px',
  fontSize: 12,
  color: '#475569',
  borderBottom: '1px solid #e2e8f0',
};

const td: React.CSSProperties = {
  padding: '6px 8px',
  fontSize: 13,
  borderBottom: '1px solid #f1f5f9',
};
