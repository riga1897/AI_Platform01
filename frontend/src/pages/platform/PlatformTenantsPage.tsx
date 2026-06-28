import { Link } from 'react-router-dom';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { ZonePageHero } from '../../components/ZonePageHero';
import { DEMO_PLATFORM_TENANTS } from './demoData';

export default function PlatformTenantsPage() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <ZonePageHero
        zone="platform"
        eyebrow="Арендаторы"
        title="Клиенты платформы"
        subtitle="Таблица демонстрирует, как будет выглядеть учёт компаний, поддоменов и лимитов после включения настоящей multi-tenancy на backend."
      >
        <Link to="/platform/billing" style={{ textDecoration: 'none' }}>
          <Button variant="primary">Тарифы и оплата</Button>
        </Link>
        <Link to="/platform/modules" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Модули</Button>
        </Link>
      </ZonePageHero>
    <Card title="Клиенты платформы (демо)">
      <p style={{ color: '#64748b', marginTop: 0 }}>
        Реальная изоляция данных по tenant — отдельный этап на backend. Здесь — витрина для презентаций.
      </p>
      <div style={{ overflowX: 'auto' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <thead>
            <tr style={{ textAlign: 'left', color: '#64748b' }}>
              <th style={{ padding: '8px 6px' }}>Компания</th>
              <th style={{ padding: '8px 6px' }}>Поддомен</th>
              <th style={{ padding: '8px 6px' }}>Тариф</th>
              <th style={{ padding: '8px 6px' }}>Статус</th>
              <th style={{ padding: '8px 6px' }}>ИИ (из лимита)</th>
            </tr>
          </thead>
          <tbody>
            {DEMO_PLATFORM_TENANTS.map((t) => (
              <tr key={t.id} style={{ borderTop: '1px solid #e2e8f0' }}>
                <td style={{ padding: '10px 6px', fontWeight: 600 }}>{t.companyName}</td>
                <td style={{ padding: '10px 6px' }}>{t.subdomain}</td>
                <td style={{ padding: '10px 6px' }}>{t.plan}</td>
                <td style={{ padding: '10px 6px' }}>{t.status}</td>
                <td style={{ padding: '10px 6px' }}>
                  {t.aiRequestsUsedMonthly.toLocaleString('ru-RU')} /{' '}
                  {t.aiRequestsLimitMonthly.toLocaleString('ru-RU')}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Card>
    </div>
  );
}
