import type { CSSProperties } from 'react';
import { Link } from 'react-router-dom';

const pipelineSteps = [
  {
    number: '01',
    title: 'Предварительная проверка безопасности',
    role: 'Агент защиты и управления',
    text: 'Проверяет входящий запрос, права, тематику, признаки prompt injection и допустимые инструменты.',
  },
  {
    number: '02',
    title: 'Intake',
    role: 'Аналитик входящего запроса',
    text: 'Превращает сырой запрос в структурированную задачу: цель, данные, ограничения и недостающие поля.',
  },
  {
    number: '03',
    title: 'Планирование',
    role: 'Сценарий / стратегия / подбор',
    text: 'Строит рабочую гипотезу, подбирает данные, кандидатов или риск-кейсы внутри текущего продукта.',
  },
  {
    number: '04',
    title: 'Критики',
    role: 'Совместимость / финансы / операции',
    text: 'Не придумывают новое решение, а проверяют совместимость, деньги, операционную готовность и возвращают на доработку.',
  },
  {
    number: '05',
    title: 'Доказательства',
    role: 'Агент доказательств и источников',
    text: 'Отмечает источники, confidence, неподтвержденные выводы и риск галлюцинаций.',
  },
  {
    number: '06',
    title: 'Сводка',
    role: 'Финальный синтезатор',
    text: 'Собирает только проверенные выводы в понятный результат, следующий шаг и пакет действий.',
  },
  {
    number: '07',
    title: 'Финальная проверка безопасности',
    role: 'Агент защиты и управления',
    text: 'Финально проверяет ответ на утечки данных, небезопасные советы, секреты, PII и нарушение политики.',
  },
  {
    number: '08',
    title: 'Обучение',
    role: 'Агент памяти и обучения',
    text: 'После выполнения сохраняет только безопасные паттерны: успешные сценарии, ошибки критиков и подсказки для улучшения.',
  },
];

const securityLayers = [
  ['Безопасность входа', 'инъекция промпта, обход ограничений, запросы не по теме, опасные тематики'],
  ['Доступ и права', 'RBAC/ABAC, границы клиента, права на действия и инструменты'],
  ['Безопасность RAG', 'ACL документов, изоляция пространств, защита от отравления контекста'],
  ['Защита выполнения', 'rate-limit, поиск аномалий, sandbox и аварийный стоп'],
  ['Безопасность ответа', 'утечки PII/секретов, небезопасные советы, галлюцинации и проверка политик'],
  ['Аудит и соответствие', 'lineage, неизменяемый журнал, трассировка решений и правила хранения'],
];

const productRoutes = [
  {
    title: 'PayGuard',
    href: '/payguard',
    text: 'Проверка закупочного документа: контрольная цена, риск, рекомендация до оплаты и сводка по всему документу.',
  },
  {
    title: 'AI-инженер аналогов',
    href: '/cross-reference',
    text: 'Подбор аналогов: datasheet-доказательства, инженерные ограничения, цена и сводка рекомендаций по запросу.',
  },
  {
    title: 'ProfitGuard',
    href: '/profitguard',
    text: 'Контроль прибыли: продажи, промо, возвраты, утечки маржи и пакет действий по периоду.',
  },
];

const mvpItems = [
  'Видимая схема ролей и контрольных точек AI pipeline.',
  'Агент защиты как первый и последний слой проверки.',
  'Решения allow / sanitize / block / escalate как целевая модель.',
  'Lineage и risk score как обязательная часть будущего результата.',
];

const nextLayerItems = [
  'Production policy engine и полноценные RBAC/ABAC-проверки.',
  'RAG isolation, document-level ACL и защита от context poisoning.',
  'Document ingestion: загрузка файлов, OCR, парсинг таблиц и вложений.',
  'Очереди, retry, rollback, audit storage и внешние действия в CRM/ERP.',
];

