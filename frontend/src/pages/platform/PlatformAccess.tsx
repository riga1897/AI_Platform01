import { lazy, Suspense } from 'react';
import { Link } from 'react-router-dom';
import { featureFlags } from '../../config/featureFlags';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { ZonePageHero } from '../../components/ZonePageHero';

const PlatformShell = lazy(() => import('./PlatformShell'));

/**
 * Раздел платформы показывается, если включён любой из флагов витрины (env VITE_*).
 */
export default function PlatformAccess() {
  const allowed =
    featureFlags.platformAdmin || featureFlags.saasModules || featureFlags.demoMode;
  if (!allowed) {
    return (
      <div data-testid="platform-unavailable" style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
        <ZonePageHero
          zone="platform"
          eyebrow="Платформа SaaS"
          title="Раздел платформы пока недоступен"
          subtitle="Функции SaaS-консоли будут доступны позже. Вы остаетесь в зоне /platform и можете вернуться в другие решения через переключатель."
        >
          <Link to="/shop" style={{ textDecoration: 'none' }}>
            <Button variant="primary">Открыть B2C-магазин</Button>
          </Link>
          <Link to="/ops/dashboard" style={{ textDecoration: 'none' }}>
            <Button variant="ghost">Открыть Операционную панель</Button>
          </Link>
        </ZonePageHero>
      </div>
    );
  }
  return (
    <Suspense fallback={null}>
      <PlatformShell />
    </Suspense>
  );
}
