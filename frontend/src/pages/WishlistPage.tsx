import { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import toast from 'react-hot-toast';
import { Card } from '../components/ui/Card';
import { ZonePageHero } from '../components/ZonePageHero';
import { Button } from '../components/ui/Button';

interface UserProfile {
  notify_wishlist_available: boolean;
  notify_wishlist_price_drop: boolean;
}

interface WishlistItem {
  id: number;
  product: number | null;
  name: string;
  url: string;
  price: string;
  priority: 'HIGH' | 'MEDIUM' | 'LOW';
  priority_display: string;
  status: 'WANT' | 'BOUGHT' | 'SKIPPED';
  status_display: string;
  notes: string;
}

interface ProductOption {
  id: number;
  name: string;
  sku: string;
}

interface Wishlist {
  id: number;
  items: WishlistItem[];
  items_count: number;
  total_price: string;
  consent_aggregate_demand: boolean;
  consent_pending: boolean;
  gdpr_consent_given: boolean;
}

const PRIORITY_COLORS: Record<string, string> = {
  HIGH: '#ef4444',
  MEDIUM: '#f59e0b',
  LOW: '#6b7280',
};

const STATUS_COLORS: Record<string, string> = {
  WANT: '#2563eb',
  BOUGHT: '#22c55e',
  SKIPPED: '#94a3b8',
};

const emptyForm = { name: '', url: '', price: '', priority: 'MEDIUM', notes: '' };
const emptyAiFields = new Set<string>();

const LS_KEY = 'wishlist_consent_shown';

function AiBadge() {
  return (
    <span style={{
      display: 'inline-block',
      marginLeft: 6,
      padding: '1px 6px',
      background: '#dbeafe',
      color: '#2563eb',
      borderRadius: 99,
      fontSize: 10,
      fontWeight: 700,
      verticalAlign: 'middle',
      letterSpacing: 0.3,
    }}    >
      ИИ
    </span>
  );
}

function GdprConsentModal({ onAccept, loading }: { onAccept: () => void; loading: boolean }) {
  return (
    <div style={modalStyles.overlay}>
      <div style={modalStyles.box}>
        <h2 style={modalStyles.title}>Согласие на обработку персональных данных</h2>
        <p style={modalStyles.text}>
          Для использования вишлиста нам необходимо ваше согласие на обработку персональных
          данных в соответствии с Федеральным законом № 152-ФЗ «О персональных данных».
        </p>
        <p style={modalStyles.text}>
          Мы обрабатываем только те данные, которые необходимы для предоставления сервиса:
          информация о товарах в вашем вишлисте, предпочтения и настройки. Данные хранятся
          на защищённых серверах и не передаются третьим лицам без вашего согласия.
        </p>
        <p style={{ ...modalStyles.text, fontSize: 12, color: '#94a3b8' }}>
          Подробнее: <a href="/privacy" style={{ color: '#2563eb' }}>Политика конфиденциальности</a>
        </p>
        <div style={modalStyles.actions}>
          <button onClick={onAccept} disabled={loading} style={modalStyles.btnAccept}>
            {loading ? 'Сохранение...' : 'Принять и продолжить'}
          </button>
        </div>
      </div>
    </div>
  );
}

function WishlistConsentModal({
  onOptIn,
  onOptOut,
  loading,
}: {
  onOptIn: () => void;
  onOptOut: () => void;
  loading: boolean;
}) {
  return (
    <div style={modalStyles.overlay}>
      <div style={modalStyles.box}>
        <h2 style={modalStyles.title}>Участие в аналитике спроса</h2>
        <p style={modalStyles.text}>
          Ваш вишлист может помочь нам улучшить ассортимент. Мы собираем <strong>обезличенные</strong>{' '}
          агрегированные данные о популярности товаров — без привязки к вашей личности.
        </p>
        <p style={modalStyles.text}>
          Эта информация используется исключительно для анализа спроса и формирования
          рекомендаций для всех пользователей платформы.
        </p>
        <ul style={{ ...modalStyles.text, paddingLeft: 20, margin: '8px 0 16px' }}>
          <li>Имена и ссылки на товары из вашего вишлиста</li>
          <li>Приоритеты и ценовые диапазоны</li>
          <li>Статусы покупок (куплено / хочу)</li>
        </ul>
        <p style={{ ...modalStyles.text, fontSize: 12, color: '#94a3b8' }}>
          Вы можете изменить этот выбор в любое время в настройках профиля.
        </p>
        <div style={{ ...modalStyles.actions, flexDirection: 'column', gap: 10 }}>
          <button onClick={onOptIn} disabled={loading} style={modalStyles.btnAccept}>
            {loading ? 'Сохранение...' : 'Участвовать в аналитике'}
          </button>
          <button onClick={onOptOut} disabled={loading} style={modalStyles.btnDecline}>
            {loading ? 'Сохранение...' : 'Использовать только для себя'}
          </button>
        </div>
      </div>
    </div>
  );
}

type ConsentStep = 'loading' | 'none' | 'gdpr' | 'wishlist';

export default function WishlistPage() {
  const [wishlist, setWishlist] = useState<Wishlist | null>(null);
  const [loading, setLoading] = useState(true);
  const [showForm, setShowForm] = useState(false);
  const [form, setForm] = useState(emptyForm);
  const [saving, setSaving] = useState(false);
  const [advice, setAdvice] = useState('');
  const [adviceLoading, setAdviceLoading] = useState(false);
  const [budget, setBudget] = useState('');
  const [parseUrl, setParseUrl] = useState('');
  const [parsing, setParsing] = useState(false);
  const [aiFilledFields, setAiFilledFields] = useState<Set<string>>(emptyAiFields);

  const [consentStep, setConsentStep] = useState<ConsentStep>('loading');
  const [consentSaving, setConsentSaving] = useState(false);

  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [notifyToggling, setNotifyToggling] = useState(false);
  const [priceDropToggling, setPriceDropToggling] = useState(false);
  const [consentToggling, setConsentToggling] = useState(false);

  useEffect(() => {
    api.get<UserProfile>('/api/v1/me/')
      .then(r => setProfile(r.data))
      .catch(() => {});
  }, []);

  const handleToggleNotify = async () => {
    if (!profile) return;
    const newValue = !profile.notify_wishlist_available;
    setNotifyToggling(true);
    try {
      const r = await api.patch<UserProfile>('/api/v1/me/', { notify_wishlist_available: newValue });
      setProfile(r.data);
      toast.success(newValue ? 'Уведомления включены' : 'Уведомления отключены');
    } catch {
      toast.error('Не удалось обновить настройку');
    } finally {
      setNotifyToggling(false);
    }
  };

  const handleTogglePriceDrop = async () => {
    if (!profile) return;
    const newValue = !profile.notify_wishlist_price_drop;
    setPriceDropToggling(true);
    try {
      const r = await api.patch<UserProfile>('/api/v1/me/', { notify_wishlist_price_drop: newValue });
      setProfile(r.data);
      toast.success(newValue ? 'Уведомления о снижении цены включены' : 'Уведомления о снижении цены отключены');
    } catch {
      toast.error('Не удалось обновить настройку');
    } finally {
      setPriceDropToggling(false);
    }
  };

  const load = useCallback(() => {
    setLoading(true);
    const locallyDone = localStorage.getItem(LS_KEY) === 'true';
    if (locallyDone) {
      setConsentStep('none');
    }
    api.get<Wishlist>('/api/v1/wishlist/')
      .then(r => {
        setWishlist(r.data);
        if (!r.data.gdpr_consent_given) {
          setConsentStep('gdpr');
        } else if (r.data.consent_pending) {
          setConsentStep('wishlist');
        } else {
          localStorage.setItem(LS_KEY, 'true');
          setConsentStep('none');
        }
      })
      .catch(() => toast.error('Не удалось загрузить вишлист'))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleGdprAccept = async () => {
    setConsentSaving(true);
    try {
      await api.post('/api/v1/me/consent/');
      setConsentStep('wishlist');
    } catch {
      toast.error('Ошибка при сохранении согласия');
    } finally {
      setConsentSaving(false);
    }
  };

  const handleWishlistConsent = async (optIn: boolean) => {
    setConsentSaving(true);
    try {
      const r = await api.patch<Wishlist>('/api/v1/wishlist/', { consent_aggregate_demand: optIn });
      setWishlist(r.data);
      localStorage.setItem(LS_KEY, 'true');
      setConsentStep('none');
    } catch {
      toast.error('Ошибка при сохранении настройки');
    } finally {
      setConsentSaving(false);
    }
  };

  const handleToggleConsent = async () => {
    if (!wishlist) return;
    const newValue = !wishlist.consent_aggregate_demand;
    setConsentToggling(true);
    try {
      const r = await api.patch<Wishlist>('/api/v1/wishlist/', { consent_aggregate_demand: newValue });
      setWishlist(r.data);
      toast.success(newValue ? 'Участие в аналитике включено' : 'Участие в аналитике отключено');
    } catch {
      toast.error('Не удалось обновить настройку');
    } finally {
      setConsentToggling(false);
    }
  };

  const handleAddItem = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim()) return;
    setSaving(true);
    try {
      await api.post('/api/v1/wishlist/items/', {
        name: form.name,
        url: form.url,
        price: form.price || '0',
        priority: form.priority,
        notes: form.notes,
      });
      toast.success('Товар добавлен!');
      setForm(emptyForm);
      setAiFilledFields(emptyAiFields);
      setShowForm(false);
      load();
    } catch {
      toast.error('Ошибка при добавлении');
    } finally {
      setSaving(false);
    }
  };

  const handleStatusChange = async (item: WishlistItem, newStatus: string) => {
    try {
      await api.patch(`/api/v1/wishlist/items/${item.id}/`, { status: newStatus });
      load();
    } catch {
      toast.error('Ошибка обновления статуса');
    }
  };

  const handleDelete = async (id: number) => {
    try {
      await api.delete(`/api/v1/wishlist/items/${id}/`);
      toast.success('Удалено');
      load();
    } catch {
      toast.error('Ошибка удаления');
    }
  };

  const handleParseUrl = async () => {
    const trimmed = parseUrl.trim();
    if (!trimmed) return;
    setParsing(true);
    try {
      const r = await api.post<{ name: string; price: string; notes: string; url: string; confidence: string; suggested_priority?: string }>(
        '/api/v1/ai/parse-product-url/',
        { url: trimmed },
      );
      const { name, price, notes, url: parsedUrl, confidence, suggested_priority } = r.data;
      const normalizedPrice = price ? price.replace(/[^\d.]/g, '').replace(/\..*\./, '.') : '';
      const priority = (suggested_priority && ['HIGH', 'MEDIUM', 'LOW'].includes(suggested_priority))
        ? suggested_priority
        : 'MEDIUM';
      setForm({ name, price: normalizedPrice, priority, url: parsedUrl, notes });
      const filled = new Set<string>();
      if (name) filled.add('name');
      if (normalizedPrice) filled.add('price');
      if (notes) filled.add('notes');
      if (parsedUrl) filled.add('url');
      filled.add('priority');
      setAiFilledFields(filled);
      setShowForm(true);
      setParseUrl('');
      if (confidence === 'low') {
        toast.error('AI не смог распознать товар — заполните форму вручную');
      } else {
        toast.success('Карточка заполнена AI — проверьте и сохраните');
      }
    } catch {
      toast.error('Не удалось получить данные по ссылке');
      setForm({ name: '', price: '', priority: 'MEDIUM', url: trimmed, notes: '' });
      setAiFilledFields(emptyAiFields);
      setShowForm(true);
      setParseUrl('');
    } finally {
      setParsing(false);
    }
  };

  const handleSaveImmediately = async () => {
    if (!form.name.trim()) return;
    setSaving(true);
    try {
      await api.post('/api/v1/wishlist/items/', {
        name: form.name,
        url: form.url,
        price: form.price || '0',
        priority: form.priority,
        notes: form.notes,
      });
      toast.success('Товар добавлен!');
      setForm(emptyForm);
      setAiFilledFields(emptyAiFields);
      setShowForm(false);
      load();
    } catch {
      toast.error('Ошибка при добавлении');
    } finally {
      setSaving(false);
    }
  };

  const handleGetAdvice = async () => {
    setAdviceLoading(true);
    setAdvice('');
    try {
      const hasQuery = wantItems.length > 0 || budget.trim().length > 0;
      if (!hasQuery) {
        setAdvice('Добавьте товары в вишлист или укажите бюджет, чтобы получить рекомендации.');
        return;
      }
      const r = await api.post<{ advice: string }>('/api/v1/ai/shopping-advice/', {
        budget: budget || undefined,
      });
      setAdvice(r.data.advice);
    } catch {
      toast.error('AI недоступен. Попробуйте позже.');
    } finally {
      setAdviceLoading(false);
    }
  };

  const wantItems = wishlist?.items.filter(i => i.status === 'WANT') ?? [];
  const otherItems = wishlist?.items.filter(i => i.status !== 'WANT') ?? [];

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      {consentStep === 'gdpr' && (
        <GdprConsentModal onAccept={handleGdprAccept} loading={consentSaving} />
      )}
      {consentStep === 'wishlist' && (
        <WishlistConsentModal
          onOptIn={() => handleWishlistConsent(true)}
          onOptOut={() => handleWishlistConsent(false)}
          loading={consentSaving}
        />
      )}

      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
        <div>
          <h1 style={{ fontSize: 22, fontWeight: 700, color: '#1e293b', marginBottom: 4 }}>
            Мой вишлист
          </h1>
          <p style={{ fontSize: 14, color: '#64748b' }}>
            Товары к покупке · AI-рекомендации
          </p>
        </div>
        <button
          onClick={() => setShowForm(v => !v)}
          style={styles.btnPrimary}
        >
          + Добавить товар
        </button>
      </div>

      <Card title="🔗 Добавить по ссылке" subtitle="AI заполнит карточку автоматически">
        <div style={{ display: 'flex', gap: 8 }}>
          <input
            style={{ ...styles.input, flex: 1 }}
            value={parseUrl}
            onChange={e => setParseUrl(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') handleParseUrl(); }}
            placeholder="https://www.wildberries.ru/... или любой магазин"
            disabled={parsing}
          />
          <button
            onClick={handleParseUrl}
            disabled={parsing || !parseUrl.trim()}
            style={styles.btnPrimary}
          >
            {parsing ? '⏳ Анализ...' : '✨ Добавить по ссылке'}
          </button>
        </div>
        {parsing && (
          <div style={{ fontSize: 13, color: '#64748b', marginTop: 8 }}>
            AI парсит страницу товара...
          </div>
        )}
      </Card>

      {showForm && (
        <Card title={aiFilledFields.size > 0 ? '✨ Проверьте карточку от AI' : 'Новый товар'}>
          {aiFilledFields.size > 0 && (
            <div style={{
              display: 'flex',
              alignItems: 'center',
              gap: 8,
              padding: '8px 12px',
              background: '#eff6ff',
              border: '1px solid #bfdbfe',
              borderRadius: 8,
              marginBottom: 12,
              fontSize: 13,
              color: '#1d4ed8',
            }}>
              <span>🤖</span>
              <span>Поля, выделенные синей рамкой, заполнены AI — проверьте и при необходимости исправьте. Приоритет предложен на основе цены и категории товара.</span>
            </div>
          )}
          <form onSubmit={handleAddItem} style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
            <div style={styles.formRow}>
              <div style={{ flex: 2 }}>
                <label style={styles.label}>
                  Название *
                  {aiFilledFields.has('name') && <AiBadge />}
                </label>
                <input
                  style={aiFilledFields.has('name') ? { ...styles.input, ...styles.aiInput } : styles.input}
                  value={form.name}
                  onChange={e => setForm(f => ({ ...f, name: e.target.value }))}
                  placeholder="Например: смартфон, пылесос…"
                  required
                />
              </div>
              <div style={{ flex: 1 }}>
                <label style={styles.label}>
                  Цена (₽)
                  {aiFilledFields.has('price') && <AiBadge />}
                </label>
                <input
                  style={aiFilledFields.has('price') ? { ...styles.input, ...styles.aiInput } : styles.input}
                  type="number"
                  min="0"
                  value={form.price}
                  onChange={e => setForm(f => ({ ...f, price: e.target.value }))}
                  placeholder="0"
                />
              </div>
              <div style={{ flex: 1 }}>
                <label style={styles.label}>
                  Приоритет
                  {aiFilledFields.has('priority') && <AiBadge />}
                </label>
                <select
                  style={aiFilledFields.has('priority') ? { ...styles.input, ...styles.aiInput } : styles.input}
                  value={form.priority}
                  onChange={e => setForm(f => ({ ...f, priority: e.target.value }))}
                >
                  <option value="HIGH">Высокий</option>
                  <option value="MEDIUM">Средний</option>
                  <option value="LOW">Низкий</option>
                </select>
              </div>
            </div>
            <div>
              <label style={styles.label}>
                Ссылка (необязательно)
                {aiFilledFields.has('url') && <AiBadge />}
              </label>
              <input
                style={aiFilledFields.has('url') ? { ...styles.input, ...styles.aiInput } : styles.input}
                value={form.url}
                onChange={e => setForm(f => ({ ...f, url: e.target.value }))}
                placeholder="https://..."
              />
            </div>
            <div>
              <label style={styles.label}>
                Заметки
                {aiFilledFields.has('notes') && <AiBadge />}
              </label>
              <input
                style={aiFilledFields.has('notes') ? { ...styles.input, ...styles.aiInput } : styles.input}
                value={form.notes}
                onChange={e => setForm(f => ({ ...f, notes: e.target.value }))}
                placeholder="Цвет, модель, комментарий..."
              />
            </div>
            <div style={{ display: 'flex', gap: 8, justifyContent: 'flex-end', flexWrap: 'wrap' }}>
              <button
                type="button"
                onClick={() => { setShowForm(false); setForm(emptyForm); setAiFilledFields(emptyAiFields); }}
                style={styles.btnSecondary}
              >
                Отмена
              </button>
              {aiFilledFields.size > 0 && (
                <button
                  type="button"
                  onClick={handleSaveImmediately}
                  disabled={saving || !form.name.trim()}
                  style={{ ...styles.btnPrimary, background: '#16a34a' }}
                  title="Сохранить без редактирования"
                >
                  {saving ? 'Сохранение...' : '⚡ Сохранить сразу'}
                </button>
              )}
              <button type="submit" disabled={saving} style={styles.btnPrimary}>
                {saving ? 'Сохранение...' : 'Добавить'}
              </button>
            </div>
          </form>
        </Card>
      )}

      <div style={{ display: 'grid', gridTemplateColumns: '1fr 380px', gap: 20, alignItems: 'start' }}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          {loading ? (
            <div style={styles.empty}>Загрузка...</div>
          ) : (
            <>
              {wantItems.length === 0 && otherItems.length === 0 && (
                <div style={styles.empty}>
                  Вишлист пуст. Добавьте первый товар!
                </div>
              )}
              {wantItems.length > 0 && (
                <Card
                  title="Хочу купить"
                  subtitle={`${wantItems.length} товаров · Итого: ₽${Number(wishlist?.total_price ?? 0).toLocaleString('ru-RU')}`}
                >
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {wantItems.map(item => (
                      <ItemCard
                        key={item.id}
                        item={item}
                        onStatusChange={handleStatusChange}
                        onDelete={handleDelete}
                        onReload={load}
                      />
                    ))}
                  </div>
                </Card>
              )}
              {otherItems.length > 0 && (
                <Card title="Куплено / Отложено">
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 10 }}>
                    {otherItems.map(item => (
                      <ItemCard
                        key={item.id}
                        item={item}
                        onStatusChange={handleStatusChange}
                        onDelete={handleDelete}
                        onReload={load}
                        dimmed
                      />
                    ))}
                  </div>
                </Card>
              )}
            </>
          )}
        </div>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
          <Card title="Уведомления" subtitle="Настройки email-оповещений">
            <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                <div>
                  <div style={{ fontSize: 13, fontWeight: 600, color: '#1e293b' }}>
                    Товар из вишлиста в наличии
                  </div>
                  <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
                    Получать email, когда товар снова появляется в наличии
                  </div>
                </div>
                <button
                  onClick={handleToggleNotify}
                  disabled={notifyToggling || !profile}
                  style={{
                    position: 'relative',
                    width: 44,
                    height: 24,
                    borderRadius: 12,
                    border: 'none',
                    background: profile?.notify_wishlist_available ? '#2563eb' : '#cbd5e1',
                    cursor: notifyToggling || !profile ? 'not-allowed' : 'pointer',
                    transition: 'background 0.2s',
                    flexShrink: 0,
                    padding: 0,
                  }}
                  title={profile?.notify_wishlist_available ? 'Отключить уведомления' : 'Включить уведомления'}
                >
                  <span
                    style={{
                      position: 'absolute',
                      top: 3,
                      left: profile?.notify_wishlist_available ? 23 : 3,
                      width: 18,
                      height: 18,
                      borderRadius: '50%',
                      background: '#fff',
                      boxShadow: '0 1px 3px rgba(0,0,0,0.2)',
                      transition: 'left 0.2s',
                    }}
                  />
                </button>
              </div>

              <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 14, display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 12 }}>
                <div>
                  <div style={{ fontSize: 13, fontWeight: 600, color: '#1e293b' }}>
                    Снижение цены на товар из вишлиста
                  </div>
                  <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
                    Получать email, когда цена снижается на 10% и более
                  </div>
                </div>
                <button
                  onClick={handleTogglePriceDrop}
                  disabled={priceDropToggling || !profile}
                  style={{
                    position: 'relative',
                    width: 44,
                    height: 24,
                    borderRadius: 12,
                    border: 'none',
                    background: profile?.notify_wishlist_price_drop ? '#2563eb' : '#cbd5e1',
                    cursor: priceDropToggling || !profile ? 'not-allowed' : 'pointer',
                    transition: 'background 0.2s',
                    flexShrink: 0,
                    padding: 0,
                  }}
                  title={profile?.notify_wishlist_price_drop ? 'Отключить уведомления о снижении цены' : 'Включить уведомления о снижении цены'}
                >
                  <span
                    style={{
                      position: 'absolute',
                      top: 3,
                      left: profile?.notify_wishlist_price_drop ? 23 : 3,
                      width: 18,
                      height: 18,
                      borderRadius: '50%',
                      background: '#fff',
                      boxShadow: '0 1px 3px rgba(0,0,0,0.2)',
                      transition: 'left 0.2s',
                    }}
                  />
                </button>
              </div>
            </div>
          </Card>

          <Card title="Аналитика спроса" subtitle="Обезличенное участие в статистике">
            <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 }}>
              <div style={{ flex: 1 }}>
                <div style={{ fontSize: 13, fontWeight: 600, color: '#1e293b' }}>
                  Участвовать в обезличенных агрегатах спроса
                </div>
                <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
                  Ваши товары включаются в анонимную статистику популярности — без привязки к личным данным.
                  Вы можете отозвать согласие в любое время.
                </div>
              </div>
              <button
                onClick={handleToggleConsent}
                disabled={consentToggling || !wishlist}
                style={{
                  position: 'relative',
                  width: 44,
                  height: 24,
                  borderRadius: 12,
                  border: 'none',
                  background: wishlist?.consent_aggregate_demand ? '#2563eb' : '#cbd5e1',
                  cursor: consentToggling || !wishlist ? 'not-allowed' : 'pointer',
                  transition: 'background 0.2s',
                  flexShrink: 0,
                  padding: 0,
                }}
                title={wishlist?.consent_aggregate_demand ? 'Отключить участие в аналитике' : 'Включить участие в аналитике'}
              >
                <span
                  style={{
                    position: 'absolute',
                    top: 3,
                    left: wishlist?.consent_aggregate_demand ? 23 : 3,
                    width: 18,
                    height: 18,
                    borderRadius: '50%',
                    background: '#fff',
                    boxShadow: '0 1px 3px rgba(0,0,0,0.2)',
                    transition: 'left 0.2s',
                  }}
                />
              </button>
            </div>
          </Card>

          <Card title="AI-рекомендации" subtitle="Что купить, что подождать">
            <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
              <input
                style={{ ...styles.input, flex: 1 }}
                type="number"
                min="0"
                value={budget}
                onChange={e => setBudget(e.target.value)}
                placeholder="Бюджет (₽)"
              />
              <button
                onClick={handleGetAdvice}
                disabled={adviceLoading || wantItems.length === 0}
                style={styles.btnPrimary}
              >
                {adviceLoading ? '...' : 'Анализ'}
              </button>
            </div>
            {adviceLoading && (
              <div style={{ fontSize: 13, color: '#64748b', textAlign: 'center', padding: '20px 0' }}>
                AI анализирует запрос...
              </div>
            )}
            {advice && (
              <div style={styles.adviceBox}>
                <pre style={styles.adviceText}>{advice}</pre>
              </div>
            )}
            {!advice && !adviceLoading && wantItems.length === 0 && (
              <div style={{ fontSize: 13, color: '#94a3b8', textAlign: 'center' }}>
                Добавьте товары в вишлист для анализа
              </div>
            )}
            {!advice && !adviceLoading && wantItems.length > 0 && (
              <div style={{ fontSize: 13, color: '#94a3b8', textAlign: 'center' }}>
                Нажмите «Анализ» для AI-рекомендаций
              </div>
            )}
            <div style={{ fontSize: 13, color: '#94a3b8', textAlign: 'center' }}>
              По другим вопросам можно обратиться к AI-ассистенту
            </div>
          </Card>
        </div>
      </div>

    </div>
  );
}

