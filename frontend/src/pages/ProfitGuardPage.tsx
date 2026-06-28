import { useEffect, useState } from 'react';
import type { CSSProperties } from 'react';
import api from '../api/client';
import ProductFrontPage from './ProductFrontPage';
import { getProductFront } from './productFrontData';
import { useProductDocumentImport } from './useProductDocumentImport';

type ProfitCase = {
  id: string;
  title: string;
  channel: string;
  store: string;
  category: string;
  period: string;
  revenue: number;
  expectedMargin: number;
  actualMargin: number;
  leakAmount: number;
  confidence: number;
  reason: string;
  status: string;
  action: string;
  actionPack: string[];
  tone: string;
  priority: string;
  marginGap: number;
};

type ProfitSummary = {
  totalLeak: number;
  avgMarginGap: number;
  decisionTitle: string;
  decisionText: string;
  decisionTone: string;
  promo: number;
  explain: number;
  returns: number;
  monitor: number;
  promoNames: string;
  explainNames: string;
  returnsNames: string;
  monitorNames: string;
};

type ProfitPayload = {
  cases: ProfitCase[];
  summary: ProfitSummary;
};

function formatRub(value: number) {
  return `${new Intl.NumberFormat('ru-RU').format(Math.max(0, Math.round(value)))} ₽`;
}

