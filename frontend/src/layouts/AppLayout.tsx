import { useEffect, useState, type CSSProperties, type MouseEvent as ReactMouseEvent } from 'react';
import { Outlet, NavLink, useNavigate, useLocation } from 'react-router-dom';
import { useAuth } from '../auth/AuthContext';
import toast from 'react-hot-toast';
import api from '../api/client';
import { pathnameToContext } from '../components/aiChatContext';
import { ProductPageProvider } from '../shop/ProductPageContext';
import { buildNavGroups, AnyNavItem, isUserAdminOrEmployee } from './navHelpers';
import { useRagEnabled } from './useRagEnabled';
import { AIChatWidgetWithProduct } from '../components/AIChatWidgetWithProduct';
import BrokerHealthBanner from '../components/BrokerHealthBanner';
import { detectUiZone, type UiZone, zoneMeta, zoneNavTokens } from './zoneTheme';
import { featureFlags } from '../config/featureFlags';

type AppLayoutProps = {
  zone?: UiZone;
};

type ConsentProfile = {
  consent_date: string | null;
};

const SIDEBAR_WIDTH_KEY = 'en_sidebar_width';
const SIDEBAR_MIN_WIDTH = 144;
const SIDEBAR_MAX_WIDTH = 300;
const SIDEBAR_DEFAULT_WIDTH = 188;

function readSidebarWidth(): number {
  try {
    const stored = Number(localStorage.getItem(SIDEBAR_WIDTH_KEY));
    if (Number.isFinite(stored)) {
      return Math.min(SIDEBAR_MAX_WIDTH, Math.max(SIDEBAR_MIN_WIDTH, stored));
    }
  } catch {}
  return SIDEBAR_DEFAULT_WIDTH;
}

