import { useState, useEffect, useCallback } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import toast from 'react-hot-toast';
import { ZonePageHero } from '../components/ZonePageHero';
import { Button } from '../components/ui/Button';

interface OrgInfo {
  id: number;
  name: string;
  price_tier: string;
  price_tier_display: string;
}

interface RFQSummary {
  total: number;
  pending: number;
  accepted: number;
  rejected: number;
}

interface RecentRFQ {
  id: number;
  supplier_node: number;
  supplier_node_name: string;
  status: string;
  status_display: string;
  items_count: number;
  created_at: string;
}

interface RecommendedSupplier {
  id: number;
  name: string;
  node_type: string;
  node_type_display: string;
  hierarchy_level: number;
  city: string;
  country: string;
  quantity_available: number;
  explanation: string;
  for_product: string;
  for_rfq_id: number;
}

interface DashboardData {
  organization: OrgInfo;
  rfqs_summary: RFQSummary;
  savings_total: string;
  recent_rfqs: RecentRFQ[];
  recommended_supplier: RecommendedSupplier | null;
}

interface TierHistoryEntry {
  id: number;
  old_tier: string;
  old_tier_display: string;
  new_tier: string;
  new_tier_display: string;
  changed_by: string | null;
  changed_at: string;
  reason: string | null;
}

const TIER_COLORS: Record<string, { bg: string; color: string; border: string }> = {
  RETAIL: { bg: '#f8fafc', color: '#64748b', border: '#e2e8f0' },
  BRONZE: { bg: '#fff7ed', color: '#c2410c', border: '#fed7aa' },
  SILVER: { bg: '#f1f5f9', color: '#475569', border: '#cbd5e1' },
  GOLD: { bg: '#fefce8', color: '#92400e', border: '#fde68a' },
};

const STATUS_STYLES: Record<string, React.CSSProperties> = {
  SUBMITTED: { color: '#d97706', background: '#fffbeb', border: '1px solid #fde68a' },
  ACCEPTED: { color: '#16a34a', background: '#f0fdf4', border: '1px solid #bbf7d0' },
  REJECTED: { color: '#dc2626', background: '#fef2f2', border: '1px solid #fecaca' },
  DRAFT: { color: '#6366f1', background: '#eef2ff', border: '1px solid #c7d2fe' },
  CANCELLED: { color: '#94a3b8', background: '#f8fafc', border: '1px solid #e2e8f0' },
};

const TIER_ICON: Record<string, string> = {
  GOLD: '🏆',
  SILVER: '🥈',
  BRONZE: '🥉',
  RETAIL: '🛍️',
};

const B2B_MISSION_STEPS = [
  {
    label: 'Demand',
    title: 'Спрос из Shop',
    text: 'Wishlist, корзины и покупки показывают, что стоит закупать.',
  },
  {
    label: 'Source',
    title: 'Поставщики',
    text: 'B2B-каталог помогает сравнить наличие, цену и цепочку поставки.',
  },
  {
    label: 'RFQ',
    title: 'Заявка',
    text: 'Закупочная потребность превращается в управляемую RFQ.',
  },
  {
    label: 'Ops',
    title: 'Исполнение',
    text: 'Операции контролируют заказ, склад, возвраты и повторный цикл.',
  },
];

