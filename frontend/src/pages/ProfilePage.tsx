import { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import api, { tokenStorage } from '../api/client';
import toast from 'react-hot-toast';
import { Card } from '../components/ui/Card';

interface UserProfile {
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  phone: string;
  account_type: string;
  two_factor_enabled: boolean;
  loyalty_points: number;
  consent_date: string | null;
  data_deletion_requested: boolean;
  organization: number | null;
}

interface Wishlist {
  id: number;
  consent_aggregate_demand: boolean;
}

interface LoginAuditEntry {
  id: number;
  ip_address: string;
  user_agent: string;
  timestamp: string;
  success: boolean;
  failure_reason: string | null;
}

const ACCOUNT_TYPE_LABELS: Record<string, string> = {
  B2C: 'Частный покупатель',
  B2B: 'Бизнес (B2B)',
  EMPLOYEE: 'Сотрудник',
  ADMIN: 'Администратор',
  FRANCHISE: 'Франчайзи',
};

function formatDate(iso: string): string {
  const d = new Date(iso);
  return d.toLocaleString('ru-RU', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function DeleteConfirmModal({
  onConfirm,
  onCancel,
  loading,
}: {
  onConfirm: () => void;
  onCancel: () => void;
  loading: boolean;
}) {
  return (
    <div style={modalStyles.overlay}>
      <div style={modalStyles.box}>
        <h2 style={{ fontSize: 18, fontWeight: 700, color: '#dc2626', marginBottom: 12 }}>
          Запросить удаление аккаунта
        </h2>
        <p style={{ fontSize: 14, color: '#374151', marginBottom: 12, lineHeight: 1.6 }}>
          Вы уверены, что хотите запросить удаление аккаунта? Все ваши персональные данные
          будут удалены в течение <strong>30 дней</strong> в соответствии с 152-ФЗ.
        </p>
        <p style={{ fontSize: 13, color: '#6b7280', marginBottom: 20, lineHeight: 1.6 }}>
          После подтверждения вы получите уведомление, а аккаунт будет заблокирован до завершения процедуры удаления.
        </p>
        <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
          <button onClick={onCancel} disabled={loading} style={modalStyles.btnCancel}>
            Отмена
          </button>
          <button onClick={onConfirm} disabled={loading} style={modalStyles.btnDanger}>
            {loading ? 'Отправка...' : 'Подтвердить удаление'}
          </button>
        </div>
      </div>
    </div>
  );
}

function WithdrawConsentModal({
  onConfirm,
  onCancel,
}: {
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div style={modalStyles.overlay}>
      <div style={modalStyles.box}>
        <h2 style={{ fontSize: 18, fontWeight: 700, color: '#dc2626', marginBottom: 12 }}>
          Отозвать согласие на обработку ПД
        </h2>
        <p style={{ fontSize: 14, color: '#374151', marginBottom: 12, lineHeight: 1.6 }}>
          В реальном сервисе отзыв согласия запускает регламентную процедуру:
          оператор ограничивает обработку персональных данных, проверяет законные основания
          хранения отдельных записей и деактивирует аккаунт, если без согласия работа сервиса невозможна.
        </p>
        <p style={{ fontSize: 13, color: '#6b7280', marginBottom: 20, lineHeight: 1.6 }}>
          В MVP это демонстрационное действие: заявка будет показана как зарегистрированная,
          но аккаунт не заблокируется и данные не будут удалены.
        </p>
        <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
          <button onClick={onCancel} style={modalStyles.btnCancel}>
            Отмена
          </button>
          <button onClick={onConfirm} style={modalStyles.btnDanger}>
            Отозвать согласие
          </button>
        </div>
      </div>
    </div>
  );
}

export default function ProfilePage() {
  const navigate = useNavigate();
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [wishlist, setWishlist] = useState<Wishlist | null>(null);
  const [loginHistory, setLoginHistory] = useState<LoginAuditEntry[]>([]);
  const [loading, setLoading] = useState(true);

  const [form, setForm] = useState({ first_name: '', last_name: '', phone: '' });
  const [formDirty, setFormDirty] = useState(false);
  const [savingProfile, setSavingProfile] = useState(false);

  const [consentLoading, setConsentLoading] = useState(false);
  const [wishlistConsentLoading, setWishlistConsentLoading] = useState(false);

  const [showDeleteModal, setShowDeleteModal] = useState(false);
  const [showWithdrawConsentModal, setShowWithdrawConsentModal] = useState(false);
  const [deletionLoading, setDeletionLoading] = useState(false);

  const [pwForm, setPwForm] = useState({ old_password: '', new_password1: '', new_password2: '' });
  const [pwLoading, setPwLoading] = useState(false);
  const [pwErrors, setPwErrors] = useState<Record<string, string>>({});
  const [showPwForm, setShowPwForm] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const [profileRes, wishlistRes, historyRes] = await Promise.all([
        api.get<UserProfile>('/api/v1/me/'),
        api.get<Wishlist>('/api/v1/wishlist/').catch(() => null),
        api.get<{ results: LoginAuditEntry[] }>('/api/v1/me/login-history/').catch(() => null),
      ]);
      setProfile(profileRes.data);
      setForm({
        first_name: profileRes.data.first_name || '',
        last_name: profileRes.data.last_name || '',
        phone: profileRes.data.phone || '',
      });
      if (wishlistRes) setWishlist(wishlistRes.data);
      if (historyRes) setLoginHistory((historyRes.data.results || []).slice(0, 5));
    } catch {
      toast.error('Не удалось загрузить профиль');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleFormChange = (field: string, value: string) => {
    setForm(f => ({ ...f, [field]: value }));
    setFormDirty(true);
  };

  const handleSaveProfile = async () => {
    setSavingProfile(true);
    try {
      const res = await api.patch<UserProfile>('/api/v1/me/', form);
      setProfile(res.data);
      setFormDirty(false);
      toast.success('Данные сохранены');
    } catch {
      toast.error('Ошибка при сохранении данных');
    } finally {
      setSavingProfile(false);
    }
  };

  const handleAcceptConsent = async () => {
    setConsentLoading(true);
    try {
      await api.post('/api/v1/me/consent/');
      await load();
      toast.success('Согласие принято');
    } catch {
      toast.error('Ошибка при сохранении согласия');
    } finally {
      setConsentLoading(false);
    }
  };

  const handleWithdrawConsentDemo = () => {
    setShowWithdrawConsentModal(false);
    setProfile(current => (current ? { ...current, consent_date: null } : current));
    toast.success('Демо: заявка на отзыв согласия зарегистрирована. Аккаунт в MVP не блокируется.');
  };

  const handleWishlistConsentToggle = async () => {
    if (!wishlist) return;
    setWishlistConsentLoading(true);
    const newValue = !wishlist.consent_aggregate_demand;
    try {
      const res = await api.patch<Wishlist>('/api/v1/wishlist/', {
        consent_aggregate_demand: newValue,
      });
      setWishlist(res.data);
      toast.success(newValue ? 'Участие в аналитике включено' : 'Участие в аналитике отключено');
    } catch {
      toast.error('Ошибка при обновлении настройки');
    } finally {
      setWishlistConsentLoading(false);
    }
  };

  const handlePwChange = (field: string, value: string) => {
    setPwForm(f => ({ ...f, [field]: value }));
    setPwErrors(e => ({ ...e, [field]: '' }));
  };

  const handleChangePassword = async () => {
    const errors: Record<string, string> = {};
    if (!pwForm.old_password) errors.old_password = 'Введите текущий пароль';
    if (!pwForm.new_password1) errors.new_password1 = 'Введите новый пароль';
    if (!pwForm.new_password2) errors.new_password2 = 'Подтвердите новый пароль';
    if (pwForm.new_password1 && pwForm.new_password2 && pwForm.new_password1 !== pwForm.new_password2) {
      errors.new_password2 = 'Пароли не совпадают';
    }
    if (Object.keys(errors).length > 0) {
      setPwErrors(errors);
      return;
    }
    setPwLoading(true);
    try {
      await api.post('/auth/password/change/', pwForm);
      toast.success('Пароль изменён. Войдите в систему заново.');
      tokenStorage.clear();
      setTimeout(() => { window.location.href = '/login'; }, 1500);
    } catch (err: unknown) {
      const data = (err as { response?: { data?: Record<string, string[]> } })?.response?.data;
      if (data && typeof data === 'object') {
        const fieldErrors: Record<string, string> = {};
        for (const [key, val] of Object.entries(data)) {
          fieldErrors[key] = Array.isArray(val) ? val[0] : String(val);
        }
        setPwErrors(fieldErrors);
      } else {
        toast.error('Ошибка при смене пароля');
      }
    } finally {
      setPwLoading(false);
    }
  };

  const handleDeleteAccount = async () => {
    setDeletionLoading(true);
    try {
      await api.delete('/api/v1/me/');
      setShowDeleteModal(false);
      await load();
      toast.success('Запрос на удаление аккаунта принят. Ваши данные будут удалены в течение 30 дней.');
    } catch {
      toast.error('Ошибка при отправке запроса на удаление');
    } finally {
      setDeletionLoading(false);
    }
  };

  const handlePasswordChange = async () => {
    if (pwForm.new_password1 !== pwForm.new_password2) {
      toast.error('Новые пароли не совпадают');
      return;
    }
    setPwLoading(true);
    try {
      await api.post('/auth/password/change/', pwForm);
      toast.success(
        profile?.email
          ? `Пароль изменён. Письмо с уведомлением безопасности отправлено на ${profile.email}. Войдите заново.`
          : 'Пароль изменён. Все сессии завершены. Войдите заново.',
        { duration: 6000 }
      );
      tokenStorage.clear();
      navigate('/login');
    } catch (err: unknown) {
      const data = (err as { response?: { data?: Record<string, string[]> } })?.response?.data;
      if (data) {
        const firstMsg = Object.values(data).flat()[0];
        if (firstMsg) { toast.error(firstMsg); return; }
      }
      toast.error('Ошибка при смене пароля');
    } finally {
      setPwLoading(false);
    }
  };

  if (loading) {
    return (
      <div style={styles.loadingContainer}>
        <div style={styles.loadingText}>Загрузка профиля...</div>
      </div>
    );
  }

  if (!profile) {
    return (
      <div style={styles.loadingContainer}>
        <div style={styles.loadingText}>Профиль не найден</div>
      </div>
    );
  }

  return (
    <div style={styles.page}>
      {showDeleteModal && (
        <DeleteConfirmModal
          onConfirm={handleDeleteAccount}
          onCancel={() => setShowDeleteModal(false)}
          loading={deletionLoading}
        />
      )}
      {showWithdrawConsentModal && (
        <WithdrawConsentModal
          onConfirm={handleWithdrawConsentDemo}
          onCancel={() => setShowWithdrawConsentModal(false)}
        />
      )}

      <div style={styles.header}>
        <h1 style={styles.title}>Мой профиль</h1>
        <p style={styles.subtitle}>Личные данные, согласия и настройки безопасности</p>
      </div>

      <div style={styles.grid}>
        <Card title="👤 Личные данные" subtitle="Редактируемые поля и информация об аккаунте">
          <div style={styles.section}>
            <div style={styles.readOnlyRow}>
              <span style={styles.readOnlyLabel}>Имя пользователя</span>
              <span style={styles.readOnlyValue}>{profile.username}</span>
            </div>
            <div style={styles.readOnlyRow}>
              <span style={styles.readOnlyLabel}>Email</span>
              <span style={styles.readOnlyValue}>{profile.email}</span>
            </div>
            <div style={styles.readOnlyRow}>
              <span style={styles.readOnlyLabel}>Тип аккаунта</span>
              <span style={styles.badge}>
                {ACCOUNT_TYPE_LABELS[profile.account_type] || profile.account_type}
              </span>
            </div>
            <div style={styles.readOnlyRow}>
              <span style={styles.readOnlyLabel}>Баллы лояльности</span>
              <span style={{ ...styles.readOnlyValue, color: '#2563eb', fontWeight: 700 }}>
                {profile.loyalty_points.toLocaleString('ru-RU')} баллов
              </span>
            </div>
          </div>

          <div style={styles.divider} />

          <div style={styles.formSection}>
            <div style={styles.formRow}>
              <div style={styles.formField}>
                <label style={styles.label}>Имя</label>
                <input
                  style={styles.input}
                  value={form.first_name}
                  onChange={e => handleFormChange('first_name', e.target.value)}
                  placeholder="Введите имя"
                />
              </div>
              <div style={styles.formField}>
                <label style={styles.label}>Фамилия</label>
                <input
                  style={styles.input}
                  value={form.last_name}
                  onChange={e => handleFormChange('last_name', e.target.value)}
                  placeholder="Введите фамилию"
                />
              </div>
            </div>
            <div style={styles.formField}>
              <label style={styles.label}>Телефон</label>
              <input
                style={styles.input}
                value={form.phone}
                onChange={e => handleFormChange('phone', e.target.value)}
                placeholder="+7 (999) 000-00-00"
              />
            </div>
            {formDirty && (
              <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: 4 }}>
                <button
                  onClick={handleSaveProfile}
                  disabled={savingProfile}
                  style={styles.btnPrimary}
                >
                  {savingProfile ? 'Сохранение...' : 'Сохранить изменения'}
                </button>
              </div>
            )}
          </div>
        </Card>

        <Card title="📋 Согласия" subtitle="Управление согласиями на обработку данных">
          <div style={styles.consentRow}>
            <div style={styles.consentInfo}>
              <div style={styles.consentTitle}>Согласие 152-ФЗ</div>
              <div style={styles.consentDesc}>
                Согласие на обработку персональных данных
              </div>
              {profile.consent_date ? (
                <div style={styles.consentDate}>
                  Принято: {formatDate(profile.consent_date)}
                </div>
              ) : (
                <div style={styles.consentPending}>Не принято</div>
              )}
            </div>
            {!profile.consent_date && (
              <button
                onClick={handleAcceptConsent}
                disabled={consentLoading}
                style={styles.btnPrimary}
              >
                {consentLoading ? 'Сохранение...' : 'Принять'}
              </button>
            )}
            {profile.consent_date && (
              <div style={styles.consentActions}>
                <span style={styles.consentBadge}>✓ Принято</span>
                <button
                  onClick={() => setShowWithdrawConsentModal(true)}
                  style={styles.btnSecondaryDanger}
                >
                  Отозвать
                </button>
              </div>
            )}
          </div>

          {wishlist !== null && (
            <>
              <div style={styles.divider} />
              <div style={styles.consentRow}>
                <div style={styles.consentInfo}>
                  <div style={styles.consentTitle}>Участие в аналитике спроса</div>
                  <div style={styles.consentDesc}>
                    Обезличенные данные вашего вишлиста используются для анализа спроса. Вы можете отключить участие в любой момент.
                  </div>
                </div>
                <label style={wishlistConsentLoading ? styles.checkboxDisabled : styles.checkboxLabel}>
                  <input
                    type="checkbox"
                    checked={wishlist.consent_aggregate_demand}
                    disabled={wishlistConsentLoading}
                    onChange={handleWishlistConsentToggle}
                    style={styles.checkboxInput}
                  />
                  <span>Участвовать в обезличенной аналитике</span>
                </label>
              </div>
            </>
          )}
        </Card>

        <Card title="🔒 Безопасность" subtitle="Двухфакторная аутентификация, смена пароля и история входов">
          <div style={styles.consentRow}>
            <div style={styles.consentInfo}>
              <div style={styles.consentTitle}>Двухфакторная аутентификация (2FA)</div>
              <div style={styles.consentDesc}>
                Дополнительный уровень защиты для вашего аккаунта
              </div>
            </div>
            <span style={profile.two_factor_enabled ? styles.consentBadge : styles.consentPending}>
              {profile.two_factor_enabled ? '✓ Включена' : '✗ Отключена'}
            </span>
          </div>

          <div style={styles.divider} />

          <div>
            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: showPwForm ? 14 : 0 }}>
              <div>
                <div style={styles.consentTitle}>Смена пароля</div>
                {!showPwForm && (
                  <div style={styles.consentDesc}>После смены пароля все активные сессии будут завершены</div>
                )}
              </div>
              <button
                onClick={() => { setShowPwForm(v => !v); setPwForm({ old_password: '', new_password1: '', new_password2: '' }); setPwErrors({}); }}
                style={showPwForm ? styles.toggleOff : styles.btnPrimary}
              >
                {showPwForm ? 'Отмена' : 'Сменить пароль'}
              </button>
            </div>

            {showPwForm && (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                <div style={styles.formField}>
                  <label style={styles.label}>Текущий пароль</label>
                  <input
                    type="password"
                    style={{ ...styles.input, ...(pwErrors.old_password ? styles.inputError : {}) }}
                    value={pwForm.old_password}
                    onChange={e => handlePwChange('old_password', e.target.value)}
                    placeholder="••••••••"
                    autoComplete="current-password"
                  />
                  {pwErrors.old_password && <span style={styles.fieldError}>{pwErrors.old_password}</span>}
                </div>
                <div style={styles.formField}>
                  <label style={styles.label}>Новый пароль</label>
                  <input
                    type="password"
                    style={{ ...styles.input, ...(pwErrors.new_password1 ? styles.inputError : {}) }}
                    value={pwForm.new_password1}
                    onChange={e => handlePwChange('new_password1', e.target.value)}
                    placeholder="Минимум 8 символов"
                    autoComplete="new-password"
                  />
                  {pwErrors.new_password1 && <span style={styles.fieldError}>{pwErrors.new_password1}</span>}
                </div>
                <div style={styles.formField}>
                  <label style={styles.label}>Подтверждение пароля</label>
                  <input
                    type="password"
                    style={{ ...styles.input, ...(pwErrors.new_password2 ? styles.inputError : {}) }}
                    value={pwForm.new_password2}
                    onChange={e => handlePwChange('new_password2', e.target.value)}
                    placeholder="Повторите новый пароль"
                    autoComplete="new-password"
                  />
                  {pwErrors.new_password2 && <span style={styles.fieldError}>{pwErrors.new_password2}</span>}
                </div>
                {pwErrors.non_field_errors && (
                  <span style={styles.fieldError}>{pwErrors.non_field_errors}</span>
                )}
                <div style={styles.pwAlertNote}>
                  После смены пароля на ваш email будет отправлено письмо с уведомлением безопасности. Все активные сессии будут завершены.
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
                  <button
                    onClick={handleChangePassword}
                    disabled={pwLoading}
                    style={styles.btnPrimary}
                  >
                    {pwLoading ? 'Сохранение...' : 'Сохранить новый пароль'}
                  </button>
                </div>
              </div>
            )}
          </div>

          {loginHistory.length > 0 && (
            <>
              <div style={styles.divider} />
              <div style={styles.historyTitle}>Последние входы</div>
              <div style={styles.historyList}>
                {loginHistory.map(entry => (
                  <div key={entry.id} style={styles.historyEntry}>
                    <div style={styles.historyLeft}>
                      <span style={entry.success ? styles.successDot : styles.errorDot} />
                      <div>
                        <div style={styles.historyTime}>{formatDate(entry.timestamp)}</div>
                        <div style={styles.historyIp}>
                          IP: {entry.ip_address || '—'}
                          {entry.failure_reason && (
                            <span style={styles.failureReason}> · {entry.failure_reason}</span>
                          )}
                        </div>
                      </div>
                    </div>
                    <span style={entry.success ? styles.historySuccess : styles.historyError}>
                      {entry.success ? 'Успешно' : 'Ошибка'}
                    </span>
                  </div>
                ))}
              </div>
            </>
          )}
          {loginHistory.length === 0 && (
            <div style={{ fontSize: 13, color: '#94a3b8', marginTop: 12 }}>
              История входов недоступна
            </div>
          )}
        </Card>

        <Card title="⚠️ Опасная зона" subtitle="Необратимые действия с аккаунтом">
          {profile.data_deletion_requested ? (
            <div style={styles.deletionRequested}>
              <div style={styles.deletionRequestedIcon}>🕐</div>
              <div>
                <div style={styles.deletionRequestedTitle}>Запрос на удаление принят</div>
                <div style={styles.deletionRequestedDesc}>
                  Ваши данные будут удалены в течение 30 дней в соответствии с 152-ФЗ.
                </div>
              </div>
            </div>
          ) : (
            <div style={styles.dangerRow}>
              <div>
                <div style={styles.dangerTitle}>Удаление аккаунта</div>
                <div style={styles.dangerDesc}>
                  Запросить удаление всех ваших персональных данных. Данные будут удалены в течение 30 дней.
                </div>
              </div>
              <button
                onClick={() => setShowDeleteModal(true)}
                style={styles.btnDanger}
              >
                Запросить удаление
              </button>
            </div>
          )}
        </Card>
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: { display: 'flex', flexDirection: 'column', gap: 24 },
  header: { marginBottom: 4 },
  title: { fontSize: 22, fontWeight: 700, color: '#1e293b', marginBottom: 4 },
  subtitle: { fontSize: 14, color: '#64748b' },
  grid: { display: 'flex', flexDirection: 'column', gap: 20 },
  loadingContainer: { display: 'flex', alignItems: 'center', justifyContent: 'center', height: 200 },
  loadingText: { fontSize: 14, color: '#64748b' },

  section: { display: 'flex', flexDirection: 'column', gap: 12 },
  readOnlyRow: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '8px 0',
  },
  readOnlyLabel: { fontSize: 13, color: '#64748b', fontWeight: 500 },
  readOnlyValue: { fontSize: 13, color: '#1e293b', fontWeight: 500 },
  badge: {
    fontSize: 12,
    fontWeight: 600,
    background: '#eff6ff',
    color: '#2563eb',
    padding: '3px 10px',
    borderRadius: 20,
  },
  divider: { borderTop: '1px solid #f1f5f9', margin: '16px 0' },
  formSection: { display: 'flex', flexDirection: 'column', gap: 12 },
  formRow: { display: 'flex', gap: 12 },
  formField: { display: 'flex', flexDirection: 'column', gap: 4, flex: 1 },
  label: { fontSize: 12, fontWeight: 600, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.05em' },
  input: {
    padding: '9px 12px',
    border: '1px solid #e2e8f0',
    borderRadius: 7,
    fontSize: 14,
    color: '#1e293b',
    background: '#fff',
    outline: 'none',
    width: '100%',
    boxSizing: 'border-box',
  },

  consentRow: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 16,
  },
  consentInfo: { flex: 1 },
  consentTitle: { fontSize: 14, fontWeight: 600, color: '#1e293b', marginBottom: 2 },
  consentDesc: { fontSize: 13, color: '#64748b', lineHeight: 1.5, marginBottom: 4 },
  consentDate: { fontSize: 12, color: '#22c55e', fontWeight: 500 },
  consentPending: { fontSize: 12, color: '#ef4444', fontWeight: 500 },
  consentActions: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    flexShrink: 0,
  },
  consentBadge: {
    fontSize: 13,
    fontWeight: 600,
    color: '#22c55e',
    background: '#f0fdf4',
    padding: '4px 12px',
    borderRadius: 20,
    whiteSpace: 'nowrap' as const,
    flexShrink: 0,
  },
  checkboxLabel: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    padding: '7px 12px',
    border: '1px solid #cbd5e1',
    borderRadius: 7,
    color: '#1e293b',
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    flexShrink: 0,
    userSelect: 'none' as const,
  },
  checkboxDisabled: {
    display: 'flex',
    alignItems: 'center',
    gap: 8,
    padding: '7px 12px',
    border: '1px solid #e2e8f0',
    borderRadius: 7,
    color: '#94a3b8',
    fontSize: 13,
    fontWeight: 600,
    cursor: 'not-allowed',
    flexShrink: 0,
    userSelect: 'none' as const,
  },
  checkboxInput: {
    width: 16,
    height: 16,
    margin: 0,
    accentColor: '#2563eb',
  },
  toggleOn: {
    padding: '7px 16px',
    background: '#22c55e',
    color: '#fff',
    border: 'none',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    flexShrink: 0,
  },
  toggleOff: {
    padding: '7px 16px',
    background: '#f1f5f9',
    color: '#64748b',
    border: '1px solid #e2e8f0',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    flexShrink: 0,
  },

  historyTitle: { fontSize: 13, fontWeight: 600, color: '#64748b', marginBottom: 10, textTransform: 'uppercase', letterSpacing: '0.05em' },
  historyList: { display: 'flex', flexDirection: 'column', gap: 8 },
  historyEntry: {
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'space-between',
    padding: '10px 12px',
    background: '#f8fafc',
    borderRadius: 8,
    border: '1px solid #f1f5f9',
  },
  historyLeft: { display: 'flex', alignItems: 'center', gap: 10 },
  successDot: { width: 8, height: 8, borderRadius: '50%', background: '#22c55e', flexShrink: 0 },
  errorDot: { width: 8, height: 8, borderRadius: '50%', background: '#ef4444', flexShrink: 0 },
  historyTime: { fontSize: 13, color: '#1e293b', fontWeight: 500 },
  historyIp: { fontSize: 12, color: '#64748b', marginTop: 2 },
  failureReason: { color: '#ef4444' },
  historySuccess: { fontSize: 12, fontWeight: 600, color: '#22c55e' },
  historyError: { fontSize: 12, fontWeight: 600, color: '#ef4444' },

  inputError: { borderColor: '#ef4444', background: '#fff5f5' },
  fieldError: { fontSize: 12, color: '#ef4444', marginTop: 2 },
  pwAlertNote: {
    fontSize: 12,
    color: '#64748b',
    background: '#f0f9ff',
    border: '1px solid #bae6fd',
    borderRadius: 6,
    padding: '8px 12px',
    lineHeight: 1.5,
  },

  dangerRow: {
    display: 'flex',
    alignItems: 'flex-start',
    justifyContent: 'space-between',
    gap: 16,
  },
  dangerTitle: { fontSize: 14, fontWeight: 600, color: '#dc2626', marginBottom: 4 },
  dangerDesc: { fontSize: 13, color: '#64748b', lineHeight: 1.5, maxWidth: 480 },

  deletionRequested: {
    display: 'flex',
    alignItems: 'flex-start',
    gap: 14,
    padding: '14px 16px',
    background: '#fef2f2',
    borderRadius: 8,
    border: '1px solid #fecaca',
  },
  deletionRequestedIcon: { fontSize: 24, flexShrink: 0 },
  deletionRequestedTitle: { fontSize: 14, fontWeight: 700, color: '#dc2626', marginBottom: 4 },
  deletionRequestedDesc: { fontSize: 13, color: '#7f1d1d', lineHeight: 1.5 },

  btnPrimary: {
    padding: '8px 18px',
    background: '#2563eb',
    color: '#fff',
    border: 'none',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    flexShrink: 0,
    whiteSpace: 'nowrap' as const,
  },
  btnSecondaryDanger: {
    padding: '6px 12px',
    background: '#fff',
    color: '#dc2626',
    border: '1px solid #fecaca',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    flexShrink: 0,
    whiteSpace: 'nowrap' as const,
  },
  btnDanger: {
    padding: '8px 18px',
    background: '#dc2626',
    color: '#fff',
    border: 'none',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    flexShrink: 0,
    whiteSpace: 'nowrap' as const,
  },
};

const modalStyles: Record<string, React.CSSProperties> = {
  overlay: {
    position: 'fixed',
    inset: 0,
    background: 'rgba(0,0,0,0.5)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    zIndex: 1000,
  },
  box: {
    background: '#fff',
    borderRadius: 12,
    padding: '28px 32px',
    maxWidth: 480,
    width: '100%',
    margin: '0 16px',
    boxShadow: '0 20px 60px rgba(0,0,0,0.2)',
  },
  btnCancel: {
    padding: '8px 18px',
    background: '#f1f5f9',
    color: '#64748b',
    border: '1px solid #e2e8f0',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
  },
  btnDanger: {
    padding: '8px 18px',
    background: '#dc2626',
    color: '#fff',
    border: 'none',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
  },
};
