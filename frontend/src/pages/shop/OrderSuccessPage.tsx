import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { listMyOrders } from '../../shop/api';
import type { ShopOrder } from '../../shop/types';
import { formatMoney } from '../../shop/CartContext';

export default function OrderSuccessPage() {
  const { id } = useParams<{ id: string }>();
  const [order, setOrder] = useState<ShopOrder | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!id) return;
    listMyOrders()
      .then((orders) => {
        const found = orders.find((o) => o.id === Number(id));
        setOrder(found ?? null);
      })
      .catch(() => toast.error('Не удалось загрузить заказ'))
      .finally(() => setLoading(false));
  }, [id]);

  return (
    <div style={{ maxWidth: 600, margin: '0 auto' }}>
      <Card>
        <div style={{ textAlign: 'center', padding: '24px 8px' }}>
          <div style={{ fontSize: 64, marginBottom: 12 }}>🎉</div>
          <h1 style={{ margin: 0, fontSize: 26, color: '#1e293b' }}>Спасибо за заказ!</h1>
          {id && (
            <div style={{ fontSize: 16, color: '#475569', marginTop: 10 }}>
              Ваш заказ <b>#{id}</b> принят и ожидает подтверждения продавца.
            </div>
          )}
          {loading && (
            <div style={{ marginTop: 16, color: '#94a3b8', fontSize: 13 }}>Загружаем детали…</div>
          )}
          {order && (
            <div style={summaryBox}>
              <div style={summaryRow}>
                <span>Продавец</span>
                <b>{order.seller_node_name}</b>
              </div>
              <div style={summaryRow}>
                <span>Позиций</span>
                <b>{order.items.length}</b>
              </div>
              <div style={{ ...summaryRow, fontSize: 18, color: '#1e293b', marginTop: 6 }}>
                <span>Сумма</span>
                <b>{formatMoney(order.total_amount, order.currency)}</b>
              </div>
            </div>
          )}
          <div style={{ display: 'flex', gap: 10, justifyContent: 'center', marginTop: 24 }}>
            <Link to="/orders">
              <Button variant="primary">📋 Мои заказы</Button>
            </Link>
            <Link to="/shop">
              <Button variant="secondary">← В каталог</Button>
            </Link>
          </div>
        </div>
      </Card>
    </div>
  );
}

const summaryBox: React.CSSProperties = {
  marginTop: 20,
  padding: 16,
  background: '#f8fafc',
  borderRadius: 8,
  textAlign: 'left',
};
const summaryRow: React.CSSProperties = {
  display: 'flex',
  justifyContent: 'space-between',
  fontSize: 14,
  color: '#475569',
  padding: '4px 0',
};
