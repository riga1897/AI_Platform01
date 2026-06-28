import { useBrokerHealth, BrokerStatus } from '../hooks/useBrokerHealth';

interface Props {
  isAdminOrEmployee: boolean;
}

const BANNER_STYLES: Record<string, React.CSSProperties> = {
  degraded: {
    background: '#fef9c3',
    borderBottom: '1px solid #fde047',
    color: '#713f12',
  },
  error: {
    background: '#fee2e2',
    borderBottom: '1px solid #fca5a5',
    color: '#7f1d1d',
  },
};

const ICONS: Record<string, string> = {
  degraded: '⚠️',
  error: '🔴',
};

const MESSAGES: Record<string, string> = {
  degraded:
    'Фоновые задачи работают в режиме SQLAlchemy-брокера (замедлен). Рекомендуется переключить на Redis.',
  error: 'Брокер фоновых задач недоступен. Фоновые операции могут не выполняться.',
};

function getBannerStatus(status: BrokerStatus): 'degraded' | 'error' | null {
  if (status === 'degraded') return 'degraded';
  if (status === 'error') return 'error';
  return null;
}

export default function BrokerHealthBanner({ isAdminOrEmployee }: Props) {
  const health = useBrokerHealth(isAdminOrEmployee);

  if (!isAdminOrEmployee || health.loading) return null;

  const level = getBannerStatus(health.status);
  if (!level) return null;

  const message = health.detail ?? MESSAGES[level];

  return (
    <div
      data-testid="broker-health-banner"
      data-status={level}
      style={{
        display: 'flex',
        alignItems: 'center',
        gap: 8,
        padding: '6px 24px',
        fontSize: 13,
        fontWeight: 500,
        ...BANNER_STYLES[level],
      }}
    >
      <span aria-hidden="true">{ICONS[level]}</span>
      <span data-testid="broker-health-message">{message}</span>
    </div>
  );
}
