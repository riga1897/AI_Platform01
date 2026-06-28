import type { CSSProperties } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../components/ui/Button';
import { PRODUCT_FRONTS } from './productFrontData';

const FLOW = ['Контроль закупок', 'Подбор аналогов', 'Контроль прибыли', 'AI-помощник', 'Платформенная опция'];
const POSITIONING = ['Самостоятельные витрины', 'Единый стиль', 'Разные заказчики', 'Платформенная опция'];

export default function DemoSolutionsPage() {
  return (
    <div className="demo-solutions-page" style={styles.root}>
      <section className="demo-solutions-hero" style={styles.hero}>
        <div style={styles.heroContent}>
          <div style={styles.eyebrow}>Demo link · /demo/solutions</div>
          <h1 style={styles.title}>Витрина AI-решений</h1>
          <p style={styles.subtitle}>
            Страница показывает прикладные AI-продукты как самостоятельные фронты: каждый решает свою
            бизнес-задачу, говорит на языке своего заказчика и не смешивается с соседними решениями.
          </p>
          <div style={styles.heroActions}>
            <Link to="/" style={{ textDecoration: 'none' }}>
              <Button variant="secondary">Портал</Button>
            </Link>
            <Link to="/agent-studio" style={{ textDecoration: 'none' }}>
              <Button variant="primary">AI Studio</Button>
            </Link>
          </div>
        </div>
        <div style={styles.heroPanel} aria-label="Сценарный цикл решения">
          <div>
            <strong>Демо-пространство решений</strong>
            <span style={styles.panelHint}>Сценарии показываются по прямой ссылке, без перегруза основной навигации.</span>
          </div>
          <div style={styles.flowPanel}>
          {FLOW.map((step, index) => (
            <div key={step} style={styles.flowStep}>
              <span style={styles.flowIndex}>{index + 1}</span>
              <span>{step}</span>
            </div>
          ))}
          </div>
        </div>
      </section>

      <section style={styles.section}>
        <div style={styles.sectionHeader}>
          <div>
          <h2 style={styles.sectionTitle}>Продуктовые фронты</h2>
            <p style={styles.sectionText}>
              Каждый фронт можно показывать куратору как самостоятельный B2B AI-проект.
            </p>
          </div>
        </div>
        <div className="demo-solutions-grid" style={styles.grid}>
          {PRODUCT_FRONTS.map((solution) => (
            <article
              key={solution.title}
              style={{ ...styles.card, borderColor: '#dbe3ef', borderTopColor: solution.accent }}
            >
              <div style={styles.cardTop}>
                <span style={{ ...styles.segment, color: solution.accent, borderColor: `${solution.accent}55` }}>
                  {solution.eyebrow}
                </span>
                <span style={styles.budget}>{solution.audience}</span>
              </div>
              <h2 style={styles.cardTitle}>{solution.title}</h2>
              <p style={styles.cardText}>{solution.promise}</p>
              <div style={styles.coverage}>{solution.subtitle}</div>
              <div style={styles.modules}>
                {solution.metrics.slice(0, 4).map((module) => (
                  <span key={module.label} style={styles.modulePill}>
                    {module.label}
                  </span>
                ))}
              </div>
              <div style={styles.cardActions}>
                <Link to={solution.path} style={{ textDecoration: 'none' }}>
                  <Button variant="primary" size="sm">
                    Открыть продукт
                  </Button>
                </Link>
                <Link to="/agent-studio" style={styles.secondaryLink}>AI-пайплайн</Link>
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="portal-bottom-grid" style={styles.bottomGrid}>
        <div style={styles.positioningPanel}>
          <h2 style={styles.sectionTitle}>Зачем эта страница</h2>
          <p style={styles.statement}>
            Это скрытая витрина обновленного первого слоя. Для обычного заказчика каждое решение
            выглядит самостоятельным продуктом; платформенную общность можно раскрывать отдельно.
          </p>
          <div className="portal-flow-line" style={styles.positioningLine}>
            {POSITIONING.map((item) => (
              <span key={item} style={styles.positioningStep}>{item}</span>
            ))}
          </div>
        </div>
        <div style={styles.positioningPanel}>
          <h2 style={styles.sectionTitle}>Что доказывает демо</h2>
          <div style={styles.proofList}>
            <div style={styles.proofItem}>
              <strong>Скорость упаковки</strong>
              <span>Один интент превращается в комплект, RFQ и операционный план.</span>
            </div>
            <div style={styles.proofItem}>
              <strong>Платформенная опция</strong>
              <span>Для заказчиков самой платформы можно отдельно показать общую технологическую базу и AI-пайплайн.</span>
            </div>
            <div style={styles.proofItem}>
              <strong>SaaS-потенциал</strong>
              <span>Решения можно отдавать клиентам как white-label сценарии.</span>
            </div>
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
    gap: 24,
    width: '100%',
    maxWidth: 'none',
    margin: '0 auto',
    padding: '4px 0 32px',
  },
  hero: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1.7fr) minmax(300px, 0.8fr)',
    gap: 20,
    alignItems: 'stretch',
  },
  heroContent: {
    minHeight: 320,
    border: '1px solid #cbd5e1',
    borderRadius: 8,
    background: 'linear-gradient(135deg, #f8fafc 0%, #ffffff 48%, #eff6ff 100%)',
    padding: 32,
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'center',
  },
  eyebrow: {
    color: '#2563eb',
    fontSize: 12,
    fontWeight: 800,
    textTransform: 'uppercase',
    letterSpacing: '0.08em',
    marginBottom: 10,
  },
  title: {
    maxWidth: 760,
    color: '#0f172a',
    fontSize: 34,
    lineHeight: 1.12,
    fontWeight: 800,
    margin: '0 0 16px',
  },
  subtitle: {
    maxWidth: 850,
    color: '#475569',
    fontSize: 15,
    lineHeight: 1.65,
    margin: 0,
  },
  heroActions: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 12,
    marginTop: 24,
  },
  heroPanel: {
    border: '1px solid #cbd5e1',
    borderRadius: 8,
    background: '#0f172a',
    color: '#e2e8f0',
    padding: 22,
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'space-between',
    gap: 20,
  },
  panelHint: {
    display: 'block',
    color: '#94a3b8',
    fontSize: 12,
    lineHeight: 1.5,
    marginTop: 6,
  },
  flowPanel: {
    display: 'grid',
    gap: 8,
  },
  flowStep: {
    minHeight: 46,
    display: 'flex',
    alignItems: 'center',
    gap: 10,
    borderRadius: 8,
    background: 'rgba(15, 23, 42, 0.55)',
    border: '1px solid rgba(148, 163, 184, 0.28)',
    padding: '10px 12px',
    color: '#e2e8f0',
    fontWeight: 750,
  },
  flowIndex: {
    width: 22,
    height: 22,
    borderRadius: 6,
    background: '#dbeafe',
    color: '#1d4ed8',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: 12,
    fontWeight: 850,
    flexShrink: 0,
  },
  section: {
    display: 'flex',
    flexDirection: 'column',
    gap: 14,
  },
  sectionHeader: {
    display: 'flex',
    alignItems: 'flex-end',
    justifyContent: 'space-between',
    gap: 16,
  },
  sectionTitle: {
    color: '#0f172a',
    fontSize: 20,
    lineHeight: 1.2,
    margin: '0 0 6px',
  },
  sectionText: {
    color: '#64748b',
    margin: 0,
  },
  grid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
    gap: 14,
  },
  card: {
    minHeight: 300,
    border: '1px solid',
    borderTop: '4px solid',
    borderRadius: 8,
    padding: 18,
    display: 'flex',
    flexDirection: 'column',
    gap: 12,
    background: '#ffffff',
  },
  cardTop: {
    display: 'flex',
    justifyContent: 'space-between',
    gap: 10,
    alignItems: 'center',
  },
  segment: {
    minHeight: 26,
    border: '1px solid',
    borderRadius: 6,
    background: 'rgba(255,255,255,0.7)',
    padding: '4px 8px',
    fontSize: 11,
    fontWeight: 850,
    textTransform: 'uppercase',
  },
  budget: {
    color: '#475569',
    fontSize: 12,
    fontWeight: 750,
  },
  cardTitle: {
    color: '#0f172a',
    fontSize: 22,
    lineHeight: 1.15,
    margin: 0,
  },
  cardText: {
    color: '#475569',
    lineHeight: 1.6,
    margin: 0,
    flex: 1,
  },
  coverage: {
    borderTop: '1px solid rgba(15,23,42,0.1)',
    borderBottom: '1px solid rgba(15,23,42,0.1)',
    padding: '8px 0',
    color: '#0f172a',
    fontSize: 13,
    fontWeight: 800,
  },
  modules: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 6,
  },
  modulePill: {
    minHeight: 24,
    display: 'inline-flex',
    alignItems: 'center',
    borderRadius: 6,
    background: 'rgba(255,255,255,0.75)',
    border: '1px solid rgba(15,23,42,0.08)',
    padding: '0 8px',
    color: '#334155',
    fontSize: 12,
    fontWeight: 700,
  },
  cardActions: {
    display: 'flex',
    alignItems: 'center',
    flexWrap: 'wrap',
    gap: 10,
    marginTop: 2,
  },
  secondaryLink: {
    minHeight: 28,
    display: 'inline-flex',
    alignItems: 'center',
    color: '#334155',
    fontSize: 12,
    fontWeight: 750,
    textDecoration: 'none',
  },
  bottomGrid: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1.05fr) minmax(320px, 0.95fr)',
    gap: 18,
  },
  positioningPanel: {
    border: '1px solid #cbd5e1',
    borderRadius: 8,
    background: '#fff',
    padding: 22,
    minHeight: 230,
  },
  statement: {
    color: '#334155',
    lineHeight: 1.7,
    margin: '4px 0 18px',
  },
  positioningLine: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
    gap: 8,
  },
  positioningStep: {
    minHeight: 54,
    borderRadius: 8,
    border: '1px solid #dbeafe',
    background: '#eff6ff',
    color: '#1e3a8a',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    textAlign: 'center',
    padding: '8px 10px',
    fontSize: 13,
    fontWeight: 800,
  },
  proofList: {
    display: 'grid',
    gap: 10,
  },
  proofItem: {
    minHeight: 62,
    display: 'flex',
    flexDirection: 'column',
    gap: 4,
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 12,
    color: '#64748b',
    lineHeight: 1.45,
  },
};
