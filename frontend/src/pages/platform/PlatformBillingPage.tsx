import { Link } from 'react-router-dom';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { ZonePageHero } from '../../components/ZonePageHero';
import { featureFlags } from '../../config/featureFlags';

export default function PlatformBillingPage() {
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <ZonePageHero
        zone="platform"
        eyebrow="Биллинг"
        title="Оплата подписки платформы"
        subtitle="Сценарии для РФ и B2B: СБП, карта и счёт без реальных провайдеров в этом демо. Кнопки иллюстрируют воронку продаж SaaS."
      >
        <Link to="/platform/usage" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Лимиты и AI</Button>
        </Link>
        <Link to="/platform/tenants" style={{ textDecoration: 'none' }}>
          <Button variant="ghost">Клиенты</Button>
        </Link>
      </ZonePageHero>
      <Card title="Оплата подписки (витрина)">
        <p style={{ marginTop: 0, color: '#64748b' }}>
          СБП — приоритетный сценарий для РФ. Реальные провайдеры подключаются через .env и backend{' '}
          <code>payments</code> без ключей в репозитории.
        </p>
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10 }}>
          {featureFlags.sbp && (
            <Button variant="primary">Оплатить через СБП (демо)</Button>
          )}
          <Button variant="secondary">Банковская карта (подготовка)</Button>
          <Button variant="secondary">Счёт для юрлица</Button>
        </div>
        <p style={{ fontSize: 12, color: '#94a3b8', marginBottom: 0 }}>
          ЮKassa / Т-Банк / CloudPayments — флаги VITE_ENABLE_* и backend ENABLE_* (по умолчанию выкл.).
        </p>
      </Card>
      <Card title="История платежей">
        <p style={{ color: '#64748b', marginTop: 0 }}>Пока нет записей — placeholder для демо-презентации.</p>
      </Card>
    </div>
  );
}
