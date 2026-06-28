import { useEffect, useState } from 'react';
import type { CSSProperties } from 'react';
import api from '../api/client';
import ProductFrontPage from './ProductFrontPage';
import { getProductFront } from './productFrontData';
import { useProductDocumentImport } from './useProductDocumentImport';

type AnalogCandidate = {
  id: string;
  article: string;
  name: string;
  brand: string;
  price: number;
  availability: string;
  confidence: number;
  datasheet: number;
  specsMatch: string;
  difference: string;
  recommendation: string;
  actionPack: string[];
  tone: string;
  commercialTone: string;
  commercialCheck: string;
  priceDelta: number;
};

type RequestLine = {
  id: string;
  article: string;
  name: string;
  specs: string;
  quantity: number;
  requestPrice: number | null;
  controlPrice: number;
  lineStatus: string;
};

type SourceRequest = {
  customer: string;
  requestSource: string;
  priceSource: string;
  evidenceSources: string[];
};

type LineResult = {
  line: RequestLine;
  result: {
    tone: string;
    status: string;
    candidate: string;
    action: string;
    note: string;
  };
};

type XrefPayload = {
  sourceRequest: SourceRequest;
  requestLines: RequestLine[];
  candidatesByLine: Record<string, AnalogCandidate[]>;
  lineResults: LineResult[];
  documentSummary: {
    ready: number;
    priceApproval: number;
    engineering: number;
    noOffer: number;
    decision: string;
  };
};

function formatRub(value: number) {
  return `${new Intl.NumberFormat('ru-RU').format(value)} ₽`;
}

function formatCandidateNames(rows: AnalogCandidate[]) {
  return rows.length > 0 ? rows.map((row) => row.article).join(', ') : 'нет';
}