function LinkProductModal({
  item,
  onClose,
  onLinked,
}: {
  item: WishlistItem;
  onClose: () => void;
  onLinked: () => void;
}) {
  const [query, setQuery] = useState('');
  const [results, setResults] = useState<ProductOption[]>([]);
  const [searching, setSearching] = useState(false);
  const [linking, setLinking] = useState(false);

  const handleSearch = async () => {
    if (!query.trim()) return;
    setSearching(true);
    try {
      const r = await api.get<{ results: ProductOption[] }>('/api/v1/products/', {
        params: { search: query.trim(), page_size: 10 },
      });
      const data = r.data;
      setResults(Array.isArray(data) ? data : (data.results ?? []));
    } catch {
      toast.error('Ошибка поиска товаров');
    } finally {
      setSearching(false);
    }
  };

  const handleLink = async (productId: number) => {
    setLinking(true);
    try {
      await api.patch(`/api/v1/wishlist/items/${item.id}/`, { product: productId });
      toast.success('Товар привязан к каталогу');
      onLinked();
      onClose();
    } catch {
      toast.error('Ошибка привязки товара');
    } finally {
      setLinking(false);
    }
  };

  return (
    <div style={modalStyles.overlay}>
      <div style={{ ...modalStyles.box, maxWidth: 520 }}>
        <h2 style={modalStyles.title}>Привязать к товару каталога</h2>
        <p style={{ ...modalStyles.text, marginBottom: 16 }}>
          Выберите товар из каталога для позиции <strong>«{item.name}»</strong>.
        </p>
        <div style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
          <input
            style={{ ...styles.input, flex: 1 }}
            value={query}
            onChange={e => setQuery(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter') handleSearch(); }}
            placeholder="Поиск по названию или артикулу..."
            autoFocus
          />
          <button
            onClick={handleSearch}
            disabled={searching || !query.trim()}
            style={styles.btnPrimary}
          >
            {searching ? '...' : 'Найти'}
          </button>
        </div>
        {results.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6, maxHeight: 260, overflowY: 'auto' }}>
            {results.map(p => (
              <div
                key={p.id}
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'space-between',
                  padding: '8px 12px',
                  background: '#f8fafc',
                  border: '1px solid #e2e8f0',
                  borderRadius: 7,
                  gap: 10,
                }}
              >
                <div style={{ flex: 1, minWidth: 0 }}>
                  <div style={{ fontSize: 13, fontWeight: 600, color: '#1e293b', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {p.name}
                  </div>
                  {p.sku && (
                    <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 1 }}>
                      SKU: {p.sku}
                    </div>
                  )}
                </div>
                <button
                  onClick={() => handleLink(p.id)}
                  disabled={linking}
                  style={{ ...styles.btnPrimary, padding: '5px 12px', fontSize: 12 }}
                >
                  Выбрать
                </button>
              </div>
            ))}
          </div>
        )}
        {results.length === 0 && !searching && query && (
          <div style={{ fontSize: 13, color: '#94a3b8', textAlign: 'center', padding: '12px 0' }}>
            Товары не найдены
          </div>
        )}
        <div style={{ ...modalStyles.actions, marginTop: 16 }}>
          <button onClick={onClose} style={modalStyles.btnDecline}>
            Отмена
          </button>
        </div>
      </div>
    </div>
  );
}

