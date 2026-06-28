import { useEffect, useState } from 'react';
import type { CSSProperties } from 'react';
import api from '../api/client';
import ProductFrontPage from './ProductFrontPage';
import { getProductFront } from './productFrontData';
import { useProductDocumentImport } from './useProductDocumentImport';

type PayGuardCase = {
  id: string;
  title: string;
  supplier: string;
  position: string;
  invoicePrice: number;
  baselinePrice: number;
  controlSource: string;
  quantity: number;
  pack: string;
};

type PayGuardDraft = Omit<PayGuardCase, 'id' | 'title'>;

type PayGuardAnalysis = {
  deviation: number;
  overpay: number;
  riskScore: number;
  status: string;
  tone: string;
  summary: string;
  reason: string;
  action: string;
  trigger: string;
  actionPack: string[];
};

type PayGuardRow = {
  item: PayGuardCase;
  analysis: PayGuardAnalysis;
};

type PayGuardSummary = {
  totalOverpay: number;
  riskRows: number;
  readyRows: number;
  decisionTitle: string;
  decisionText: string;
  decisionTone: string;
  payableRows: number;
  holdRows: number;
  approvalRows: number;
  explanationRows: number;
  payableNames: string;
  holdNames: string;
  approvalNames: string;
  explanationNames: string;
};

type PayGuardPayload = {
  cases: PayGuardCase[];
  activeCaseId: string;
  draft: PayGuardDraft;
  rows: PayGuardRow[];
  summary: PayGuardSummary;
};

function formatRub(value: number) {
  return `${new Intl.NumberFormat('ru-RU').format(Math.max(0, Math.round(value)))} ₽`;
}