export default function ProfitGuardPage() {
  const [payload, setPayload] = useState<ProfitPayload | null>(null);
  const [activeId, setActiveId] = useState('');
  const documentImport = useProductDocumentImport('profitguard', getProductFront('profitguard'), () => {
    setActiveId(payload?.cases[0]?.id ?? '');
  });

  useEffect(() => {
    api.get<ProfitPayload>('/api/v1/ai/mvp/profitguard/').then((res) => {
      setPayload(res.data);
      setActiveId(res.data.cases[0]?.id ?? '');
    });
  }, []);

  const effectivePayload = (documentImport.detailsPayload as ProfitPayload | null) ?? payload;

  useEffect(() => {
    if (!documentImport.isDocumentImported || !effectivePayload?.cases.length) return;
    setActiveId(effectivePayload.cases[0]?.id ?? '');
  }, [documentImport.isDocumentImported, effectivePayload]);

  if (!effectivePayload || effectivePayload.cases.length === 0) {
    return <ProductFrontPage product={documentImport.product} documentImport={documentImport} />;
  }

  const activeCase = effectivePayload.cases.find((item) => item.id === activeId) ?? effectivePayload.cases[0];
  const summary = effectivePayload.summary;

  return (
    <>
      <ProductFrontPage product={documentImport.product} documentImport={documentImport} />

      <section style={styles.periodPanel}>
        <div className="profitguard-document-header" style={styles.periodHeader}>
          <div>
            <div style={styles.eyebrow}>Проверка периода</div>
            <h2 style={styles.title}>Маржа и утечки прибыли: 90 дней</h2>
            <p style={styles.text}>
              В MVP ProfitGuard анализирует небольшой набор кейсов: промо, ручные скидки, возвраты и лояльность.
              Каждый кейс получает причину, сумму риска и действие для ответственного сотрудника.
            </p>
            <div style={styles.sourceBox}>
              <span style={styles.label}>Источник данных</span>
              <strong>Демо-выгрузка продаж и операций за 90 дней</strong>
              <span>Продажи, себестоимость, промо-правила, ручные скидки, возвраты и операции лояльности.</span>
              <span>В MVP данные уже подготовлены на экране; импорт из POS/ERP/CRM и сверка сырых документов относятся к следующему слою.</span>
            </div>
          </div>
          <div className="profitguard-document-summary" style={styles.summaryGrid}>
            <div style={styles.summaryMetric}>
              <strong>{formatRub(summary.totalLeak)}</strong>
              <span>Потеря прибыли</span>
            </div>
            <div style={styles.summaryMetric}>
              <strong>{effectivePayload.cases.length}</strong>
              <span>Кейсов найдено</span>
            </div>
            <div style={styles.summaryMetric}>
              <strong>{summary.avgMarginGap.toFixed(1)} п.п.</strong>
              <span>Средний разрыв маржи</span>
            </div>
            <div style={styles.summaryMetric}>
              <strong>{summary.promo + summary.explain + summary.returns}</strong>
              <span>Требуют действия</span>
            </div>
          </div>
        </div>

        <div style={{ ...styles.documentDecision, borderColor: summary.decisionTone }}>
          <span style={styles.label}>Решение по периоду</span>
          <strong style={{ color: summary.decisionTone }}>{summary.decisionTitle}</strong>
          <span>{summary.decisionText}</span>
          <div className="profitguard-decision-grid" style={styles.decisionGrid}>
            <div style={styles.decisionGroup}>
              <strong>Изменить промо: {summary.promo}</strong>
              <span>{summary.promoNames}</span>
            </div>
            <div style={styles.decisionGroup}>
              <strong>Запросить объяснение: {summary.explain}</strong>
              <span>{summary.explainNames}</span>
            </div>
            <div style={styles.decisionGroup}>
              <strong>Проверить возвраты: {summary.returns}</strong>
              <span>{summary.returnsNames}</span>
            </div>
            <div style={styles.decisionGroup}>
              <strong>Наблюдать: {summary.monitor}</strong>
              <span>{summary.monitorNames}</span>
            </div>
          </div>
        </div>

        <div style={styles.tableWrap}>
          <div className="profitguard-table" style={styles.tableHeader}>
            <span>Кейс</span>
            <span>Канал</span>
            <span>Ожид. маржа</span>
            <span>Факт. маржа</span>
            <span>Потеря</span>
            <span>Уверенность</span>
            <span>Рекомендация</span>
          </div>
          {effectivePayload.cases.map((item) => {
            const tone = item.tone;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setActiveId(item.id)}
                className="profitguard-table"
                style={{
                  ...styles.tableRow,
                  ...(activeId === item.id ? styles.tableRowActive : {}),
                }}
              >
                <span style={styles.tableTitle}>{item.title}</span>
                <span>{item.channel}</span>
                <span>{item.expectedMargin}%</span>
                <span>{item.actualMargin}%</span>
                <span>{formatRub(item.leakAmount)}</span>
                <span>{item.confidence}%</span>
                <span style={{ ...styles.rowStatus, color: tone, borderColor: tone }}>{item.status}</span>
              </button>
            );
          })}
        </div>
      </section>

      <section className="profitguard-layer2-grid" style={styles.layer}>
        <div style={styles.panel}>
          <div style={styles.eyebrow}>Детальная проверка кейса</div>
          <h2 style={styles.title}>{activeCase.title}</h2>
          <p style={styles.text}>{activeCase.reason}</p>

          <div className="profitguard-score-grid" style={styles.scoreGrid}>
            <div style={styles.scoreBox}>
              <strong style={{ color: activeCase.tone }}>{formatRub(activeCase.leakAmount)}</strong>
              <span>Потеря прибыли</span>
            </div>
            <div style={styles.scoreBox}>
              <strong>{activeCase.expectedMargin}%</strong>
              <span>Целевая маржа</span>
            </div>
            <div style={styles.scoreBox}>
              <strong>{activeCase.actualMargin}%</strong>
              <span>Фактическая маржа</span>
            </div>
            <div style={styles.scoreBox}>
              <strong>{activeCase.confidence}%</strong>
              <span>Уверенность</span>
            </div>
          </div>

          <div style={styles.explainBox}>
            <span style={styles.label}>Почему это утечка</span>
            <strong>Маржа ниже целевой на {activeCase.marginGap} п.п.</strong>
            <span>{activeCase.reason}</span>
          </div>

          <div style={styles.contextGrid}>
            <div style={styles.contextBox}>
              <span style={styles.label}>Контекст</span>
              <strong>{activeCase.store}</strong>
              <span>{activeCase.channel} · {activeCase.category} · {activeCase.period}</span>
            </div>
            <div style={styles.contextBox}>
              <span style={styles.label}>Приоритет</span>
              <strong>{activeCase.priority}</strong>
              <span>Чем выше потеря и уверенность, тем быстрее кейс попадает в Action Pack.</span>
            </div>
          </div>

          <div style={styles.actionBox}>
            <span style={styles.label}>Что сделать с кейсом</span>
            <div style={styles.actionList}>
              {activeCase.actionPack.map((item) => (
                <span key={item} style={styles.actionItem}>{item}</span>
              ))}
            </div>
          </div>
        </div>

        <div style={styles.resultPanel}>
          <div style={styles.resultHeader}>
            <div>
              <div style={styles.eyebrow}>Результат ProfitGuard</div>
              <h2 style={styles.title}>Сводка действий по периоду</h2>
            </div>
            <span style={{ ...styles.status, color: summary.decisionTone, borderColor: summary.decisionTone }}>
              {summary.decisionTitle}
            </span>
          </div>

          <div className="profitguard-score-grid" style={styles.scoreGrid}>
            <div style={styles.scoreBox}>
              <strong style={{ color: summary.decisionTone }}>{formatRub(summary.totalLeak)}</strong>
              <span>Общая потеря</span>
            </div>
            <div style={styles.scoreBox}>
              <strong>{summary.promo}</strong>
              <span>Промо изменить</span>
            </div>
            <div style={styles.scoreBox}>
              <strong>{summary.explain + summary.returns}</strong>
              <span>Проверить операции</span>
            </div>
            <div style={styles.scoreBox}>
              <strong>{summary.monitor}</strong>
              <span>Оставить в мониторинге</span>
            </div>
          </div>

          <div style={styles.summaryBox}>
            <strong>{summary.decisionTitle}</strong>
            <span>{summary.decisionText}</span>
          </div>

          <div style={styles.resultRows}>
            {effectivePayload.cases.map((item) => {
              const tone = item.tone;
              return (
                <div key={item.id} style={{ ...styles.resultRow, borderColor: tone }}>
                  <div style={styles.resultRowHead}>
                    <strong>{item.title}</strong>
                    <span style={{ ...styles.rowStatus, color: tone, borderColor: tone }}>{item.status}</span>
                  </div>
                  <span>{item.store} · {item.category} · потеря {formatRub(item.leakAmount)}</span>
                  <span>{item.reason}</span>
                  <strong style={{ color: tone }}>{item.action}</strong>
                </div>
              );
            })}
          </div>

          <span style={styles.footerNote}>
            Демо MVP: Action Pack уже показан как внутренняя сводка по периоду. Отправка в мессенджер, создание задач и другие внешние действия не выполняются.
          </span>
        </div>
      </section>
    </>
  );
}

