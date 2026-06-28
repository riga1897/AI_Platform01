import { Link } from 'react-router-dom';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { ZonePageHero } from '../../components/ZonePageHero';
import { DEMO_PLATFORM_MODULES, DEMO_PLATFORM_TENANTS } from './demoData';

export default function PlatformHomePage() {
  const activeTenants = DEMO_PLATFORM_TENANTS.filter((t) => t.status !== 'Заблокирован').length;
  const enabledMods = DEMO_PLATFORM_MODULES.filter((m) => m.enabled).length;

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
      <ZonePageHero
        zone="platform"
        eyebrow="Консоль владельца продукта"
        title="Управление платформой"
        subtitle="Демо-режим SaaS: клиенты, модули и лимиты показаны на фронтенде без реальной изоляции арендаторов в API — для презентаций инвесторам и партнёрам."
      >
        <Link to="/platform/tenants" style={{ textDecoration: 'none' }}>
          <Button variant="primary">Клиенты платформы</Button>
        </Link>
        <Link to="/platform/billing" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Тарифы и оплата</Button>
        </Link>
        <Link to="/platform/branding" style={{ textDecoration: 'none' }}>
          <Button variant="ghost">Брендирование</Button>
        </Link>
      </ZonePageHero>
      <div>
        <span
          style={{
            display: 'inline-block',
            padding: '4px 10px',
            borderRadius: 999,
            background: '#ede9fe',
            color: '#5b21b6',
            fontSize: 12,
            fontWeight: 700,
          }}
        >
          Готово к SaaS · демо-данные
        </span>
      </div>

      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 14 }}>
        <Card title="Клиенты платформы">
          <p style={{ margin: '0 0 10px', color: '#64748b', fontSize: 14 }}>Активные и пробные арендаторы.</p>
          <div style={{ fontSize: 28, fontWeight: 800, color: '#4c1d95' }}>{activeTenants}</div>
          <Link to="/platform/tenants" style={{ marginTop: 12, display: 'inline-block' }}>
            <Button variant="secondary">Открыть клиентов</Button>
          </Link>
        </Card>
        <Card title="Модули по тарифам">
          <p style={{ margin: '0 0 10px', color: '#64748b', fontSize: 14 }}>Включённые витринные модули.</p>
          <div style={{ fontSize: 28, fontWeight: 800, color: '#4c1d95' }}>{enabledMods}</div>
          <Link to="/platform/modules" style={{ marginTop: 12, display: 'inline-block' }}>
            <Button variant="secondary">Настроить модули</Button>
          </Link>
        </Card>
        <Card title="AI и лимиты">
          <p style={{ margin: '0 0 10px', color: '#64748b', fontSize: 14 }}>Суммарный расход AI-запросов (демо).</p>
          <div style={{ fontSize: 28, fontWeight: 800, color: '#4c1d95' }}>
            {DEMO_PLATFORM_TENANTS.reduce((s, t) => s + t.aiRequestsUsedMonthly, 0).toLocaleString('ru-RU')}
          </div>
          <Link to="/platform/usage" style={{ marginTop: 12, display: 'inline-block' }}>
            <Button variant="secondary">Потребление AI</Button>
          </Link>
        </Card>
      </div>

      <Card title="С чего начать демонстрацию">
        <ul style={{ margin: 0, paddingLeft: 18, color: '#334155', lineHeight: 1.6 }}>
          <li>Покажите B2C-витрину и AI-консультанта на карточке товара.</li>
          <li>Перейдите в B2B-портал: заявки RFQ и каталог поставщиков.</li>
          <li>Откройте операционную панель: сеть, склад, маркетплейсы.</li>
          <li>Здесь, в платформе — тарифы, модули и брендирование White Label.</li>
        </ul>
      </Card>
    </div>
  );
}