export default function PayGuardPage() {
  const [payload, setPayload] = useState<PayGuardPayload | null>(null);
  const [activeCaseId, setActiveCaseId] = useState('');
  const [draft, setDraft] = useState<PayGuardDraft | null>(null);
  const documentImport = useProductDocumentImport('payguard', getProductFront('payguard'), () => {
    if (!payload) return;
    setActiveCaseId(payload.activeCaseId);
    setDraft(payload.draft);
  });

  useEffect(() => {
    api.get<PayGuardPayload>('/api/v1/ai/mvp/payguard/').then((res) => {
      setPayload(res.data);
      setActiveCaseId(res.data.activeCaseId);
      setDraft(res.data.draft);
    });
  }, []);

  useEffect(() => {
    if (!draft || !activeCaseId || documentImport.isDocumentImported) return;
    api.post<PayGuardPayload>('/api/v1/ai/mvp/payguard/', { activeCaseId, draft }).then((res) => {
      setPayload(res.data);
    });
  }, [activeCaseId, draft, documentImport.isDocumentImported]);

  const effectivePayload = (documentImport.detailsPayload as PayGuardPayload | null) ?? payload;
  const effectiveDraft = documentImport.isDocumentImported ? effectivePayload?.draft ?? null : draft;

  useEffect(() => {
    if (!documentImport.isDocumentImported || !effectivePayload) return;
    const firstCase = effectivePayload.cases[0];
    setActiveCaseId(effectivePayload.activeCaseId || firstCase?.id || '');
    setDraft(effectivePayload.draft ?? (firstCase ? {
      supplier: firstCase.supplier,
      position: firstCase.position,
      invoicePrice: firstCase.invoicePrice,
      baselinePrice: firstCase.baselinePrice,
      controlSource: firstCase.controlSource,
      quantity: firstCase.quantity,
      pack: firstCase.pack,
    } : null));
  }, [documentImport.isDocumentImported, effectivePayload]);

  if (!effectivePayload || !effectiveDraft) {
    return <ProductFrontPage product={documentImport.product} documentImport={documentImport} />;
  }

  const documentRows = effectivePayload.rows;
  const documentSummary = effectivePayload.summary;

  const selectCase = (item: PayGuardCase) => {
    setActiveCaseId(item.id);
    setDraft({
      supplier: item.supplier,
      position: item.position,
      invoicePrice: item.invoicePrice,
      baselinePrice: item.baselinePrice,
      controlSource: item.controlSource,
      quantity: item.quantity,
      pack: item.pack,
    });
  };

  const updateNumber = (field: 'invoicePrice' | 'baselinePrice' | 'quantity', value: string) => {
    setDraft((current) => ({ ...(current ?? effectiveDraft), [field]: Number(value) || 0 }));
  };

  return (
    <>
          <ProductFrontPage product={documentImport.product} documentImport={documentImport} />

      <section style={styles.documentPanel}>
        <div className="payguard-document-header" style={styles.documentHeader}>
          <div>
            <div style={styles.eyebrow}>Проверка документа</div>
            <h2 style={styles.title}>Счёт поставщика: 4 позиции</h2>
            <p style={styles.text}>
              Документ содержит цену и количество. Контрольную цену PayGuard берет из договора,
              прайса, истории закупок или базы знаний; в MVP источник показан как демо-значение.
            </p>
          </div>
          <div className="payguard-document-summary" style={styles.documentSummary}>
            <div style={styles.summaryMetric}>
              <strong>{formatRub(documentSummary.totalOverpay)}</strong>
              <span>Общая переплата</span>
            </div>
            <div style={styles.summaryMetric}>
              <strong>{documentRows.length}</strong>
              <span>Всего строк</span>
            </div>
            <div style={styles.summaryMetric}>
              <strong>{documentSummary.riskRows}</strong>
              <span>Требуют действия</span>
            </div>
            <div style={styles.summaryMetric}>
              <strong>{documentSummary.readyRows}</strong>
              <span>К оплате</span>
            </div>
          </div>
        </div>

        <div style={{ ...styles.documentDecision, borderColor: documentSummary.decisionTone }}>
          <span style={styles.label}>Решение по документу</span>
          <strong style={{ color: documentSummary.decisionTone }}>{documentSummary.decisionTitle}</strong>
          <span>{documentSummary.decisionText}</span>
          <div className="payguard-document-decision-grid" style={styles.documentDecisionGrid}>
            <div style={styles.decisionGroup}>
              <strong>К оплате: {documentSummary.payableRows}</strong>
              <span>{documentSummary.payableNames}</span>
            </div>
            <div style={styles.decisionGroup}>
              <strong>На удержание: {documentSummary.holdRows}</strong>
              <span>{documentSummary.holdNames}</span>
            </div>
            <div style={styles.decisionGroup}>
              <strong>На согласование: {documentSummary.approvalRows}</strong>
              <span>{documentSummary.approvalNames}</span>
            </div>
            <div style={styles.decisionGroup}>
              <strong>Запросить пояснение: {documentSummary.explanationRows}</strong>
              <span>{documentSummary.explanationNames}</span>
            </div>
          </div>
        </div>

        <div style={styles.tableWrap}>
          <div className="payguard-document-table" style={styles.tableHeader}>
            <span>Позиция</span>
            <span>Цена</span>
            <span>Контрольная цена</span>
            <span>Источник</span>
            <span>Отклонение</span>
            <span>Переплата</span>
            <span>Рекомендация</span>
          </div>
          {documentRows.map(({ item, analysis: rowAnalysis }) => (
            <button
              key={item.id}
              type="button"
              onClick={() => selectCase(item)}
              className="payguard-document-table"
              style={{
                ...styles.tableRow,
                ...(activeCaseId === item.id ? styles.tableRowActive : {}),
              }}
            >
              <span style={styles.tableTitle}>{item.title}</span>
              <span>{formatRub(item.invoicePrice)}</span>
              <span>{formatRub(item.baselinePrice)}</span>
              <span>{item.controlSource}</span>
              <span>{rowAnalysis.deviation.toFixed(1)}%</span>
              <span>{formatRub(rowAnalysis.overpay)}</span>
              <span style={{ ...styles.rowStatus, color: rowAnalysis.tone, borderColor: rowAnalysis.tone }}>
                {rowAnalysis.status}
              </span>
            </button>
          ))}
        </div>
      </section>

      <section className="payguard-layer2-grid" style={styles.layer}>
        <div style={styles.panel}>
          <div style={styles.eyebrow}>Детальная проверка строки</div>
          <h2 style={styles.title}>Позиция закупочного документа</h2>
          <p style={styles.text}>
            Выберите строку выше или измените поля вручную. PayGuard сравнит цену документа с контрольной ценой,
            рассчитает риск и предложит понятную рекомендацию до оплаты.
          </p>

          <div style={styles.caseTabs}>
            {effectivePayload.cases.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => selectCase(item)}
                style={{
                  ...styles.caseTab,
                  ...(activeCaseId === item.id ? styles.caseTabActive : {}),
                }}
              >
                {item.title}
              </button>
            ))}
          </div>

          <div className="payguard-form-grid" style={styles.formGrid}>
            <label style={styles.field}>
              <span style={styles.label}>Поставщик</span>
              <input
                style={styles.input}
                value={effectiveDraft.supplier}
                onChange={(event) => setDraft((current) => ({ ...(current ?? effectiveDraft), supplier: event.target.value }))}
              />
            </label>
            <label style={styles.field}>
              <span style={styles.label}>Позиция</span>
              <input
                style={styles.input}
                value={effectiveDraft.position}
                onChange={(event) => setDraft((current) => ({ ...(current ?? effectiveDraft), position: event.target.value }))}
              />
            </label>
            <label style={styles.field}>
              <span style={styles.label}>Цена в документе</span>
              <input
                type="number"
                min="0"
                style={styles.input}
                value={effectiveDraft.invoicePrice}
                onChange={(event) => updateNumber('invoicePrice', event.target.value)}
              />
            </label>
            <label style={styles.field}>
              <span style={styles.label}>Контрольная цена PayGuard</span>
              <input
                type="number"
                min="0"
                style={styles.input}
                value={effectiveDraft.baselinePrice}
                onChange={(event) => updateNumber('baselinePrice', event.target.value)}
              />
            </label>
            <label style={styles.field}>
              <span style={styles.label}>Источник контрольной цены</span>
              <input
                style={styles.input}
                value={effectiveDraft.controlSource}
                onChange={(event) => setDraft((current) => ({ ...(current ?? effectiveDraft), controlSource: event.target.value }))}
              />
            </label>
            <label style={styles.field}>
              <span style={styles.label}>Количество</span>
              <input
                type="number"
                min="0"
                style={styles.input}
                value={effectiveDraft.quantity}
                onChange={(event) => updateNumber('quantity', event.target.value)}
              />
            </label>
            <label style={styles.field}>
              <span style={styles.label}>Фасовка</span>
              <input
                style={styles.input}
                value={effectiveDraft.pack}
                onChange={(event) => setDraft((current) => ({ ...(current ?? effectiveDraft), pack: event.target.value }))}
              />
            </label>
          </div>

          <div style={styles.formFooter}>
            <span style={styles.footerNote}>
              Демо MVP: расчет обновляется автоматически по введенным данным. Внешние действия и отправка статуса не выполняются.
            </span>
          </div>
        </div>

        <div style={styles.resultPanel}>
          <div style={styles.resultHeader}>
            <div>
              <div style={styles.eyebrow}>Результат PayGuard</div>
              <h2 style={styles.title}>Сводка рекомендаций по счету</h2>
            </div>
            <span style={{ ...styles.status, color: documentSummary.decisionTone, borderColor: documentSummary.decisionTone }}>
              {documentSummary.decisionTitle}
            </span>
          </div>

          <div className="payguard-score-row" style={styles.scoreRow}>
            <div style={styles.scoreBox}>
              <strong style={{ color: documentSummary.decisionTone }}>{formatRub(documentSummary.totalOverpay)}</strong>
              <span>Общая переплата</span>
            </div>
            <div style={styles.scoreBox}>
              <strong>{documentSummary.riskRows}</strong>
              <span>Строк требуют действия</span>
            </div>
            <div style={styles.scoreBox}>
              <strong>{documentSummary.readyRows}</strong>
              <span>Строк можно оплатить</span>
            </div>
          </div>

          <div style={styles.summaryBox}>
            <strong>{documentSummary.decisionTitle}</strong>
            <span>{documentSummary.decisionText}</span>
          </div>

          <div style={styles.documentResultMetrics}>
            <span><strong>{documentSummary.holdRows}</strong> на удержание</span>
            <span><strong>{documentSummary.approvalRows}</strong> на согласование</span>
            <span><strong>{documentSummary.explanationRows}</strong> запросить пояснение</span>
            <span><strong>{documentSummary.payableRows}</strong> к оплате</span>
          </div>

          <div style={styles.actionBox}>
            <span style={styles.label}>Следующий шаг по документу</span>
            <strong>{documentSummary.decisionText}</strong>
          </div>

          <div style={styles.actionBox}>
            <span style={styles.label}>Рекомендации по строкам</span>
            <div style={styles.documentResultRows}>
              {documentRows.map(({ item, analysis: rowAnalysis }) => (
                <div key={item.id} style={{ ...styles.documentResultRow, borderColor: rowAnalysis.tone }}>
                  <div style={styles.documentResultRowHead}>
                    <strong>{item.title}</strong>
                    <span style={{ ...styles.rowStatus, color: rowAnalysis.tone, borderColor: rowAnalysis.tone }}>
                      {rowAnalysis.status}
                    </span>
                  </div>
                  <span>Переплата: {formatRub(rowAnalysis.overpay)} · отклонение {rowAnalysis.deviation.toFixed(1)}%</span>
                  <strong style={{ color: rowAnalysis.tone }}>{rowAnalysis.action}</strong>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>
    </>
  );
}

const styles: Record<string, CSSProperties> = {
  documentPanel: {
    background: '#fff',
    border: '1px solid #fcd34d',
    borderRadius: 8,
    padding: 20,
    marginTop: 18,
  },
  documentHeader: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1fr) minmax(420px, 0.8fr)',
    gap: 16,
    alignItems: 'start',
  },
  documentSummary: {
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
  tableWrap: {
    marginTop: 16,
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    overflow: 'hidden',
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
  documentDecisionGrid: {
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
  tableHeader: {
    display: 'grid',
    gridTemplateColumns: 'minmax(220px, 1.35fr) repeat(2, minmax(92px, 0.55fr)) minmax(140px, 0.75fr) repeat(2, minmax(92px, 0.55fr)) minmax(150px, 0.8fr)',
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
    gridTemplateColumns: 'minmax(220px, 1.35fr) repeat(2, minmax(92px, 0.55fr)) minmax(140px, 0.75fr) repeat(2, minmax(92px, 0.55fr)) minmax(150px, 0.8fr)',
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
    background: '#fffbeb',
    boxShadow: 'inset 3px 0 0 #d97706',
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
    alignItems: 'stretch',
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
    background: '#ffffff',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 20,
    display: 'flex',
    flexDirection: 'column',
    gap: 14,
  },
  eyebrow: {
    color: '#0284c7',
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
    maxWidth: 760,
  },
  caseTabs: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 8,
    marginTop: 0,
  },
  caseTab: {
    minHeight: 34,
    border: '1px solid #cbd5e1',
    borderRadius: 8,
    background: '#f8fafc',
    color: '#334155',
    padding: '0 12px',
    fontSize: 13,
    fontWeight: 750,
  },
  caseTabActive: {
    background: '#eff6ff',
    borderColor: '#2563eb',
    color: '#1d4ed8',
  },
  formGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
    gap: 12,
    marginTop: 0,
  },
  field: {
    display: 'grid',
    gap: 6,
    minWidth: 0,
  },
  label: {
    color: '#64748b',
    fontSize: 12,
    fontWeight: 750,
  },
  input: {
    width: '100%',
    height: 40,
    border: '1px solid #cbd5e1',
    borderRadius: 8,
    background: '#fff',
    color: '#0f172a',
    padding: '0 11px',
    outline: 'none',
  },
  formFooter: {
    display: 'flex',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 12,
    marginTop: 0,
  },
  footerNote: {
    color: '#64748b',
    fontSize: 12,
  },
  resultHeader: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 12,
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
  scoreRow: {
    display: 'grid',
    gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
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
  summaryBox: {
    border: '1px solid #dbeafe',
    borderRadius: 8,
    background: '#f8fbff',
    padding: 14,
    display: 'grid',
    gap: 6,
    color: '#475569',
    lineHeight: 1.5,
  },
  explainGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
    gap: 10,
  },
  explainBox: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#fff',
    padding: 12,
    display: 'grid',
    gap: 5,
    color: '#475569',
    lineHeight: 1.45,
  },
  steps: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
    gap: 8,
  },
  step: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    minHeight: 44,
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    padding: '8px 10px',
    color: '#334155',
    fontSize: 12,
    fontWeight: 750,
  },
  stepIndex: {
    width: 22,
    height: 22,
    borderRadius: 6,
    color: '#fff',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
    fontSize: 12,
    fontWeight: 850,
  },
  actionBox: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 14,
    display: 'grid',
    gap: 4,
    color: '#0f172a',
  },
  actionPackList: {
    display: 'grid',
    gap: 8,
  },
  documentResultMetrics: {
    display: 'grid',
    gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
    gap: 8,
  },
  documentResultRows: {
    display: 'grid',
    gap: 8,
  },
  documentResultRow: {
    border: '1px solid',
    borderRadius: 8,
    background: '#fff',
    padding: 10,
    display: 'grid',
    gap: 5,
    color: '#475569',
    lineHeight: 1.45,
  },
  documentResultRowHead: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  actionPackItem: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#f8fafc',
    color: '#334155',
    padding: '8px 10px',
    fontSize: 13,
    fontWeight: 700,
  },
};