export default function CrossReferencePage() {
  const [payload, setPayload] = useState<XrefPayload | null>(null);
  const [activeId, setActiveId] = useState('');
  const [activeLineId, setActiveLineId] = useState('');
  const [sourceArticle, setSourceArticle] = useState('');
  const [sourceSpecs, setSourceSpecs] = useState('');
  const [quantity, setQuantity] = useState(1);
  const documentImport = useProductDocumentImport('xref', getProductFront('xref'), () => {
    const firstLine = payload?.requestLines[0];
    if (!firstLine) return;
    const firstCandidates = payload?.candidatesByLine[firstLine.id] ?? [];
    setActiveLineId(firstLine.id);
    setActiveId(firstCandidates[0]?.id ?? 'no-offer');
    setSourceArticle(firstLine.article);
    setSourceSpecs(firstLine.specs);
    setQuantity(firstLine.quantity);
  });

  useEffect(() => {
    api.get<XrefPayload>('/api/v1/ai/mvp/cross-reference/').then((res) => {
      const firstLine = res.data.requestLines[0];
      if (!firstLine) return;
      const firstCandidates = res.data.candidatesByLine[firstLine.id] ?? [];
      setPayload(res.data);
      setActiveLineId(firstLine.id);
      setActiveId(firstCandidates[0]?.id ?? 'no-offer');
      setSourceArticle(firstLine.article);
      setSourceSpecs(firstLine.specs);
      setQuantity(firstLine.quantity);
    });
  }, []);

  const effectivePayload = (documentImport.detailsPayload as XrefPayload | null) ?? payload;

  useEffect(() => {
    if (!documentImport.isDocumentImported || !effectivePayload?.requestLines.length) return;
    const firstLine = effectivePayload.requestLines[0];
    const firstCandidates = effectivePayload.candidatesByLine[firstLine.id] ?? [];
    setActiveLineId(firstLine.id);
    setActiveId(firstCandidates[0]?.id ?? 'no-offer');
    setSourceArticle(firstLine.article);
    setSourceSpecs(firstLine.specs);
    setQuantity(firstLine.quantity);
  }, [documentImport.isDocumentImported, effectivePayload]);

  if (!effectivePayload || effectivePayload.requestLines.length === 0) {
    return <ProductFrontPage product={documentImport.product} documentImport={documentImport} />;
  }

  const activeLine = effectivePayload.requestLines.find((line) => line.id === activeLineId) ?? effectivePayload.requestLines[0];
  const activeCandidates = effectivePayload.candidatesByLine[activeLineId] ?? [];
  const hasCandidates = activeCandidates.length > 0;
  const activeCandidate = activeCandidates.find((candidate) => candidate.id === activeId) ?? activeCandidates[0] ?? null;
  const lineResults = effectivePayload.lineResults;
  const documentSummary = effectivePayload.documentSummary;
  const recommended = activeCandidates.filter((candidate) => candidate.recommendation === 'Рекомендовать');
  const review = activeCandidates.filter((candidate) => candidate.recommendation === 'На проверку');
  const rejected = activeCandidates.filter((candidate) => candidate.recommendation === 'Не подходит');
  const priceApproval = activeCandidates.filter(
    (candidate) => candidate.recommendation !== 'Не подходит' && candidate.commercialCheck === 'Согласовать цену',
  );
  const noOffer = activeCandidates.length === 0;
  const summary = {
    recommended,
    review,
    rejected,
    priceApproval,
    decisionTitle: noOffer
      ? 'Нет предложения по строке'
      : recommended.length > 0
        ? 'Есть основной аналог'
        : review.length > 0
          ? 'Нужна инженерная проверка'
          : 'Аналог не найден',
    decisionText: noOffer
      ? 'На складе и в подтвержденных заменах нет подходящего аналога. Строку нужно отправить поставщикам или в ручной подбор.'
      : recommended.length > 0
        ? 'Основной аналог технически подходит, но кандидаты дороже контрольной цены требуют коммерческого согласования.'
        : review.length > 0
          ? 'Нет кандидата с высокой уверенностью, сначала нужна инженерная проверка.'
          : 'Все кандидаты отклонены, нужен новый поиск или запрос поставщикам.',
    decisionTone: noOffer
      ? '#475569'
      : recommended.length > 0
        ? '#059669'
        : review.length > 0
          ? '#d97706'
          : '#dc2626',
    noOffer,
  };

  return (
    <>
      <ProductFrontPage product={documentImport.product} documentImport={documentImport} />

      <section style={styles.requestPanel}>
        <div className="xref-request-grid" style={styles.requestGrid}>
          <div>
            <div style={styles.eyebrow}>Рабочий сценарий</div>
            <h2 style={styles.title}>Входящий запрос клиента: 4 позиции</h2>
            <p style={styles.text}>
              В MVP инженер проверяет небольшой запрос без загрузки файла: по каждой строке видно, что уже подобрано,
              что требует datasheet и какие позиции попадут в предложение клиенту.
            </p>
            <div style={styles.sourceBox}>
              <span style={styles.label}>Источник запроса</span>
              <strong>{effectivePayload.sourceRequest.requestSource}</strong>
              <span>Клиент: {effectivePayload.sourceRequest.customer}</span>
              <span>Строк в запросе: {effectivePayload.requestLines.length}</span>
              <span>Контрольные цены берутся из истории КП, каталога, прайса или базы знаний.</span>
            </div>
            <div style={styles.requestLines}>
              {effectivePayload.requestLines.map((line) => (
                <button
                  key={line.id}
                  type="button"
                  className="xref-request-line"
                  onClick={() => {
                    const nextCandidates = effectivePayload.candidatesByLine[line.id] ?? [];
                    setActiveLineId(line.id);
                    setActiveId(nextCandidates[0]?.id ?? 'no-offer');
                    setSourceArticle(line.article);
                    setSourceSpecs(line.specs);
                    setQuantity(line.quantity);
                  }}
                  style={{
                    ...styles.requestLine,
                    ...(activeLineId === line.id ? styles.requestLineActive : {}),
                  }}
                >
                  <strong>{line.article}</strong>
                  <span>{line.name}</span>
                  <small>{line.lineStatus}</small>
                </button>
              ))}
            </div>
          </div>
          <div className="xref-request-fields" style={styles.requestFields}>
            <label style={styles.field}>
              <span style={styles.label}>Исходный артикул</span>
              <input
                style={styles.input}
                value={sourceArticle}
                onChange={(event) => setSourceArticle(event.target.value)}
              />
            </label>
            <label style={styles.field}>
              <span style={styles.label}>Количество</span>
              <input
                type="number"
                min="1"
                style={styles.input}
                value={quantity}
                onChange={(event) => setQuantity(Number(event.target.value) || 1)}
              />
            </label>
            <label style={{ ...styles.field, gridColumn: '1 / -1' }}>
              <span style={styles.label}>Ключевые характеристики</span>
              <textarea
                style={styles.textarea}
                value={sourceSpecs}
                onChange={(event) => setSourceSpecs(event.target.value)}
              />
            </label>
            <div style={{ ...styles.sourceBox, gridColumn: '1 / -1', marginTop: 0 }}>
              <span style={styles.label}>Выбранная строка документа</span>
              <strong>{activeLine.name}</strong>
              <span>Цена в запросе: {activeLine.requestPrice ? formatRub(activeLine.requestPrice) : 'не указана'}</span>
              <span>Контрольная цена аналога: {formatRub(activeLine.controlPrice)} · {effectivePayload.sourceRequest.priceSource}</span>
            </div>
          </div>
        </div>
      </section>

      <section style={styles.candidatesPanel}>
        <div className="xref-summary-grid" style={styles.summaryGrid}>
          <div style={styles.summaryMetric}>
            <strong>{activeCandidates.length}</strong>
            <span>Кандидатов найдено</span>
          </div>
          <div style={styles.summaryMetric}>
            <strong>{summary.recommended.length}</strong>
            <span>Рекомендовать</span>
          </div>
          <div style={styles.summaryMetric}>
            <strong>{summary.review.length}</strong>
            <span>На проверку</span>
          </div>
          <div style={styles.summaryMetric}>
            <strong>{summary.rejected.length}</strong>
            <span>Не подходит</span>
          </div>
          <div style={styles.summaryMetric}>
            <strong>{summary.noOffer ? 1 : 0}</strong>
            <span>Без предложения</span>
          </div>
        </div>

        <div style={{ ...styles.decisionBox, borderColor: summary.decisionTone }}>
          <span style={styles.label}>Решение по подбору</span>
          <strong style={{ color: summary.decisionTone }}>{summary.decisionTitle}</strong>
          <span>{summary.decisionText}</span>
          <div className="xref-decision-grid" style={styles.decisionGrid}>
            <div style={styles.decisionGroup}>
              <strong>Рекомендовать: {summary.recommended.length}</strong>
              <span>{formatCandidateNames(summary.recommended)}</span>
            </div>
            <div style={styles.decisionGroup}>
              <strong>На проверку: {summary.review.length}</strong>
              <span>{formatCandidateNames(summary.review)}</span>
            </div>
            <div style={styles.decisionGroup}>
              <strong>Исключить: {summary.rejected.length}</strong>
              <span>{formatCandidateNames(summary.rejected)}</span>
            </div>
            <div style={styles.decisionGroup}>
              <strong>Согласовать цену: {summary.priceApproval.length}</strong>
              <span>{formatCandidateNames(summary.priceApproval)}</span>
            </div>
            <div style={styles.decisionGroup}>
              <strong>Без предложения: {summary.noOffer ? 1 : 0}</strong>
              <span>{summary.noOffer ? activeLine.article : 'нет'}</span>
            </div>
          </div>
        </div>

        <div style={styles.evidenceStrip}>
          <span style={styles.label}>Источники проверки</span>
          <div style={styles.evidenceList}>
            {effectivePayload.sourceRequest.evidenceSources.map((source) => (
              <span key={source} style={styles.evidenceItem}>{source}</span>
            ))}
          </div>
        </div>

        <div style={styles.tableWrap}>
          {hasCandidates ? (
            <>
              <div className="xref-candidate-table" style={styles.tableHeader}>
                <span>Кандидат</span>
                <span>Бренд</span>
                <span>Уверенность</span>
                <span>Datasheet</span>
                <span>Цена</span>
                <span>Цена к контролю</span>
                <span>Рекомендация</span>
              </div>
              {activeCandidates.map((candidate) => {
            const tone = candidate.tone;
            const commercialTone = candidate.commercialTone;
            return (
              <button
                key={candidate.id}
                type="button"
                onClick={() => {
                  setActiveId(candidate.id);
                }}
                className="xref-candidate-table"
                style={{
                  ...styles.tableRow,
                  ...(activeId === candidate.id ? styles.tableRowActive : {}),
                }}
              >
                <span style={styles.tableTitle}>{candidate.article}</span>
                <span>{candidate.brand}</span>
                <span>{candidate.confidence}%</span>
                <span>{candidate.datasheet}%</span>
                <span>{formatRub(candidate.price)}</span>
                <span style={{ color: commercialTone, fontWeight: 850 }}>
                  {candidate.priceDelta > 0 ? '+' : ''}{candidate.priceDelta.toFixed(1)}%
                </span>
                <span style={{ ...styles.rowStatus, color: tone, borderColor: tone }}>
                  {candidate.recommendation}
                </span>
              </button>
            );
              })}
            </>
          ) : (
            <div style={styles.emptyState}>
              <strong>Подтвержденных аналогов нет.</strong>
              <span>Склад, внутренний каталог и история замен не дали кандидата, который можно предложить клиенту без отдельного запроса поставщикам.</span>
            </div>
          )}
        </div>
      </section>

      <section className="xref-detail-grid" style={styles.detailGrid}>
        <div style={styles.panel}>
          <div style={styles.eyebrow}>Детальная проверка аналога</div>
          <h2 style={styles.title}>{activeCandidate?.article ?? 'Нет аналога'}</h2>
          <p style={styles.text}>{activeCandidate?.name ?? 'По выбранной строке нет складского или подтвержденного аналога'}</p>

          <div className="xref-score-grid" style={styles.scoreGrid}>
            <div style={styles.scoreBox}>
              <strong style={{ color: activeCandidate?.tone ?? '#475569' }}>{activeCandidate?.confidence ?? 0}%</strong>
              <span>Уверенность</span>
            </div>
            <div style={styles.scoreBox}>
              <strong>{activeCandidate?.datasheet ?? 0}%</strong>
              <span>Подтверждение datasheet</span>
            </div>
            <div style={styles.scoreBox}>
              <strong>{formatRub((activeCandidate?.price ?? 0) * quantity)}</strong>
              <span>Сумма для предложения</span>
            </div>
            <div style={styles.scoreBox}>
              <strong style={{ color: activeCandidate?.commercialTone ?? '#475569' }}>{activeCandidate?.commercialCheck ?? 'Нет предложения'}</strong>
              <span>Коммерческая проверка</span>
            </div>
          </div>

          <div style={styles.explainBox}>
            <span style={styles.label}>Почему подходит</span>
            <strong>{activeCandidate?.specsMatch ?? 'Нет подтвержденного кандидата.'}</strong>
            <span>{activeCandidate?.difference ?? 'Позицию нельзя автоматически включать в предложение.'}</span>
          </div>

          <div style={styles.compatibilityBox}>
            <span style={styles.label}>Ограничение одобрения</span>
            <strong>Совпадение по datasheet не означает автоматическую замену.</strong>
            <span>
              Если отличается материал, температурный режим, рабочая среда или монтаж, кандидат уходит на инженерную проверку.
            </span>
          </div>

          <div style={styles.priceCheckBox}>
            <span style={styles.label}>Проверка цены</span>
            <strong>
              Цена аналога {formatRub(activeCandidate?.price ?? 0)} против контрольной цены {formatRub(activeLine.controlPrice)}.
            </strong>
            <span>
              Если аналог дороже контрольной цены, перед отправкой предложения требуется коммерческое согласование; на следующем этапе такой сигнал можно передавать в PayGuard.
            </span>
          </div>

          <div style={styles.actionBox}>
            <span style={styles.label}>Что сделать с кандидатом</span>
            <div style={styles.actionList}>
              {(activeCandidate?.actionPack ?? ['Создать RFQ поставщикам или передать строку в ручной подбор.']).map((item) => (
                <span key={item} style={styles.actionItem}>{item}</span>
              ))}
            </div>
          </div>
        </div>

        <div style={styles.resultPanel}>
          <div style={styles.eyebrow}>Результат подбора</div>
          <h2 style={styles.title}>Сводка рекомендаций по запросу</h2>
          <div style={styles.quoteBox}>
            <div style={styles.quoteSection}>
              <span style={styles.label}>Документ целиком</span>
              <strong>{effectivePayload.sourceRequest.customer}</strong>
              <span>{effectivePayload.sourceRequest.requestSource}</span>
              <span>Строк в запросе: {effectivePayload.requestLines.length}</span>
              <span>Итог: {documentSummary.decision}</span>
            </div>
            <div style={styles.quoteSection}>
              <span style={styles.label}>Сводка действий</span>
              <div style={styles.resultMetrics}>
                <span><strong>{documentSummary.ready}</strong> можно использовать</span>
                <span><strong>{documentSummary.priceApproval}</strong> согласовать цену</span>
                <span><strong>{documentSummary.engineering}</strong> проверить инженером</span>
                <span><strong>{documentSummary.noOffer}</strong> без предложения</span>
              </div>
            </div>
            <div style={styles.resultRows}>
              {lineResults.map(({ line, result }) => (
                <div key={line.id} style={{ ...styles.resultRow, borderColor: result.tone }}>
                  <div style={styles.resultRowHead}>
                    <strong>{line.article}</strong>
                    <span style={{ ...styles.rowStatus, color: result.tone, borderColor: result.tone }}>{result.status}</span>
                  </div>
                  <span>{line.name}</span>
                  <span>Рекомендуемый аналог: {result.candidate}</span>
                  <span>{result.note}</span>
                  <strong style={{ color: result.tone }}>{result.action}</strong>
                </div>
              ))}
            </div>
          </div>
          <span style={styles.footerNote}>
            Демо MVP: сводка уже показана на экране. Экспорт, создание задач, отправка и другие внешние действия не выполняются.
          </span>
        </div>
      </section>
    </>
  );
}

