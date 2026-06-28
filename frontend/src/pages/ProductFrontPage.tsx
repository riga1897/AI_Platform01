import type { CSSProperties, ChangeEvent, Ref } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../components/ui/Button';
import type { ProductFront } from './productFrontData';
import { resolveFlowSteps } from './productFrontData';

const PRODUCT_CODES: Record<string, string> = {
  payguard: 'PG',
  xref: 'IA',
  profitguard: 'KP',
  shop: 'KT',
};

export type ProductDocumentImportControls = {
  loadedDocumentName?: string;
  error?: string;
  exampleUrl?: string;
  openFileDialog: () => void;
  resetDocument: () => void;
  inputProps: {
    ref: Ref<HTMLInputElement>;
    type: 'file';
    accept: string;
    onChange: (event: ChangeEvent<HTMLInputElement>) => void;
  };
};

export default function ProductFrontPage({
  product,
  documentImport,
}: {
  product: ProductFront;
  documentImport?: ProductDocumentImportControls;
}) {
  const flowSteps = resolveFlowSteps(product);
  const productCode = PRODUCT_CODES[product.id] ?? product.shortTitle.slice(0, 2).toUpperCase();
  return (
    <div style={styles.root}>
      <section className="product-front-hero" style={styles.hero}>
        <div
          style={{
            ...styles.heroMain,
            borderColor: product.border,
            borderTopColor: product.accent,
            boxShadow: `inset 4px 0 0 ${product.accent}`,
            background: `linear-gradient(135deg, ${product.surface} 0%, #ffffff 58%, #f8fafc 100%)`,
          }}
        >
          <div>
            <div style={styles.eyebrowRow}>
              <span style={{ ...styles.productCode, color: product.accent, borderColor: product.border, background: product.surface }}>
                {productCode}
              </span>
              <span style={{ ...styles.eyebrow, color: product.accent }}>{product.eyebrow}</span>
            </div>
            <h1 style={styles.title}>{product.title}</h1>
            <p style={styles.subtitle}>{product.promise}</p>
            <div style={styles.audience}>{product.audience}</div>
            <div style={styles.heroActions}>
              <Link to="/" style={{ textDecoration: 'none' }}>
                <Button variant="secondary">Портал</Button>
              </Link>
            </div>
          </div>
        </div>
        <div style={{ ...styles.flowPanel, borderTopColor: product.accent }}>
          <div style={styles.flowPanelHeader}>
            <strong>{product.shortTitle}: процесс</strong>
            <span style={styles.flowPanelHint}>{product.processDescription}</span>
          </div>
          <div style={styles.flowList}>
            {flowSteps.map((step, index) => (
              <div key={step.title} style={styles.flowStep}>
                <span style={{ ...styles.flowIndex, background: product.surface, color: product.accent }}>{index + 1}</span>
                <div style={styles.flowStepBody}>
                  <span style={styles.flowStepTitle}>{step.title}</span>
                  <span style={styles.flowRoleLine}>В демо: {step.currentRole}</span>
                  <span style={styles.flowRoleLineMuted}>В полной версии: {step.futureRole}</span>
                </div>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section
        style={{
          ...styles.inputPanel,
          borderTopColor: product.accent,
          boxShadow: `inset 4px 0 0 ${product.accent}`,
        }}
      >
        <div style={styles.inputPanelGrid}>
          <div>
            <h2 style={styles.sectionTitle}>Исходные данные</h2>
            <p style={styles.inputSummary}>{product.inputSummary}</p>
          </div>
          {documentImport && (
            <div style={styles.importBox}>
              <input {...documentImport.inputProps} style={{ display: 'none' }} aria-label="Загрузить демо-документ" />
              <div style={styles.importText}>
                <strong>Ручная синхронизация</strong>
                <span>Загрузите JSON или XML, чтобы временно показать другой документ без сохранения в системе.</span>
              </div>
              <div style={styles.importActions}>
                <Button variant="secondary" size="sm" onClick={documentImport.openFileDialog}>
                  Загрузить документ
                </Button>
                {documentImport.exampleUrl && (
                  <a href={documentImport.exampleUrl} download style={styles.exampleLink}>
                    Скачать пример
                  </a>
                )}
                {documentImport.loadedDocumentName && (
                  <Button variant="ghost" size="sm" onClick={documentImport.resetDocument}>
                    Сбросить
                  </Button>
                )}
              </div>
              {documentImport.loadedDocumentName && (
                <span style={styles.importStatus}>Загружено: {documentImport.loadedDocumentName}</span>
              )}
              {documentImport.error && <span style={styles.importError}>{documentImport.error}</span>}
            </div>
          )}
        </div>
      </section>

      <section style={styles.resultPanel}>
        <h2 style={styles.sectionTitle}>Результат проверки</h2>
        <div className="product-front-metrics" style={styles.metricGrid}>
          {product.metrics.map((metric) => (
            <div key={metric.label} style={{ ...styles.metricCard, borderTopColor: metric.tone ?? product.accent }}>
              <div style={{ ...styles.metricValue, color: metric.tone ?? product.accent }}>{metric.value}</div>
              <div style={styles.metricLabel}>{metric.label}</div>
            </div>
          ))}
        </div>
      </section>

      <section className="product-front-actions" style={styles.actionPanel}>
        <div style={styles.panel}>
          <h2 style={styles.sectionTitle}>Пакет действий</h2>
          <div style={styles.actionList}>
            {product.actions.map((action) => (
              <div key={action.title} style={styles.actionItem}>
                <div style={styles.actionText}>
                  <strong>{action.title}</strong>
                  <span>{action.text}</span>
                </div>
                <span style={{ ...styles.statusPill, color: product.accent, borderColor: product.border }}>
                  {action.status}
                </span>
              </div>
            ))}
          </div>
        </div>
      </section>
    </div>
  );
}

const styles: Record<string, CSSProperties> = {
  root: {
    display: 'flex',
    flexDirection: 'column',
    gap: 14,
    width: '100%',
  },
  hero: {
    display: 'grid',
    gridTemplateColumns: 'minmax(360px, 1.15fr) minmax(420px, 1fr)',
    gap: 14,
    alignItems: 'stretch',
  },
  heroMain: {
    minHeight: 188,
    border: '1px solid',
    borderTop: '4px solid',
    borderRadius: 8,
    padding: 22,
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'center',
  },
  eyebrowRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    marginBottom: 10,
  },
  productCode: {
    minWidth: 30,
    height: 24,
    border: '1px solid',
    borderRadius: 6,
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: 12,
    fontWeight: 850,
  },
  eyebrow: {
    fontSize: 12,
    fontWeight: 800,
    textTransform: 'uppercase',
    letterSpacing: '0.08em',
  },
  title: {
    color: '#0f172a',
    fontSize: 28,
    lineHeight: 1.12,
    margin: '0 0 10px',
  },
  subtitle: {
    maxWidth: 820,
    color: '#475569',
    fontSize: 14,
    lineHeight: 1.55,
    margin: 0,
  },
  audience: {
    marginTop: 12,
    color: '#334155',
    fontSize: 13,
    fontWeight: 750,
  },
  heroActions: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 10,
    marginTop: 16,
  },
  inputPanel: {
    border: '1px solid #dbe3ef',
    borderTop: '3px solid #dbe3ef',
    borderRadius: 8,
    background: '#fff',
    padding: 14,
  },
  inputPanelGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 300px), 1fr))',
    gap: 14,
    alignItems: 'stretch',
  },
  inputSummary: {
    color: '#475569',
    fontSize: 13,
    lineHeight: 1.5,
    margin: '6px 0 0',
  },
  importBox: {
    border: '1px solid #dbe3ef',
    borderRadius: 8,
    background: '#f8fafc',
    padding: 12,
    display: 'grid',
    gap: 9,
    minWidth: 0,
    alignContent: 'start',
  },
  importText: {
    display: 'grid',
    gap: 4,
    color: '#475569',
    fontSize: 12,
    lineHeight: 1.4,
  },
  importActions: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 8,
    alignItems: 'center',
    minWidth: 0,
  },
  exampleLink: {
    minHeight: 32,
    display: 'inline-flex',
    alignItems: 'center',
    color: '#334155',
    fontSize: 12,
    fontWeight: 800,
    textDecoration: 'none',
  },
  importStatus: {
    color: '#059669',
    fontSize: 12,
    fontWeight: 750,
  },
  importError: {
    color: '#dc2626',
    fontSize: 12,
    fontWeight: 750,
    lineHeight: 1.4,
  },
  flowPanel: {
    border: '1px solid #1e293b',
    borderTop: '4px solid #1e293b',
    borderRadius: 8,
    background: '#0f172a',
    color: '#e2e8f0',
    padding: 16,
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'space-between',
    gap: 12,
  },
  flowPanelHeader: {
    display: 'grid',
    gap: 5,
  },
  flowPanelHint: {
    color: '#94a3b8',
    fontSize: 12,
    lineHeight: 1.45,
    fontWeight: 500,
  },
  flowList: {
    display: 'grid',
    gap: 7,
  },
  flowStep: {
    minHeight: 0,
    border: '1px solid rgba(148, 163, 184, 0.28)',
    borderRadius: 8,
    display: 'flex',
    alignItems: 'flex-start',
    gap: 9,
    padding: '7px 9px',
    fontWeight: 750,
  },
  flowStepBody: {
    display: 'flex',
    flexDirection: 'column',
    gap: 3,
    minWidth: 0,
  },
  flowStepTitle: {
    color: '#f8fafc',
    fontWeight: 750,
    fontSize: 13,
  },
  flowRoleLine: {
    color: '#cbd5e1',
    fontSize: 11,
    fontWeight: 500,
    lineHeight: 1.4,
  },
  flowRoleLineMuted: {
    color: '#94a3b8',
    fontSize: 11,
    fontWeight: 500,
    lineHeight: 1.4,
  },
  flowIndex: {
    width: 22,
    height: 22,
    borderRadius: 6,
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: 12,
    fontWeight: 850,
    flexShrink: 0,
  },
  metricGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
    gap: 12,
  },
  resultPanel: {
    display: 'grid',
    gap: 10,
  },
  metricCard: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderTop: '3px solid #e2e8f0',
    borderRadius: 8,
    padding: 14,
  },
  metricValue: {
    fontSize: 22,
    fontWeight: 850,
    lineHeight: 1.1,
  },
  metricLabel: {
    color: '#64748b',
    fontSize: 12,
    marginTop: 6,
  },
  actionPanel: {
    display: 'block',
  },
  panel: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 18,
  },
  sectionTitle: {
    color: '#0f172a',
    fontSize: 18,
    margin: '0 0 14px',
  },
  actionList: {
    display: 'grid',
    gridTemplateColumns: 'repeat(auto-fit, minmax(360px, 1fr))',
    gap: 10,
  },
  actionText: {
    display: 'grid',
    gap: 3,
    minWidth: 0,
  },
  actionItem: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1fr) auto',
    gap: 12,
    alignItems: 'center',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 12,
    color: '#64748b',
  },
  statusPill: {
    minHeight: 28,
    border: '1px solid',
    borderRadius: 999,
    display: 'inline-flex',
    alignItems: 'center',
    padding: '0 10px',
    fontSize: 12,
    fontWeight: 850,
    background: '#fff',
    whiteSpace: 'nowrap',
  },
};
