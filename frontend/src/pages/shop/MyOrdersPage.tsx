import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { ZonePageHero } from '../../components/ZonePageHero';
import { listMyOrders, payOrder } from '../../shop/api';
import type { ShopOrder } from '../../shop/types';
import { formatMoney } from '../../shop/CartContext';

const STATUS_COLORS: Record<string, string> = {
  PENDING: '#f59e0b',
  CONFIRMED: '#2563eb',
  SHIPPED: '#0ea5e9',
  DELIVERED: '#22c55e',
  CANCELLED: '#94a3b8',
  PAID_TEST: '#2563eb',
};

export default function MyOrdersPage() {
  const [orders, setOrders] = useState<ShopOrder[]>([]);
  const [loading, setLoading] = useState(true);
  const [paying, setPaying] = useState<number | null>(null);

  const fetchOrders = () => {
    setLoading(true);
    listMyOrders()
      .then(setOrders)
      .catch(() => toast.error('Не удалось загрузить заказы'))
      .finally(() => setLoading(false));
  };

  useEffect(() => {
    fetchOrders();
  }, []);

  const handlePay = async (orderId: number) => {
    setPaying(orderId);
    try {
      const updated = await payOrder(orderId);
      setOrders((prev) => prev.map((o) => (o.id === orderId ? updated : o)));
      toast.success(`Заказ #${orderId} успешно оплачен!`);
    } catch {
      toast.error('Ошибка оплаты. Попробуйте ещё раз.');
    } finally {
      setPaying(null);
    }
  };

  if (loading) return <div style={{ padding: 24, color: '#94a3b8' }}>Загрузка…</div>;

  if (orders.length === 0) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
        <ZonePageHero
          zone="shop"
          eyebrow="Покупки"
          title="История заказов пока пуста"
          subtitle="Оформите первый заказ из каталога — здесь появятся статусы, суммы и кнопки оплаты для незавершённых счетов."
        >
          <Link to="/shop" style={{ textDecoration: 'none' }}>
            <Button variant="primary">Перейти в каталог</Button>
          </Link>
          <Link to="/wishlist" style={{ textDecoration: 'none' }}>
            <Button variant="secondary">Список желаний</Button>
          </Link>
        </ZonePageHero>
        <Card title="📋 Мои заказы">
          <p style={{ color: '#64748b', margin: 0 }}>Заказов ещё не было — начните с витрины.</p>
        </Card>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <ZonePageHero
        zone="shop"
        eyebrow="Покупки"
        title="Мои заказы"
        subtitle="Отслеживайте статусы и оплачивайте счета. Несколько продавцов — несколько заказов: так устроена витрина маркетплейса."
      >
        <Link to="/shop" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Новая покупка в каталоге</Button>
        </Link>
      </ZonePageHero>
      {orders.map((o) => (
        <Card key={o.id}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 12 }}>
            <div>
              <div style={{ fontSize: 16, fontWeight: 700, color: '#1e293b' }}>Заказ #{o.id}</div>
              <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
                от {new Date(o.created_at).toLocaleString('ru-RU')}
              </div>
              <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
                Продавец: <b>{o.seller_node_name}</b>
              </div>
            </div>
            <div style={{ textAlign: 'right' }}>
              <span
                style={{
                  display: 'inline-block',
                  padding: '4px 10px',
                  borderRadius: 999,
                  background: `${STATUS_COLORS[o.status] || '#94a3b8'}22`,
                  color: STATUS_COLORS[o.status] || '#94a3b8',
                  fontSize: 12,
                  fontWeight: 700,
                }}
              >
                {o.status_display}
              </span>
              <div style={{ fontSize: 18, fontWeight: 700, color: '#1e293b', marginTop: 6 }}>
                {formatMoney(o.total_amount, o.currency)}
              </div>
            </div>
          </div>

          <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 10 }}>
            {o.items.map((it) => (
              <div key={it.id} style={itemRow}>
                <span style={{ flex: 1, color: '#1e293b' }}>{it.product_name}</span>
                <span style={{ color: '#64748b', fontSize: 13 }}>× {it.quantity}</span>
                <span style={{ minWidth: 100, textAlign: 'right', fontWeight: 600, color: '#1e293b' }}>
                  {formatMoney(it.line_total, o.currency)}
                </span>
              </div>
            ))}
          </div>

          {o.note && (
            <div style={{ marginTop: 10, fontSize: 13, color: '#64748b', fontStyle: 'italic' }}>
              📝 {o.note}
            </div>
          )}

          {o.status === 'PENDING' && (
            <div style={{ marginTop: 12, borderTop: '1px solid #f1f5f9', paddingTop: 12 }}>
              <Button
                variant="primary"
                onClick={() => handlePay(o.id)}
                disabled={paying === o.id}
              >
                {paying === o.id ? '⏳ Обработка…' : '💳 Оплатить'}
              </Button>
              <span style={{ marginLeft: 10, fontSize: 12, color: '#94a3b8' }}>
                Тестовый режим — реальные средства не списываются
              </span>
            </div>
          )}
        </Card>
      ))}
    </div>
  );
}

const itemRow: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 10,
  padding: '6px 0',
  fontSize: 14,
};