const styles: Record<string, CSSProperties> = {
  periodPanel: {
    background: '#fff',
    border: '1px solid #cbd4e3',
    borderRadius: 8,
    padding: 20,
    marginTop: 18,
  },
  periodHeader: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1fr) minmax(420px, 0.8fr)',
    gap: 16,
    alignItems: 'start',
  },
  summaryGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
    gap: 8,
  },
  summaryMetric: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 12,
    display: 'grid',
    gap: 3,
    minHeight: 68,
    color: '#64748b',
  },
  documentDecision: {
    marginTop: 16,
    border: '1px solid',
    borderRadius: 8,
    background: '#fff',
    padding: 14,
    display: 'grid',
    gap: 6,
    color: '#475569',
    lineHeight: 1.5,
  },
  decisionGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
    gap: 8,
    marginTop: 4,
  },
  decisionGroup: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#f8fafc',
    padding: 10,
    display: 'grid',
    gap: 4,
    color: '#64748b',
    fontSize: 12,
    lineHeight: 1.4,
  },
  tableWrap: {
    marginTop: 16,
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    overflow: 'hidden',
  },
  tableHeader: {
    display: 'grid',
    gridTemplateColumns: 'minmax(240px, 1.35fr) minmax(110px, 0.65fr) repeat(4, minmax(92px, 0.55fr)) minmax(160px, 0.8fr)',
    gap: 10,
    alignItems: 'center',
    background: '#f8fafc',
    color: '#64748b',
    fontSize: 12,
    fontWeight: 850,
    padding: '10px 12px',
  },
  tableRow: {
    width: '100%',
    display: 'grid',
    gridTemplateColumns: 'minmax(240px, 1.35fr) minmax(110px, 0.65fr) repeat(4, minmax(92px, 0.55fr)) minmax(160px, 0.8fr)',
    gap: 10,
    alignItems: 'center',
    border: 0,
    borderTop: '1px solid #e2e8f0',
    background: '#fff',
    color: '#334155',
    padding: '12px',
    textAlign: 'left',
    fontSize: 13,
  },
  tableRowActive: {
    background: '#f4f6fb',
    boxShadow: 'inset 3px 0 0 #596b8f',
  },
  tableTitle: {
    color: '#0f172a',
    fontWeight: 850,
  },
  rowStatus: {
    minHeight: 28,
    border: '1px solid',
    borderRadius: 999,
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '0 10px',
    fontSize: 12,
    fontWeight: 850,
    background: '#fff',
    whiteSpace: 'nowrap',
  },
  layer: {
    display: 'grid',
    gridTemplateColumns: '1fr',
    gap: 16,
    marginTop: 18,
  },
  panel: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 20,
    display: 'grid',
    gap: 14,
    alignContent: 'start',
  },
  resultPanel: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 20,
    display: 'flex',
    flexDirection: 'column',
    gap: 14,
  },
  resultHeader: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 12,
  },
  eyebrow: {
    color: '#596b8f',
    fontSize: 12,
    fontWeight: 850,
    letterSpacing: '0.08em',
    textTransform: 'uppercase',
    marginBottom: 8,
  },
  title: {
    color: '#0f172a',
    fontSize: 22,
    lineHeight: 1.18,
    margin: 0,
  },
  text: {
    color: '#475569',
    fontSize: 14,
    lineHeight: 1.6,
    margin: '10px 0 0',
    maxWidth: 860,
  },
  sourceBox: {
    marginTop: 14,
    border: '1px solid #cbd4e3',
    borderRadius: 8,
    background: '#f7f8fb',
    padding: 12,
    display: 'grid',
    gap: 5,
    color: '#475569',
    lineHeight: 1.45,
    maxWidth: 860,
  },
  label: {
    color: '#64748b',
    fontSize: 12,
    fontWeight: 750,
  },
  scoreGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
    gap: 10,
  },
  scoreBox: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 12,
    display: 'grid',
    gap: 4,
    minHeight: 74,
  },
  explainBox: {
    border: '1px solid #cbd4e3',
    borderRadius: 8,
    background: '#f7f8fb',
    padding: 14,
    display: 'grid',
    gap: 6,
    color: '#475569',
    lineHeight: 1.5,
  },
  contextGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
    gap: 10,
  },
  contextBox: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#fff',
    padding: 12,
    display: 'grid',
    gap: 5,
    color: '#475569',
    lineHeight: 1.45,
  },
  summaryBox: {
    border: '1px solid #cbd4e3',
    borderRadius: 8,
    background: '#f7f8fb',
    padding: 14,
    display: 'grid',
    gap: 6,
    color: '#475569',
    lineHeight: 1.5,
  },
  actionBox: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 14,
    display: 'grid',
    gap: 8,
  },
  actionList: {
    display: 'grid',
    gap: 8,
  },
  actionItem: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#f8fafc',
    color: '#334155',
    padding: '8px 10px',
    fontSize: 13,
    fontWeight: 700,
  },
  resultRows: {
    display: 'grid',
    gap: 8,
  },
  resultRow: {
    border: '1px solid',
    borderRadius: 8,
    background: '#fff',
    padding: 10,
    display: 'grid',
    gap: 5,
    color: '#475569',
    lineHeight: 1.45,
  },
  resultRowHead: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  status: {
    minHeight: 32,
    border: '1px solid',
    borderRadius: 999,
    display: 'inline-flex',
    alignItems: 'center',
    padding: '0 12px',
    fontSize: 12,
    fontWeight: 850,
    background: '#fff',
    whiteSpace: 'nowrap',
  },
  footerNote: {
    color: '#64748b',
    fontSize: 12,
    lineHeight: 1.45,
  },
};