export default function AppLayout({ zone }: AppLayoutProps) {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [sidebarWidth, setSidebarWidth] = useState(readSidebarWidth);
  const [consentRequired, setConsentRequired] = useState(false);
  const [consentLoading, setConsentLoading] = useState(false);
  const [consentChecked, setConsentChecked] = useState(false);
  const chatContext = pathnameToContext(location.pathname);
  const ragEnabled = useRagEnabled();
  const uiZone = location.pathname === '/' ? 'default' : zone ?? detectUiZone(location.pathname);
  const nav = zoneNavTokens(uiZone);
  const meta = zoneMeta(uiZone);

  useEffect(() => {
    let cancelled = false;
    setConsentRequired(false);
    setConsentChecked(false);

    if (!user) {
      setConsentChecked(true);
      return;
    }

    api.get<ConsentProfile>('/api/v1/me/')
      .then((res) => {
        if (!cancelled) {
          setConsentRequired(!res.data.consent_date);
        }
      })
      .catch(() => {
        if (!cancelled) {
          setConsentRequired(false);
        }
      })
      .finally(() => {
        if (!cancelled) {
          setConsentChecked(true);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [user]);

  const handleLogout = async () => {
    await logout();
    toast.success('Вы вышли из системы');
    navigate('/login');
  };

  const handleAcceptConsent = async () => {
    setConsentLoading(true);
    try {
      await api.post('/api/v1/me/consent/');
      setConsentRequired(false);
      toast.success('Согласие принято');
    } catch {
      toast.error('Ошибка при сохранении согласия');
    } finally {
      setConsentLoading(false);
    }
  };

  const displayName = user
    ? [user.first_name, user.last_name].filter(Boolean).join(' ') || user.email
    : '';

  const startSidebarResize = (event: ReactMouseEvent<HTMLDivElement>) => {
    event.preventDefault();
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';

    const handleMove = (moveEvent: MouseEvent) => {
      const nextWidth = Math.min(SIDEBAR_MAX_WIDTH, Math.max(SIDEBAR_MIN_WIDTH, moveEvent.clientX));
      setSidebarWidth(nextWidth);
      try { localStorage.setItem(SIDEBAR_WIDTH_KEY, String(nextWidth)); } catch {}
    };

    const handleUp = () => {
      document.body.style.cursor = '';
      document.body.style.userSelect = '';
      window.removeEventListener('mousemove', handleMove);
      window.removeEventListener('mouseup', handleUp);
    };

    window.addEventListener('mousemove', handleMove);
    window.addEventListener('mouseup', handleUp);
  };

  const navZoneByTitle = (title: string): string => {
    if (title === 'Решения' || title === 'Продукты') return 'solutions';
    if (title === 'Legacy modules') return 'legacy';
    if (title === 'Магазин' || title === 'Карточки товаров') return 'shop';
    if (title === 'B2B-портал') return 'b2b';
    if (title === 'Операционная панель') return 'ops';
    if (title === 'Управление платформой') return 'platform';
    if (title === 'AI-инструменты') return 'ai';
    return 'shared';
  };

  return (
    <ProductPageProvider>
    <div
      data-zone={uiZone}
      data-active-zone={uiZone}
      style={{
        ...styles.root,
        background: uiZone === 'ops' ? '#0b1220' : uiZone === 'shop' ? '#fffdf8' : '#f8fafc',
      }}
    >
      <aside
        style={{
          ...styles.sidebar,
          width: sidebarWidth,
          background: nav.sidebarBg,
          borderLeft: `4px solid ${nav.accent}`,
        }}
      >
        <div style={{ ...styles.sidebarLogo, borderBottom: `1px solid ${nav.logoDividerColor}` }}>
          <span style={{ fontSize: 22 }}>⚡</span>
          <span style={{ ...styles.sidebarLogoText, color: nav.logoTextColor }}>EN Platform</span>
        </div>
        <nav style={styles.nav} data-active-zone={uiZone}>
          {buildNavGroups(user, ragEnabled, uiZone).map((group) => (
            <div key={group.title} style={{ marginBottom: 10 }} data-nav-zone={navZoneByTitle(group.title)}>
              <div style={{ ...styles.navGroupTitle, color: nav.navGroupColor }}>{group.title}</div>
              {group.items.map((item: AnyNavItem) =>
                'external' in item ? (
                  <a
                    key={item.href}
                    href={item.href}
                    target="_blank"
                    rel="noopener noreferrer"
                    style={{ ...styles.navLink, color: nav.navLinkColor }}
                  >
                    <span style={styles.navIcon}>{item.icon}</span>
                    {item.label}
                  </a>
                ) : (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    style={({ isActive }) => ({
                      ...styles.navLink,
                      color: nav.navLinkColor,
                      ...((group.title === 'Решения' || group.title === 'Продукты'
                        ? item.to === '/'
                          ? location.pathname === '/'
                          : location.pathname === item.to || location.pathname.startsWith(`${item.to}/`)
                        : isActive)
                        ? { background: nav.navLinkActiveBg, color: nav.navLinkActiveColor }
                        : {}),
                    })}
                    data-nav-zone={navZoneByTitle(group.title)}
                  >
                    <span style={styles.navIcon}>{item.icon}</span>
                    {item.label}
                  </NavLink>
                )
              )}
            </div>
          ))}
        </nav>
        <div style={{ ...styles.sidebarFooter, borderTop: `1px solid ${nav.sidebarFooterDividerColor}` }}>
          <div
            style={{
              fontSize: 10,
              color: nav.sidebarFooterTitleColor,
              marginBottom: 4,
              textTransform: 'uppercase',
              letterSpacing: '0.05em',
            }}
          >
            Retail AI
          </div>
          <div style={{ fontSize: 11, color: nav.sidebarFooterSubColor }}>Карточки · PayGuard · Аналоги · Прибыль</div>
        </div>
        <div
          role="separator"
          aria-orientation="vertical"
          aria-label="Изменить ширину навигации"
          title="Потяните, чтобы изменить ширину навигации"
          onMouseDown={startSidebarResize}
          style={styles.sidebarResizeHandle}
        />
      </aside>

      <div style={styles.main}>
        <BrokerHealthBanner isAdminOrEmployee={isUserAdminOrEmployee(user)} />
        <header style={styles.header}>
          <div style={styles.headerLeft}>
            <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
              <span style={styles.headerTitle}>{meta.label}</span>
              <span style={{ fontSize: 11, color: '#64748b', fontWeight: 600 }}>{nav.headerSubtitle}</span>
            </div>
            {featureFlags.demoMode && (
              <span
                style={{
                  marginLeft: 10,
                  padding: '2px 8px',
                  borderRadius: 999,
                  background: '#fef3c7',
                  color: '#92400e',
                  fontSize: 11,
                  fontWeight: 700,
                }}
              >
                Демо
              </span>
            )}
          </div>
          <div style={styles.headerRight}>
            <span style={styles.userBadge}>
              <span style={styles.userAvatar}>
                {displayName.charAt(0).toUpperCase() || 'U'}
              </span>
              <span style={styles.userName}>{displayName}</span>
            </span>
            <button onClick={handleLogout} style={styles.logoutBtn}>
              Выйти
            </button>
          </div>
        </header>

        <main style={styles.content}>
          <Outlet />
        </main>
      </div>

      <AIChatWidgetWithProduct context={chatContext} />
      {consentChecked && consentRequired && (
        <div style={styles.consentOverlay}>
          <div style={styles.consentModal}>
            <div style={styles.consentModalEyebrow}>Согласие 152-ФЗ</div>
            <h2 style={styles.consentModalTitle}>Примите согласие на обработку персональных данных</h2>
            <p style={styles.consentModalText}>
              Для работы в системе необходимо согласие на обработку персональных данных.
              В MVP после принятия вы сможете отозвать его в профиле; для демо аккаунт не блокируется.
            </p>
            <button
              onClick={handleAcceptConsent}
              disabled={consentLoading}
              style={{ ...styles.consentModalButton, opacity: consentLoading ? 0.7 : 1 }}
            >
              {consentLoading ? 'Сохранение...' : 'Принять согласие'}
            </button>
          </div>
        </div>
      )}
    </div>
    </ProductPageProvider>
  );
}

const styles: Record<string, CSSProperties> = {
  root: { display: 'flex', minHeight: '100vh', background: '#f8fafc' },
  sidebar: {
    flexShrink: 0,
    display: 'flex',
    flexDirection: 'column',
    padding: '0 0 16px',
    position: 'sticky',
    top: 0,
    height: '100vh',
    overflow: 'hidden',
  },
  sidebarResizeHandle: {
    position: 'absolute',
    top: 0,
    right: 0,
    width: 8,
    height: '100%',
    cursor: 'col-resize',
    zIndex: 5,
    borderRight: '1px solid rgba(148, 163, 184, 0.25)',
  },
  sidebarLogo: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
    padding: '20px 20px 16px',
    marginBottom: 8,
  },
  sidebarLogoText: { fontWeight: 700, fontSize: 15 },
  nav: { display: 'flex', flexDirection: 'column', padding: '8px 12px', flex: 1, overflowY: 'auto' },
  navGroupTitle: {
    fontSize: 10,
    fontWeight: 700,
    textTransform: 'uppercase',
    letterSpacing: '0.07em',
    padding: '6px 12px 4px',
  },
  navLink: {
    display: 'flex',
    alignItems: 'center',
    gap: 10,
    padding: '8px 12px',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 500,
    transition: 'all 0.15s',
    textDecoration: 'none',
  },
  navIcon: { fontSize: 15, width: 20, textAlign: 'center' },
  sidebarFooter: {
    padding: '12px 20px',
    marginTop: 8,
  },
  main: { flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 },
  header: {
    height: 56,
    background: '#fff',
    borderBottom: '1px solid #e2e8f0',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '0 24px',
    flexShrink: 0,
    boxShadow: '0 1px 3px rgba(0,0,0,0.04)',
  },
  headerLeft: { display: 'flex', alignItems: 'center', gap: 12 },
  headerTitle: { fontSize: 15, fontWeight: 600, color: '#1e293b' },
  headerRight: { display: 'flex', alignItems: 'center', gap: 14 },
  cartBtn: {
    position: 'relative',
    background: '#f1f5f9',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    width: 38,
    height: 38,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
  },
  cartBadge: {
    position: 'absolute',
    top: -4,
    right: -4,
    minWidth: 18,
    height: 18,
    borderRadius: 9,
    background: '#ef4444',
    color: '#fff',
    fontSize: 11,
    fontWeight: 700,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: '0 5px',
    border: '2px solid #fff',
  },
  userBadge: { display: 'flex', alignItems: 'center', gap: 8 },
  userAvatar: {
    width: 32,
    height: 32,
    borderRadius: '50%',
    background: '#2563eb',
    color: '#fff',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: 13,
    fontWeight: 700,
    flexShrink: 0,
  },
  userName: { fontSize: 14, fontWeight: 500, color: '#334155' },
  logoutBtn: {
    padding: '6px 14px',
    background: 'transparent',
    border: '1px solid #e2e8f0',
    borderRadius: 6,
    fontSize: 13,
    color: '#64748b',
    cursor: 'pointer',
    fontWeight: 500,
  },
  content: { flex: 1, padding: 28, overflow: 'auto' },
  consentOverlay: {
    position: 'fixed',
    inset: 0,
    zIndex: 1200,
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    padding: 24,
    background: 'rgba(15, 23, 42, 0.45)',
  },
  consentModal: {
    width: '100%',
    maxWidth: 460,
    background: '#fff',
    borderRadius: 10,
    padding: '26px 28px',
    boxShadow: '0 24px 80px rgba(15, 23, 42, 0.28)',
    border: '1px solid #e2e8f0',
  },
  consentModalEyebrow: {
    fontSize: 11,
    fontWeight: 800,
    letterSpacing: '0.06em',
    textTransform: 'uppercase',
    color: '#2563eb',
    marginBottom: 8,
  },
  consentModalTitle: {
    margin: '0 0 10px',
    fontSize: 20,
    lineHeight: 1.25,
    fontWeight: 800,
    color: '#0f172a',
  },
  consentModalText: {
    margin: '0 0 18px',
    fontSize: 14,
    lineHeight: 1.6,
    color: '#475569',
  },
  consentModalButton: {
    width: '100%',
    padding: '11px 16px',
    border: 'none',
    borderRadius: 8,
    background: '#2563eb',
    color: '#fff',
    fontSize: 14,
    fontWeight: 700,
    cursor: 'pointer',
  },
};