export default function AIPipelinePage() {
  return (
    <div className="ai-pipeline-page" style={styles.root}>
      <section className="ai-pipeline-hero" style={styles.hero}>
        <div style={styles.heroMain}>
          <div style={styles.eyebrow}>MVP-слой управления AI</div>
          <h1 style={styles.title}>AI Pipeline + Агент защиты</h1>
          <p style={styles.subtitle}>
            Демонстрационный контур показывает, как три продукта могут работать не как набор отдельных промптов,
            а как управляемая цепочка ролей, проверок, критиков, доказательств и безопасного финального ответа.
          </p>
        </div>
        <div style={styles.darkPanel}>
          <strong>Граница MVP</strong>
          <div style={styles.darkList}>
            <div style={styles.darkItem}>Показываем роли, маршрут и правила</div>
            <div style={styles.darkItem}>Не делаем production security gateway</div>
            <div style={styles.darkItem}>Не подключаем реальные файлы и внешние системы</div>
            <div style={styles.darkItem}>Фиксируем архитектуру для следующего слоя</div>
          </div>
        </div>
      </section>

      <section className="ai-pipeline-metrics" style={styles.metrics}>
        <Metric value="8" label="ключевых ролей в цепочке" />
        <Metric value="2" label="точки проверки безопасности" />
        <Metric value="3" label="продукта подключаются к контуру" />
        <Metric value="0" label="скрытых внешних действий в MVP" />
      </section>

      <section style={styles.panel}>
        <div style={styles.sectionHeader}>
          <div>
            <div style={styles.eyebrow}>Routing policy</div>
            <h2 style={styles.sectionTitle}>Порядок обработки запроса</h2>
          </div>
          <div style={styles.statusPill}>Управляемый возврат на доработку</div>
        </div>
        <div className="ai-pipeline-steps" style={styles.pipelineGrid}>
          {pipelineSteps.map((step) => (
            <article key={step.number} style={styles.pipelineCard}>
              <span style={styles.stepNumber}>{step.number}</span>
              <h3 style={styles.cardTitle}>{step.title}</h3>
              <strong style={styles.role}>{step.role}</strong>
              <p style={styles.cardText}>{step.text}</p>
            </article>
          ))}
        </div>
      </section>

      <section className="ai-pipeline-two-column" style={styles.twoColumn}>
        <div style={styles.panel}>
          <div style={styles.eyebrow}>Агент защиты и управления</div>
          <h2 style={styles.sectionTitle}>Что проверяет агент защиты</h2>
          <div style={styles.layerList}>
            {securityLayers.map(([title, text]) => (
              <div key={title} style={styles.layerItem}>
                <strong>{title}</strong>
                <span>{text}</span>
              </div>
            ))}
          </div>
        </div>

        <div style={styles.panel}>
          <div style={styles.eyebrow}>Маршрутизация продуктов</div>
          <h2 style={styles.sectionTitle}>Как это ложится на продукты</h2>
          <div style={styles.productList}>
            {productRoutes.map((product) => (
              <Link key={product.href} to={product.href} style={styles.productItem}>
                <strong>{product.title}</strong>
                <span>{product.text}</span>
              </Link>
            ))}
          </div>
        </div>
      </section>

      <section className="ai-pipeline-two-column" style={styles.twoColumn}>
        <div style={styles.panel}>
          <div style={styles.eyebrow}>Входит в MVP</div>
          <h2 style={styles.sectionTitle}>Что делаем сейчас</h2>
          <List items={mvpItems} tone="#2563eb" />
        </div>
        <div style={styles.panel}>
          <div style={styles.eyebrow}>Следующий слой</div>
          <h2 style={styles.sectionTitle}>Что не раздуваем сейчас</h2>
          <List items={nextLayerItems} tone="#64748b" />
        </div>
      </section>
    </div>
  );
}

function Metric({ value, label }: { value: string; label: string }) {
  return (
    <div style={styles.metricCard}>
      <strong style={styles.metricValue}>{value}</strong>
      <span style={styles.metricLabel}>{label}</span>
    </div>
  );
}

function List({ items, tone }: { items: string[]; tone: string }) {
  return (
    <div style={styles.checkList}>
      {items.map((item) => (
        <div key={item} style={styles.checkItem}>
          <span style={{ ...styles.checkMark, borderColor: tone }} />
          <span>{item}</span>
        </div>
      ))}
    </div>
  );
}

