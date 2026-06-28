import { Link } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import { PRODUCT_FRONTS } from './productFrontData';

type Scenario = {
  title: string;
  href: string;
  zone: string;
  description: string;
};

const demoScenarios: Scenario[] = [
  {
    title: 'Закупочное отклонение объяснено до оплаты',
    href: '/payguard',
    zone: 'PayGuard',
    description: 'Проверить маршрут решения: пояснение, согласование, удержание или оплата.',
  },
  {
    title: 'Оригинала нет, найден аналог',
    href: '/cross-reference',
    zone: 'Аналоги',
    description: 'Показать доказательство по характеристикам, оценку уверенности и черновик КП для менеджера.',
  },
  {
    title: 'Маржа утекает через скидки и возвраты',
    href: '/profitguard',
    zone: 'Прибыль',
    description: 'Показать пакет действий по промо-ошибкам, возвратам и лояльности.',
  },
  {
    title: 'Карточки готовы к проверке и выгрузке',
    href: '/shop',
    zone: 'Карточки',
    description: 'Показать найденные проблемы, предложенные правки и статусы подготовки XLSX для WB.',
  },
];

const cycleSteps = ['Контроль закупок', 'Подбор аналогов', 'Контроль прибыли', 'Карточки товаров', 'Мастер-данные'];
const portalProductOrder = ['payguard', 'xref', 'profitguard', 'shop'];
const portalProducts = portalProductOrder
  .map((id) => PRODUCT_FRONTS.find((product) => product.id === id))
  .filter((product): product is (typeof PRODUCT_FRONTS)[number] => Boolean(product));
const catalogCoreHint =
  'CatalogCore — будущий слой мастер-данных: он будет собирать и нормализовать карточки, цены, остатки, характеристики, документы и связи между товарами. Благодаря этому PayGuard, Инженер аналогов, ProfitGuard и Карточки товаров будут работать не по разрозненным выгрузкам, а по единой проверенной товарной базе, которая будет обновляться из 1С/ERP/CRM, Excel/XLSX-файлов, прайсов поставщиков и официальных API маркетплейсов; спорные изменения будут проходить проверку перед синхронизацией обратно во внешние системы.';

const roadmapSteps = [
  {
    stage: 'Сейчас',
    title: 'Прикладные решения',
    text: 'PayGuard, Инженер аналогов, ProfitGuard и Карточки товаров показывают понятную пользу в отдельных бизнес-сценариях.',
  },
  {
    stage: 'Следующий слой',
    title: 'Единый контур обработки',
    text: 'Общий контур безопасности, приёма данных, сопоставления, проверки, доказательств и пакета действий делает решения управляемыми.',
  },
  {
    stage: 'Платформенная база',
    title: 'CatalogCore / мастер-данные',
    text: 'Мастер-каталог, цены, остатки, характеристики, datasheet и история замен станут надежным источником для всех продуктов.',
  },
  {
    stage: 'Входной продукт',
    title: 'Аудит товарных данных',
    text: 'Быстрый аудит выгрузки из 1С/ERP/CRM/Excel: дубли, неполные карточки, расхождения цен, остатков и потенциальные потери.',
  },
];