const styles: Record<string, CSSProperties> = {
  requestPanel: {
    background: '#fff',
    border: '1px solid #99f6e4',
    borderRadius: 8,
    padding: 20,
    marginTop: 18,
  },
  requestGrid: {
    display: 'grid',
    gridTemplateColumns: '1fr',
    gap: 14,
  },
  requestFields: {
    display: 'grid',
    gridTemplateColumns: 'minmax(220px, 0.7fr) minmax(120px, 0.25fr) minmax(280px, 1fr)',
    gap: 12,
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
  textarea: {
    width: '100%',
    minHeight: 72,
    border: '1px solid #cbd5e1',
    borderRadius: 8,
    background: '#fff',
    color: '#0f172a',
    padding: 11,
    outline: 'none',
    resize: 'vertical',
  },
  eyebrow: {
    color: '#0f766e',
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
  },
  sourceBox: {
    border: '1px solid #d5f3ec',
    borderRadius: 8,
    background: '#f8fffd',
    padding: 12,
    display: 'grid',
    gap: 4,
    color: '#475569',
    marginTop: 14,
  },
  requestLines: {
    display: 'grid',
    gap: 8,
    marginTop: 14,
  },
  requestLine: {
    width: '100%',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#fff',
    color: '#334155',
    padding: 10,
    display: 'grid',
    gridTemplateColumns: '110px minmax(0, 1fr) 140px',
    gap: 10,
    alignItems: 'center',
    textAlign: 'left',
    fontSize: 13,
  },
  requestLineActive: {
    borderColor: '#14b8a6',
    background: '#f0fdfa',
    boxShadow: 'inset 3px 0 0 #0f766e',
  },
  candidatesPanel: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 20,
    marginTop: 18,
  },
  summaryGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(5, minmax(0, 1fr))',
    gap: 10,
  },
  summaryMetric: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 12,
    display: 'grid',
    gap: 4,
    minHeight: 70,
    color: '#64748b',
  },
  decisionBox: {
    marginTop: 14,
    border: '1px solid',
    borderRadius: 8,
    padding: 14,
    display: 'grid',
    gap: 6,
    color: '#475569',
  },
  decisionGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(5, minmax(0, 1fr))',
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
  },
  evidenceStrip: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 12,
    display: 'grid',
    gap: 8,
    marginTop: 14,
  },
  evidenceList: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 8,
  },
  evidenceItem: {
    minHeight: 28,
    border: '1px solid #99f6e4',
    borderRadius: 8,
    background: '#f0fdfa',
    color: '#0f766e',
    display: 'inline-flex',
    alignItems: 'center',
    padding: '0 10px',
    fontSize: 12,
    fontWeight: 800,
  },
  tableWrap: {
    marginTop: 16,
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    overflow: 'hidden',
  },
  emptyState: {
    minHeight: 96,
    background: '#f8fafc',
    color: '#475569',
    padding: 16,
    display: 'grid',
    gap: 6,
    alignContent: 'center',
    lineHeight: 1.5,
  },
  tableHeader: {
    display: 'grid',
    gridTemplateColumns: 'minmax(190px, 1.2fr) minmax(110px, 0.7fr) repeat(4, minmax(90px, 0.55fr)) minmax(150px, 0.8fr)',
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
    gridTemplateColumns: 'minmax(190px, 1.2fr) minmax(110px, 0.7fr) repeat(4, minmax(90px, 0.55fr)) minmax(150px, 0.8fr)',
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
    background: '#f0fdfa',
    boxShadow: 'inset 3px 0 0 #0f766e',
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
  detailGrid: {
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
    border: '1px solid #d5f3ec',
    borderRadius: 8,
    background: '#f8fffd',
    padding: 14,
    display: 'grid',
    gap: 6,
    color: '#475569',
    lineHeight: 1.5,
  },
  compatibilityBox: {
    border: '1px solid #fed7aa',
    borderRadius: 8,
    background: '#fff7ed',
    padding: 14,
    display: 'grid',
    gap: 6,
    color: '#475569',
    lineHeight: 1.5,
  },
  priceCheckBox: {
    border: '1px solid #fde68a',
    borderRadius: 8,
    background: '#fffbeb',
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
  quoteBox: {
    border: '1px solid #d5f3ec',
    borderRadius: 8,
    background: '#f8fffd',
    padding: 14,
    display: 'grid',
    gap: 12,
    color: '#475569',
    lineHeight: 1.45,
  },
  quoteSection: {
    display: 'grid',
    gap: 6,
  },
  resultMetrics: {
    display: 'grid',
    gridTemplateColumns: 'repeat(2, minmax(0, 1fr))',
    gap: 8,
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
  },
  resultRowHead: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    gap: 8,
  },
  footerNote: {
    color: '#64748b',
    fontSize: 12,
    lineHeight: 1.45,
  },
};
