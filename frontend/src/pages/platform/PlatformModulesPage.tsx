import { Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { ZonePageHero } from '../../components/ZonePageHero';
import { DEMO_PLATFORM_MODULES } from './demoData';
import { featureFlags } from '../../config/featureFlags';

export default function PlatformModulesPage() {
  const interactiveDemo = featureFlags.demoMode || featureFlags.platformAdmin;

  const handleModuleAction = (moduleTitle: string, enabled: boolean) => {
    if (enabled) {
      toast.success(`Открываем настройки модуля «${moduleTitle}» (демо).`);
      return;
    }
    toast(`Модуль «${moduleTitle}» добавлен в список подключения (демо).`, {
      icon: '🧩',
    });
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
      <ZonePageHero
        zone="platform"
        eyebrow="Монетизация"
        title="Модули и тарифные планы"
        subtitle="Включение функций будет синхронизировано с подпиской. Сейчас карточки показывают продуктовую логику upsell без записи в API."
      >
        <Link to="/platform/billing" style={{ textDecoration: 'none' }}>
          <Button variant="primary">Оплата и счета</Button>
        </Link>
        <Link to="/platform/tenants" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Список клиентов</Button>
        </Link>
      </ZonePageHero>
      <Card title="Модули SaaS (демо)">
        <p style={{ marginTop: 0, color: '#64748b' }}>
          Включение модулей на backend будет завязано на тариф. Сейчас — только визуализация для продажи
          платформы.
        </p>
        <div style={{ display: 'grid', gap: 12 }}>
          {DEMO_PLATFORM_MODULES.map((m) => (
            <div
              key={m.key}
              style={{
                border: '1px solid #e9d5ff',
                borderRadius: 12,
                padding: 14,
                display: 'flex',
                justifyContent: 'space-between',
                gap: 12,
                flexWrap: 'wrap',
                background: m.enabled ? '#faf5ff' : '#fff',
              }}
            >
              <div style={{ flex: '1 1 240px' }}>
                <div style={{ fontWeight: 700, color: '#1e1b4b' }}>{m.titleRu}</div>
                <div style={{ color: '#64748b', fontSize: 13, marginTop: 6 }}>{m.descriptionRu}</div>
                <div style={{ marginTop: 8, fontSize: 12, color: '#7c3aed' }}>
                  Тариф: {m.planRequired}
                </div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                <span
                  style={{
                    padding: '4px 10px',
                    borderRadius: 999,
                    fontSize: 12,
                    fontWeight: 700,
                    background: m.enabled ? '#dcfce7' : '#f1f5f9',
                    color: m.enabled ? '#166534' : '#64748b',
                  }}
                >
                  {m.enabled ? 'Подключён' : 'Доступен по тарифу'}
                </span>
                <Button
                  variant="secondary"
                  disabled={!interactiveDemo && !m.enabled}
                  onClick={() => handleModuleAction(m.titleRu, m.enabled)}
                  data-testid={`platform-module-cta-${m.key}`}
                >
                  {m.enabled ? 'Настроить' : 'Подключить модуль'}
                </Button>
              </div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