export default function PortalPage() {
  const { user } = useAuth();
  const displayName = user
    ? [user.first_name, user.last_name].filter(Boolean).join(' ') || user.email
    : 'Demo user';

  return (
    <div className="portal-page" style={styles.root}>
      <section className="portal-hero" style={styles.hero}>
        <div style={styles.heroContent}>
          <div style={styles.eyebrow}>Платформа Retail</div>
          <h1 style={styles.title}>Решения для контроля бизнеса</h1>
          <p style={styles.subtitle}>
            Отдельные прикладные решения для закупочных отклонений, подбора технических аналогов
            и защиты чистой прибыли в рознице.
          </p>
          <div style={styles.heroActions}>
            <Link to="/payguard" style={{ ...styles.productAction, color: '#50473f', borderColor: '#c9beb2', background: '#f3eee8', boxShadow: 'inset 4px 0 0 #71665d' }}>
              <span style={styles.actionCode}>PG</span>
              Контроль закупочных рисков
            </Link>
            <Link to="/cross-reference" style={{ ...styles.productAction, color: '#365941', borderColor: '#a7cca0', background: '#eef7ec', boxShadow: 'inset 4px 0 0 #4d7c5b' }}>
              <span style={styles.actionCode}>IA</span>
              Открыть подбор аналогов
            </Link>
            <Link to="/profitguard" style={{ ...styles.productAction, color: '#344258', borderColor: '#aebbd0', background: '#eef2f8', boxShadow: 'inset 4px 0 0 #596b8f' }}>
              <span style={styles.actionCode}>KP</span>
              Открыть контроль прибыли
            </Link>
            <Link to="/shop" style={{ ...styles.productAction, color: '#2c5875', borderColor: '#a7cfdf', background: '#eaf6fb', boxShadow: 'inset 4px 0 0 #3f7ea6' }}>
              <span style={styles.actionCode}>KT</span>
              Карточки товаров
            </Link>
          </div>
        </div>
        <div style={styles.heroPanel} aria-label="Платформенный цикл">
          <div style={styles.userLine}>
            <span style={styles.userAvatar}>{displayName.charAt(0).toUpperCase()}</span>
          <span>
            <strong>{displayName}</strong>
            <span style={styles.userRole}>Демо-пространство прикладных решений</span>
          </span>
          </div>
          <div style={styles.cycle}>
            {cycleSteps.map((step, index) => (
              <div key={step} style={styles.cycleStep}>
                <span style={styles.cycleIndex}>{index + 1}</span>
                <span>{step}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      <section style={styles.section}>
        <div style={styles.sectionHeader}>
          <div>
          <h2 style={styles.sectionTitle}>Решения</h2>
            <p style={styles.sectionText}>Каждый продукт представлен как самостоятельная витрина для своего заказчика и сценария.</p>
          </div>
        </div>
        <div className="portal-product-grid" style={styles.productGrid}>
          {portalProducts.map((zone) => (
            <Link
              key={zone.title}
              to={zone.path}
              style={{
                ...styles.productCard,
                borderColor: '#dbe3ef',
                borderTopColor: zone.accent,
              }}
            >
              <div style={styles.productTopLine}>
                <span style={{ ...styles.productMark, background: zone.accent }} />
                <span style={{ ...styles.productLabel, color: zone.accent }}>{zone.eyebrow}</span>
              </div>
              <h3 style={styles.productTitle}>{zone.title}</h3>
              <p style={styles.productDescription}>{zone.promise}</p>
              <div style={styles.proofLine}>{zone.subtitle}</div>
              <div style={styles.metricRow}>
                {zone.metrics.slice(0, 3).map((metric) => (
                  <span key={metric.label} style={styles.metricPill}>
                    {metric.label}
                  </span>
                ))}
              </div>
            </Link>
          ))}
        </div>
      </section>

      <section style={styles.scenarioPanel}>
        <div style={styles.roadmapHeader}>
          <div>
            <div style={styles.eyebrow}>Дорожная карта платформы</div>
            <h2 style={styles.sectionTitle}>Как продукты превращаются в платформу</h2>
            <p style={styles.sectionText}>
              Карточки товаров уже добавлены как прикладной раздел. CatalogCore останется будущим слоем данных, который сделает текущие решения точнее и устойчивее.
            </p>
          </div>
          <div style={styles.roadmapBadge}>
            CatalogCore: следующий слой
            <span style={styles.infoHint} title={catalogCoreHint} aria-label={catalogCoreHint}>
              ?
            </span>
          </div>
        </div>
        <div className="portal-roadmap-grid" style={styles.roadmapGrid}>
          {roadmapSteps.map((step, index) => (
            <div key={step.title} style={styles.roadmapStep}>
              <div style={styles.roadmapTop}>
                <span style={styles.roadmapIndex}>{index + 1}</span>
                <span style={styles.roadmapStage}>{step.stage}</span>
              </div>
              <strong>{step.title}</strong>
              <span>{step.text}</span>
            </div>
          ))}
        </div>
      </section>

      <section style={styles.scenarioPanel}>
        <h2 style={styles.sectionTitle}>Демо-сценарии</h2>
        <div style={styles.scenarioList}>
          {demoScenarios.map((scenario) => (
            <Link key={scenario.title} to={scenario.href} style={styles.scenarioItem}>
              <span style={styles.scenarioZone}>{scenario.zone}</span>
              <span style={styles.scenarioBody}>
                <strong>{scenario.title}</strong>
                <span>{scenario.description}</span>
              </span>
            </Link>
          ))}
        </div>
      </section>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  root: {
    display: 'flex',
    flexDirection: 'column',
    gap: 24,
    width: '100%',
    maxWidth: 'none',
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
    marginBottom: 12,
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
    maxWidth: 820,
    color: '#475569',
    fontSize: 15,
    lineHeight: 1.7,
    margin: 0,
  },
  heroActions: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 12,
    marginTop: 24,
  },
  productAction: {
    width: 224,
    minHeight: 42,
    borderRadius: 8,
    border: '1px solid #cbd5e1',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    gap: 8,
    padding: '0 18px',
    fontWeight: 700,
  },
  actionCode: {
    minWidth: 26,
    minHeight: 22,
    borderRadius: 6,
    background: 'rgba(255, 255, 255, 0.58)',
    border: '1px solid rgba(15, 23, 42, 0.08)',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: 12,
    fontWeight: 850,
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
  userLine: {
    display: 'flex',
    alignItems: 'center',
    gap: 12,
  },
  userAvatar: {
    width: 42,
    height: 42,
    borderRadius: 8,
    background: '#2563eb',
    color: '#fff',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontWeight: 800,
  },
  userRole: {
    display: 'block',
    color: '#94a3b8',
    fontSize: 12,
    marginTop: 2,
  },
  cycle: {
    display: 'grid',
    gap: 10,
  },
  cycleStep: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
    minHeight: 46,
    border: '1px solid rgba(148, 163, 184, 0.28)',
    borderRadius: 8,
    padding: '10px 12px',
    background: 'rgba(15, 23, 42, 0.55)',
    fontWeight: 650,
  },
  cycleIndex: {
    width: 24,
    height: 24,
    borderRadius: 6,
    background: '#e0f2fe',
    color: '#075985',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: 12,
    fontWeight: 800,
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
  productGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
    gap: 14,
  },
  productCard: {
    minHeight: 230,
    border: '1px solid',
    borderTop: '4px solid',
    borderRadius: 8,
    padding: 16,
    display: 'flex',
    flexDirection: 'column',
    gap: 10,
    color: '#0f172a',
    background: '#ffffff',
  },
  productTopLine: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
  },
  productMark: {
    width: 10,
    height: 10,
    borderRadius: 3,
    flexShrink: 0,
  },
  productLabel: {
    fontSize: 11,
    fontWeight: 800,
    textTransform: 'uppercase',
  },
  productTitle: {
    fontSize: 23,
    lineHeight: 1,
    margin: 0,
  },
  productDescription: {
    color: '#475569',
    lineHeight: 1.55,
    margin: 0,
    flex: 1,
  },
  proofLine: {
    color: '#0f172a',
    fontSize: 12,
    fontWeight: 750,
    padding: '8px 0',
    borderTop: '1px solid rgba(15, 23, 42, 0.1)',
    borderBottom: '1px solid rgba(15, 23, 42, 0.1)',
  },
  metricRow: {
    display: 'flex',
    flexWrap: 'wrap',
    gap: 6,
  },
  metricPill: {
    display: 'inline-flex',
    alignItems: 'center',
    minHeight: 24,
    borderRadius: 6,
    background: 'rgba(255, 255, 255, 0.72)',
    border: '1px solid rgba(15, 23, 42, 0.08)',
    padding: '0 8px',
    color: '#334155',
    fontSize: 12,
    fontWeight: 650,
  },
  scenarioPanel: {
    border: '1px solid #cbd5e1',
    borderRadius: 8,
    background: '#fff',
    padding: 22,
    minHeight: 230,
  },
  roadmapHeader: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 16,
    marginBottom: 16,
  },
  roadmapBadge: {
    minHeight: 34,
    borderRadius: 8,
    border: '1px solid #cbd5e1',
    background: '#f8fafc',
    color: '#334155',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '0 12px',
    fontSize: 12,
    fontWeight: 800,
    whiteSpace: 'nowrap',
    gap: 8,
  },
  infoHint: {
    width: 18,
    height: 18,
    borderRadius: 999,
    border: '1px solid #bfdbfe',
    background: '#eff6ff',
    color: '#1d4ed8',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: 12,
    fontWeight: 850,
    cursor: 'help',
  },
  roadmapGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
    gap: 10,
  },
  roadmapStep: {
    minHeight: 150,
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#f8fafc',
    padding: 14,
    display: 'grid',
    alignContent: 'start',
    gap: 9,
    color: '#475569',
    lineHeight: 1.45,
  },
  roadmapTop: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
  },
  roadmapIndex: {
    width: 24,
    height: 24,
    borderRadius: 6,
    background: '#0f172a',
    color: '#fff',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: 12,
    fontWeight: 850,
    flexShrink: 0,
  },
  roadmapStage: {
    color: '#2563eb',
    fontSize: 11,
    fontWeight: 850,
    textTransform: 'uppercase',
  },
  scenarioList: {
    display: 'grid',
    gap: 10,
  },
  scenarioItem: {
    display: 'grid',
    gridTemplateColumns: '72px minmax(0, 1fr)',
    gap: 12,
    alignItems: 'center',
    minHeight: 78,
    padding: 12,
    borderRadius: 8,
    border: '1px solid #e2e8f0',
    color: '#0f172a',
  },
  scenarioZone: {
    minHeight: 36,
    borderRadius: 7,
    background: '#f1f5f9',
    color: '#334155',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontWeight: 800,
  },
  scenarioBody: {
    display: 'flex',
    flexDirection: 'column',
    gap: 4,
    color: '#64748b',
    lineHeight: 1.45,
  },
};