const styles: Record<string, CSSProperties> = {
  root: {
    display: 'flex',
    flexDirection: 'column',
    gap: 18,
    width: '100%',
  },
  hero: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1.7fr) minmax(320px, 0.75fr)',
    gap: 16,
    alignItems: 'stretch',
  },
  heroMain: {
    minHeight: 300,
    border: '1px solid #cbd5e1',
    borderRadius: 8,
    background: '#ffffff',
    padding: 30,
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'center',
  },
  eyebrow: {
    color: '#2563eb',
    fontSize: 12,
    fontWeight: 850,
    textTransform: 'uppercase',
    letterSpacing: '0.08em',
    marginBottom: 10,
  },
  title: {
    color: '#0f172a',
    fontSize: 36,
    lineHeight: 1.1,
    margin: '0 0 14px',
  },
  subtitle: {
    maxWidth: 840,
    color: '#475569',
    fontSize: 15,
    lineHeight: 1.7,
    margin: 0,
  },
  darkPanel: {
    border: '1px solid #1e293b',
    borderRadius: 8,
    background: '#0f172a',
    color: '#e2e8f0',
    padding: 22,
    display: 'flex',
    flexDirection: 'column',
    justifyContent: 'space-between',
    gap: 18,
  },
  darkList: {
    display: 'grid',
    gap: 9,
  },
  darkItem: {
    minHeight: 42,
    border: '1px solid rgba(148, 163, 184, 0.28)',
    borderRadius: 8,
    display: 'flex',
    alignItems: 'center',
    padding: '8px 10px',
    fontWeight: 750,
  },
  metrics: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
    gap: 12,
  },
  metricCard: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#fff',
    padding: 18,
  },
  metricValue: {
    display: 'block',
    color: '#2563eb',
    fontSize: 28,
    lineHeight: 1,
    marginBottom: 8,
  },
  metricLabel: {
    color: '#64748b',
    fontSize: 12,
  },
  panel: {
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#fff',
    padding: 20,
  },
  sectionHeader: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 16,
    marginBottom: 16,
  },
  sectionTitle: {
    color: '#0f172a',
    fontSize: 22,
    lineHeight: 1.2,
    margin: 0,
  },
  statusPill: {
    color: '#64748b',
    fontSize: 12,
    fontWeight: 750,
    lineHeight: 1.4,
    paddingTop: 3,
    textAlign: 'right',
    whiteSpace: 'nowrap',
  },
  pipelineGrid: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, minmax(0, 1fr))',
    gap: 10,
  },
  pipelineCard: {
    minHeight: 190,
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#f8fafc',
    padding: 14,
    display: 'flex',
    flexDirection: 'column',
    gap: 8,
  },
  stepNumber: {
    width: 34,
    height: 28,
    borderRadius: 7,
    background: '#0f172a',
    color: '#fff',
    display: 'inline-flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: 12,
    fontWeight: 850,
  },
  cardTitle: {
    color: '#0f172a',
    fontSize: 17,
    lineHeight: 1.2,
    margin: 0,
  },
  role: {
    color: '#2563eb',
    fontSize: 12,
  },
  cardText: {
    color: '#475569',
    lineHeight: 1.55,
    margin: 0,
  },
  twoColumn: {
    display: 'grid',
    gridTemplateColumns: 'minmax(0, 1fr) minmax(0, 1fr)',
    gap: 16,
  },
  layerList: {
    display: 'grid',
    gap: 10,
  },
  layerItem: {
    display: 'grid',
    gap: 4,
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 12,
    color: '#64748b',
  },
  productList: {
    display: 'grid',
    gap: 10,
  },
  productItem: {
    display: 'grid',
    gap: 5,
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    padding: 13,
    color: '#475569',
  },
  checkList: {
    display: 'grid',
    gap: 11,
  },
  checkItem: {
    display: 'grid',
    gridTemplateColumns: '18px minmax(0, 1fr)',
    gap: 10,
    alignItems: 'start',
    color: '#475569',
    lineHeight: 1.55,
  },
  checkMark: {
    width: 14,
    height: 14,
    border: '3px solid',
    borderRadius: 5,
    marginTop: 3,
  },
};