function ItemCard({
  item,
  onStatusChange,
  onDelete,
  onReload,
  dimmed = false,
}: {
  item: WishlistItem;
  onStatusChange: (item: WishlistItem, status: string) => void;
  onDelete: (id: number) => void;
  onReload: () => void;
  dimmed?: boolean;
}) {
  const [showLinkModal, setShowLinkModal] = useState(false);

  return (
    <div style={{ ...styles.itemCard, opacity: dimmed ? 0.6 : 1 }}>
      {showLinkModal && (
        <LinkProductModal
          item={item}
          onClose={() => setShowLinkModal(false)}
          onLinked={onReload}
        />
      )}
      <div style={{ display: 'flex', alignItems: 'flex-start', gap: 10 }}>
        <div style={{ flex: 1, minWidth: 0 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 2, flexWrap: 'wrap' }}>
            <span
              style={{
                width: 8,
                height: 8,
                borderRadius: '50%',
                background: PRIORITY_COLORS[item.priority] ?? '#6b7280',
                flexShrink: 0,
              }}
            />
            <span style={{ fontSize: 14, fontWeight: 600, color: '#1e293b' }}>
              {item.name}
            </span>
            {item.url && (
              <a href={item.url} target="_blank" rel="noreferrer" style={{ fontSize: 12, color: '#2563eb' }}>
                ↗
              </a>
            )}
            {item.product != null ? (
              <span style={styles.badgeCatalog}>Из каталога</span>
            ) : (
              <span style={styles.badgeFree}>Свободный ввод</span>
            )}
          </div>
          <div style={{ display: 'flex', gap: 12, fontSize: 12, color: '#64748b', paddingLeft: 18 }}>
            {Number(item.price) > 0 && (
              <span style={{ fontWeight: 600, color: '#1e293b' }}>
                ₽{Number(item.price).toLocaleString('ru-RU')}
              </span>
            )}
            <span style={{ color: PRIORITY_COLORS[item.priority] }}>
              {item.priority_display}
            </span>
            {item.notes && <span>{item.notes}</span>}
          </div>
        </div>
        <div style={{ display: 'flex', gap: 4, alignItems: 'center', flexShrink: 0 }}>
          {item.product == null && (
            <button
              onClick={() => setShowLinkModal(true)}
              style={styles.btnLink}
              title="Привязать к товару каталога"
            >
              🔗 Привязать
            </button>
          )}
          <select
            value={item.status}
            onChange={e => onStatusChange(item, e.target.value)}
            style={{
              fontSize: 11,
              border: '1px solid #e2e8f0',
              borderRadius: 5,
              padding: '3px 6px',
              color: STATUS_COLORS[item.status] ?? '#1e293b',
              background: '#f8fafc',
              cursor: 'pointer',
            }}
          >
            <option value="WANT">Хочу</option>
            <option value="BOUGHT">Куплено</option>
            <option value="SKIPPED">Отложено</option>
          </select>
          <button
            onClick={() => onDelete(item.id)}
            style={styles.btnDelete}
            title="Удалить"
          >
            ×
          </button>
        </div>
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  btnPrimary: {
    padding: '8px 16px',
    background: '#2563eb',
    color: '#fff',
    border: 'none',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 600,
    cursor: 'pointer',
    whiteSpace: 'nowrap',
  },
  btnSecondary: {
    padding: '8px 16px',
    background: 'transparent',
    color: '#64748b',
    border: '1px solid #e2e8f0',
    borderRadius: 7,
    fontSize: 13,
    fontWeight: 500,
    cursor: 'pointer',
  },
  btnDelete: {
    width: 24,
    height: 24,
    border: 'none',
    borderRadius: 4,
    background: '#fee2e2',
    color: '#ef4444',
    fontSize: 16,
    lineHeight: '22px',
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontWeight: 700,
  },
  btnLink: {
    padding: '3px 8px',
    background: '#eff6ff',
    color: '#2563eb',
    border: '1px solid #bfdbfe',
    borderRadius: 5,
    fontSize: 11,
    fontWeight: 600,
    cursor: 'pointer',
    whiteSpace: 'nowrap',
  },
  badgeCatalog: {
    display: 'inline-block',
    padding: '1px 7px',
    background: '#dcfce7',
    color: '#16a34a',
    borderRadius: 99,
    fontSize: 11,
    fontWeight: 600,
    flexShrink: 0,
  },
  badgeFree: {
    display: 'inline-block',
    padding: '1px 7px',
    background: '#fef9c3',
    color: '#a16207',
    borderRadius: 99,
    fontSize: 11,
    fontWeight: 600,
    flexShrink: 0,
  },
  label: { display: 'block', fontSize: 12, fontWeight: 600, color: '#64748b', marginBottom: 4 },
  input: {
    width: '100%',
    padding: '8px 10px',
    border: '1px solid #e2e8f0',
    borderRadius: 6,
    fontSize: 13,
    color: '#1e293b',
    background: '#fff',
    boxSizing: 'border-box',
  },
  aiInput: {
    borderLeft: '3px solid #2563eb',
    background: '#f8fbff',
  },
  formRow: { display: 'flex', gap: 12, alignItems: 'flex-start' },
  itemCard: {
    background: '#f8fafc',
    border: '1px solid #f1f5f9',
    borderRadius: 8,
    padding: '10px 12px',
  },
  empty: {
    textAlign: 'center',
    color: '#94a3b8',
    fontSize: 14,
    padding: '40px 20px',
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 10,
  },
  adviceBox: {
    background: '#f0f9ff',
    border: '1px solid #bae6fd',
    borderRadius: 8,
    padding: '12px 14px',
    maxHeight: 320,
    overflowY: 'auto',
  },
  adviceText: {
    margin: 0,
    fontFamily: 'inherit',
    fontSize: 13,
    color: '#0f172a',
    whiteSpace: 'pre-wrap',
    lineHeight: 1.6,
  },
};

const modalStyles: Record<string, React.CSSProperties> = {
  overlay: {
    position: 'fixed',
    inset: 0,
    background: 'rgba(15, 23, 42, 0.6)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    zIndex: 1000,
    padding: 20,
  },
  box: {
    background: '#fff',
    borderRadius: 14,
    padding: '32px 28px',
    maxWidth: 480,
    width: '100%',
    boxShadow: '0 20px 60px rgba(0,0,0,0.2)',
  },
  title: {
    fontSize: 18,
    fontWeight: 700,
    color: '#1e293b',
    marginBottom: 16,
    lineHeight: 1.3,
  },
  text: {
    fontSize: 14,
    color: '#475569',
    lineHeight: 1.6,
    marginBottom: 12,
  },
  actions: {
    display: 'flex',
    gap: 10,
    marginTop: 20,
  },
  btnAccept: {
    flex: 1,
    padding: '11px 16px',
    background: '#2563eb',
    color: '#fff',
    border: 'none',
    borderRadius: 8,
    fontSize: 14,
    fontWeight: 600,
    cursor: 'pointer',
  },
  btnDecline: {
    flex: 1,
    padding: '11px 16px',
    background: 'transparent',
    color: '#64748b',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    fontSize: 14,
    fontWeight: 500,
    cursor: 'pointer',
  },
};