export default function B2BDashboardPage() {
  const [data, setData] = useState<DashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [tierHistory, setTierHistory] = useState<TierHistoryEntry[]>([]);
  const [tierHistoryLoading, setTierHistoryLoading] = useState(false);

  const [onboardingPrompt, setOnboardingPrompt] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get('/api/v1/b2b/dashboard/');
      setData(res.data);
      setOnboardingPrompt(null);
    } catch (err) {
      const errAny = err as { response?: { status?: number; data?: { code?: string; next_steps?: string } } };
      const httpStatus = errAny?.response?.status;
      if (httpStatus === 403) {
        const responseData = errAny?.response?.data;
        if (responseData?.code === 'no_organization' && responseData?.next_steps) {
          setOnboardingPrompt(responseData.next_steps);
        }
        // Иначе это не B2B-пользователь: тихо показываем «Нет данных».
      } else {
        toast.error('Ошибка загрузки дашборда');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  const loadTierHistory = useCallback(async () => {
    setTierHistoryLoading(true);
    try {
      const res = await api.get('/api/v1/b2b/me/tier-history/');
      setTierHistory(res.data.results ?? []);
    } catch {
      // История недоступна — не показываем ошибку, просто скрываем панель
    } finally {
      setTierHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
    loadTierHistory();
  }, [load, loadTierHistory]);

  if (loading) {
    return <div style={styles.empty}>Загрузка дашборда...</div>;
  }

  if (!data) {
    if (onboardingPrompt) {
      return (
        <div style={styles.onboardingBox}>
          <div style={{ fontSize: 48, marginBottom: 16 }}>🏢</div>
          <div style={{ fontWeight: 700, color: '#1e293b', fontSize: 18, marginBottom: 8 }}>
            Организация не привязана
          </div>
          <div style={{ fontSize: 14, color: '#475569', marginBottom: 20, maxWidth: 400, lineHeight: 1.6 }}>
            {onboardingPrompt}
          </div>
          <div style={styles.onboardingHint}>
            <span style={{ fontSize: 13, color: '#0369a1' }}>
              После привязки к организации обновите страницу — дашборд станет доступен.
            </span>
          </div>
        </div>
      );
    }
    return (
      <div style={styles.emptyBox}>
        <div style={{ fontSize: 40, marginBottom: 12 }}>🏢</div>
        <div style={{ fontWeight: 600, color: '#334155', marginBottom: 6 }}>Нет данных</div>
        <div style={{ fontSize: 13, color: '#64748b', marginBottom: 16 }}>
          B2B-дашборд доступен для пользователей с оптовой организацией. Пока нет привязки — откройте каталог или свяжитесь с администратором.
        </div>
        <Link to="/b2b/catalog" style={{ textDecoration: 'none' }}>
          <Button variant="primary">Каталог поставщиков</Button>
        </Link>
      </div>
    );
  }

  const tier = data.organization.price_tier;
  const tierStyle = TIER_COLORS[tier] || TIER_COLORS.RETAIL;
  const savings = parseFloat(data.savings_total);

  return (
    <div style={styles.root}>
      <ZonePageHero
        zone="b2b"
        eyebrow="Корпоративный портал"
        title="B2B-кабинет"
        subtitle={`Организация «${data.organization.name}». Закупки, заявки и экономия по тиру — в одном окне для закупщиков и руководителей.`}
      >
        <Link to="/b2b/catalog" style={{ textDecoration: 'none' }}>
          <Button variant="primary">Каталог</Button>
        </Link>
        <Link to="/b2b/rfq" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">RFQ</Button>
        </Link>
        <Link to="/b2b/employees" style={{ textDecoration: 'none' }}>
          <Button variant="ghost">Команда</Button>
        </Link>
      </ZonePageHero>
      <div style={{ ...styles.header, alignItems: 'center' }}>
        <p style={{ ...styles.subtitle, margin: 0, fontWeight: 600, color: '#1e293b' }}>{data.organization.name}</p>
        <div style={{ display: 'flex', gap: 10 }}>
          <Link to="/b2b/catalog" style={styles.catalogLink}>📦 Каталог</Link>
          <Link to="/b2b/rfq" style={styles.rfqLink}>📋 Заявки</Link>
        </div>
      </div>

      <div className="b2b-mission-strip" style={styles.missionStrip} aria-label="B2B procurement workflow">
        {B2B_MISSION_STEPS.map((step, index) => (
          <div key={step.label} style={styles.missionStep}>
            <div style={styles.missionIndex}>{index + 1}</div>
            <div style={styles.missionContent}>
              <div style={styles.missionLabel}>{step.label}</div>
              <div style={styles.missionTitle}>{step.title}</div>
              <div style={styles.missionText}>{step.text}</div>
            </div>
          </div>
        ))}
      </div>

      {/* Price Tier Banner */}
      <div style={{ ...styles.tierBanner, background: tierStyle.bg, border: `1px solid ${tierStyle.border}` }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
          <div style={{ fontSize: 28 }}>
            {TIER_ICON[tier] ?? '🛍️'}
          </div>
          <div>
            <div style={{ fontSize: 15, fontWeight: 700, color: tierStyle.color }}>
              {data.organization.price_tier_display}
            </div>
            <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
              {tier === 'GOLD' && 'Скидка 15% от розничной цены на все товары'}
              {tier === 'SILVER' && 'Скидка 10% от розничной цены на все товары'}
              {tier === 'BRONZE' && 'Скидка 5% от розничной цены на все товары'}
              {tier === 'RETAIL' && 'Розничные цены — обратитесь к менеджеру для получения скидки'}
            </div>
          </div>
        </div>
        {savings > 0 && (
          <div style={styles.savingsBadge}>
            <div style={{ fontSize: 11, color: '#16a34a', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
              Экономия
            </div>
            <div style={{ fontSize: 20, fontWeight: 700, color: '#15803d' }}>
              {savings.toLocaleString('ru-RU')} ₽
            </div>
            <div style={{ fontSize: 11, color: '#64748b' }}>по принятым заявкам</div>
          </div>
        )}
      </div>

      {/* Stats Grid */}
      <div style={styles.statsGrid}>
        <div style={styles.statCard}>
          <div style={{ fontSize: 28, fontWeight: 700, color: '#2563eb' }}>
            {data.rfqs_summary.total}
          </div>
          <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>Всего заявок</div>
        </div>
        <div style={styles.statCard}>
          <div style={{ fontSize: 28, fontWeight: 700, color: '#d97706' }}>
            {data.rfqs_summary.pending}
          </div>
          <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>Ожидают ответа</div>
        </div>
        <div style={styles.statCard}>
          <div style={{ fontSize: 28, fontWeight: 700, color: '#16a34a' }}>
            {data.rfqs_summary.accepted}
          </div>
          <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>Принятых</div>
        </div>
        <div style={styles.statCard}>
          <div style={{ fontSize: 28, fontWeight: 700, color: '#dc2626' }}>
            {data.rfqs_summary.rejected}
          </div>
          <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>Отклонённых</div>
        </div>
      </div>

      {/* Tier Change History */}
      <div style={styles.section}>
        <div style={styles.sectionHeader}>
          <div style={styles.sectionTitle}>📊 История изменений тира</div>
        </div>

        {tierHistoryLoading ? (
          <div style={{ fontSize: 13, color: '#94a3b8', padding: '12px 0' }}>Загрузка истории...</div>
        ) : tierHistory.length === 0 ? (
          <div style={styles.emptyBox}>
            <div style={{ fontSize: 13, color: '#64748b' }}>
              История изменений ценового тира пока пуста
            </div>
          </div>
        ) : (
          <div style={styles.historyList}>
            {tierHistory.map(entry => {
              const oldStyle = TIER_COLORS[entry.old_tier] || TIER_COLORS.RETAIL;
              const newStyle = TIER_COLORS[entry.new_tier] || TIER_COLORS.RETAIL;
              return (
                <div key={entry.id} style={styles.historyRow}>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6, flex: 1 }}>
                    <div style={styles.historyLeft}>
                      <span style={{ ...styles.tierBadge, background: oldStyle.bg, color: oldStyle.color, border: `1px solid ${oldStyle.border}` }}>
                        {TIER_ICON[entry.old_tier] ?? '🛍️'} {entry.old_tier_display}
                      </span>
                      <span style={styles.historyArrow}>→</span>
                      <span style={{ ...styles.tierBadge, background: newStyle.bg, color: newStyle.color, border: `1px solid ${newStyle.border}` }}>
                        {TIER_ICON[entry.new_tier] ?? '🛍️'} {entry.new_tier_display}
                      </span>
                    </div>
                    {entry.reason && (
                      <div style={styles.historyReason}>
                        💬 {entry.reason}
                      </div>
                    )}
                  </div>
                  <div style={styles.historyRight}>
                    {entry.changed_by && (
                      <span style={styles.changedBy}>👤 {entry.changed_by}</span>
                    )}
                    <span style={styles.historyDate}>
                      {new Date(entry.changed_at).toLocaleDateString('ru-RU', {
                        day: '2-digit',
                        month: 'short',
                        year: 'numeric',
                      })}
                    </span>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Recent RFQs */}
      <div style={styles.section}>
        <div style={styles.sectionHeader}>
          <div style={styles.sectionTitle}>Последние заявки</div>
          <Link to="/b2b/rfq" style={styles.seeAllLink}>Все заявки →</Link>
        </div>

        {data.recent_rfqs.length === 0 ? (
          <div style={styles.emptyBox}>
            <div style={{ fontSize: 13, color: '#64748b' }}>
              Нет заявок. <Link to="/b2b/catalog" style={{ color: '#2563eb' }}>Перейти в каталог</Link> для создания первой заявки.
            </div>
          </div>
        ) : (
          <div style={styles.rfqList}>
            {data.recent_rfqs.map(rfq => (
              <div key={rfq.id} style={styles.rfqRow}>
                <div style={styles.rfqLeft}>
                  <span style={styles.rfqId}>RFQ #{rfq.id}</span>
                  <span style={styles.rfqSupplier}>{rfq.supplier_node_name}</span>
                  <span style={styles.rfqItems}>{rfq.items_count} поз.</span>
                </div>
                <div style={styles.rfqRight}>
                  <span style={{ ...styles.statusBadge, ...STATUS_STYLES[rfq.status] }}>
                    {rfq.status_display}
                  </span>
                  <span style={styles.rfqDate}>
                    {new Date(rfq.created_at).toLocaleDateString('ru-RU', { day: '2-digit', month: 'short' })}
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* Recommended Supplier */}
      {data.recommended_supplier && (
        <div style={{ ...styles.section, borderLeft: '4px solid #2563eb' }}>
          <div style={styles.sectionHeader}>
            <div style={styles.sectionTitle}>🎯 Рекомендованный поставщик</div>
            <Link to="/b2b/rfq" style={styles.seeAllLink}>
              RFQ #{data.recommended_supplier.for_rfq_id} →
            </Link>
          </div>
          <div style={{ display: 'flex', gap: 20, alignItems: 'flex-start', flexWrap: 'wrap' }}>
            <div style={{ flex: 1, minWidth: 200 }}>
              <div style={{ fontSize: 16, fontWeight: 700, color: '#1e293b', marginBottom: 4 }}>
                {data.recommended_supplier.name}
              </div>
              <div style={{ fontSize: 12, color: '#6366f1', background: '#eef2ff', borderRadius: 4, padding: '2px 8px', display: 'inline-block', marginBottom: 8 }}>
                {data.recommended_supplier.node_type_display}
              </div>
              <div style={{ fontSize: 13, color: '#475569', marginTop: 4 }}>
                📍 {[data.recommended_supplier.city, data.recommended_supplier.country].filter(Boolean).join(', ') || 'Местонахождение не указано'}
              </div>
            </div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 4, minWidth: 180 }}>
              <div style={{ fontSize: 12, color: '#64748b', fontWeight: 600, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Остаток</div>
              <div style={{ fontSize: 22, fontWeight: 700, color: '#2563eb' }}>
                {data.recommended_supplier.quantity_available} <span style={{ fontSize: 13, color: '#94a3b8', fontWeight: 400 }}>ед.</span>
              </div>
            </div>
            <div style={{ flex: 2, minWidth: 240, background: '#f0f9ff', borderRadius: 8, padding: '12px 16px', border: '1px solid #bae6fd' }}>
              <div style={{ fontSize: 12, color: '#0369a1', fontWeight: 700, marginBottom: 4 }}>Почему этот поставщик?</div>
              <div style={{ fontSize: 13, color: '#0c4a6e' }}>{data.recommended_supplier.explanation}</div>
              <div style={{ fontSize: 12, color: '#64748b', marginTop: 6 }}>
                Товар: <strong>{data.recommended_supplier.for_product}</strong>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Quick Links */}
      <div style={styles.quickLinks}>
        <Link to="/b2b/catalog" style={styles.quickLink}>
          <span style={{ fontSize: 20 }}>📦</span>
          <span>Каталог B2B</span>
        </Link>
        <Link to="/b2b/rfq" style={styles.quickLink}>
          <span style={{ fontSize: 20 }}>📋</span>
          <span>Мои заявки</span>
        </Link>
        <Link to="/b2b/employees" style={styles.quickLink}>
          <span style={{ fontSize: 20 }}>👥</span>
          <span>Сотрудники</span>
        </Link>
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  root: { width: '100%', maxWidth: 'none', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 24 },
  header: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' },
  title: { fontSize: 22, fontWeight: 700, color: '#1e293b', margin: 0 },
  subtitle: { fontSize: 13, color: '#64748b', marginTop: 4 },
  catalogLink: { padding: '8px 14px', background: '#eff6ff', color: '#2563eb', border: '1px solid #bfdbfe', borderRadius: 8, fontSize: 13, textDecoration: 'none', fontWeight: 600 },
  rfqLink: { padding: '8px 14px', background: '#f0fdf4', color: '#16a34a', border: '1px solid #bbf7d0', borderRadius: 8, fontSize: 13, textDecoration: 'none', fontWeight: 600 },
  missionStrip: { display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 10 },
  missionStep: { display: 'flex', gap: 10, minHeight: 112, background: '#fff', border: '1px solid #cbd5e1', borderRadius: 10, padding: 14 },
  missionIndex: { width: 28, height: 28, borderRadius: 7, background: '#0f172a', color: '#fff', display: 'inline-flex', alignItems: 'center', justifyContent: 'center', fontSize: 12, fontWeight: 800, flexShrink: 0 },
  missionContent: { display: 'flex', flexDirection: 'column', gap: 4, minWidth: 0 },
  missionLabel: { color: '#64748b', fontSize: 10, fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.06em' },
  missionTitle: { color: '#0f172a', fontSize: 14, fontWeight: 800 },
  missionText: { color: '#475569', fontSize: 12, lineHeight: 1.45 },
  tierBanner: { borderRadius: 12, padding: '16px 20px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 16 },
  savingsBadge: { background: '#f0fdf4', border: '1px solid #bbf7d0', borderRadius: 10, padding: '12px 20px', textAlign: 'center' },
  statsGrid: { display: 'grid', gridTemplateColumns: 'repeat(4, 1fr)', gap: 16 },
  statCard: { background: '#fff', border: '1px solid #e2e8f0', borderRadius: 10, padding: '20px 24px', boxShadow: '0 1px 3px rgba(0,0,0,0.05)' },
  section: { background: '#fff', border: '1px solid #e2e8f0', borderRadius: 12, padding: '20px' },
  sectionHeader: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 16 },
  sectionTitle: { fontSize: 15, fontWeight: 700, color: '#1e293b' },
  seeAllLink: { fontSize: 13, color: '#2563eb', textDecoration: 'none', fontWeight: 600 },
  historyList: { display: 'flex', flexDirection: 'column', gap: 8 },
  historyRow: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', padding: '10px 12px', background: '#f8fafc', borderRadius: 8, border: '1px solid #f1f5f9', flexWrap: 'wrap', gap: 8 },
  historyLeft: { display: 'flex', alignItems: 'center', gap: 8 },
  historyRight: { display: 'flex', alignItems: 'center', gap: 12 },
  historyReason: { fontSize: 12, color: '#475569', fontStyle: 'italic', paddingLeft: 2 },
  historyArrow: { fontSize: 14, color: '#94a3b8', fontWeight: 700 },
  tierBadge: { fontSize: 11, fontWeight: 600, borderRadius: 6, padding: '3px 8px' },
  changedBy: { fontSize: 12, color: '#475569' },
  historyDate: { fontSize: 12, color: '#94a3b8' },
  rfqList: { display: 'flex', flexDirection: 'column', gap: 8 },
  rfqRow: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '10px 12px', background: '#f8fafc', borderRadius: 8, border: '1px solid #f1f5f9' },
  rfqLeft: { display: 'flex', alignItems: 'center', gap: 12 },
  rfqRight: { display: 'flex', alignItems: 'center', gap: 10 },
  rfqId: { fontSize: 13, fontWeight: 700, color: '#475569', minWidth: 60 },
  rfqSupplier: { fontSize: 13, color: '#1e293b' },
  rfqItems: { fontSize: 12, color: '#94a3b8' },
  rfqDate: { fontSize: 12, color: '#94a3b8' },
  statusBadge: { fontSize: 11, fontWeight: 600, borderRadius: 6, padding: '3px 8px' },
  quickLinks: { display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: 12 },
  quickLink: { display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 8, padding: '20px', background: '#fff', border: '1px solid #e2e8f0', borderRadius: 12, textDecoration: 'none', color: '#334155', fontSize: 13, fontWeight: 600, boxShadow: '0 1px 3px rgba(0,0,0,0.05)' },
  empty: { textAlign: 'center', color: '#94a3b8', padding: '60px 0', fontSize: 15 },
  emptyBox: { textAlign: 'center', padding: '24px', background: '#f8fafc', borderRadius: 8, border: '1px solid #e2e8f0' },
  onboardingBox: { textAlign: 'center', padding: '60px 24px', background: '#f0f9ff', borderRadius: 12, border: '1px solid #bae6fd', maxWidth: 500, margin: '60px auto' },
  onboardingHint: { background: '#e0f2fe', borderRadius: 8, padding: '12px 16px', display: 'inline-block', border: '1px solid #7dd3fc' },
};
