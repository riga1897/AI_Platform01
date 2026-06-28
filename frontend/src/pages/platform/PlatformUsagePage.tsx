import { Link } from 'react-router-dom';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { ZonePageHero } from '../../components/ZonePageHero';
import { DEMO_PLATFORM_TENANTS } from './demoData';

export default function PlatformUsagePage() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <ZonePageHero
        zone="platform"
        eyebrow="Телеметрия"
        title="Потребление AI и лимиты"
        subtitle="Агрегировано по демо-клиентам. После подключения биллинга и tenant-изоляции цифры будут собираться автоматически."
      >
        <Link to="/platform/billing" style={{ textDecoration: 'none' }}>
          <Button variant="primary">Тарифы</Button>
        </Link>
        <Link to="/platform/modules" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Модули</Button>
        </Link>
      </ZonePageHero>
    <Card title="Использование AI и лимиты (демо)">
      <p style={{ marginTop: 0, color: '#64748b' }}>
        Агрегировано по демо-клиентам. Реальная телеметрия появится при подключении биллинга и tenant-изоляции.
      </p>
      <ul style={{ margin: 0, paddingLeft: 18, color: '#334155', lineHeight: 1.7 }}>
        {DEMO_PLATFORM_TENANTS.map((t) => (
          <li key={t.id}>
            <strong>{t.companyName}</strong> — AI: {t.aiRequestsUsedMonthly.toLocaleString('ru-RU')} из{' '}
            {t.aiRequestsLimitMonthly.toLocaleString('ru-RU')} в месяц; пользователи до {t.userLimit}, SKU до{' '}
            {t.productLimit.toLocaleString('ru-RU')}.
          </li>
        ))}
      </ul>
    </Card>
    </div>
  );
}
