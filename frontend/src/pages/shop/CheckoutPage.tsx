import { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import toast from 'react-hot-toast';
import axios from 'axios';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { FormField, Textarea, Input } from '../../components/ui/Form';
import { checkout } from '../../shop/api';
import { formatMoney, useCart } from '../../shop/CartContext';
import SBPPaymentModal from '../../components/SBPPaymentModal';
import type { ShopOrder } from '../../shop/types';
import { featureFlags } from '../../config/featureFlags';
import { ZonePageHero } from '../../components/ZonePageHero';

export default function CheckoutPage() {
  const cart = useCart();
  const navigate = useNavigate();
  const [note, setNote] = useState('');
  const [deliveryName, setDeliveryName] = useState('');
  const [deliveryPhone, setDeliveryPhone] = useState('');
  const [deliveryCity, setDeliveryCity] = useState('');
  const [deliveryStreet, setDeliveryStreet] = useState('');
  const [deliveryBuilding, setDeliveryBuilding] = useState('');
  const [deliveryFlat, setDeliveryFlat] = useState('');
  const [deliveryZip, setDeliveryZip] = useState('');
  const [deliveryComment, setDeliveryComment] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [pendingOrders, setPendingOrders] = useState<ShopOrder[]>([]);
  const [showSBP, setShowSBP] = useState(false);

  if (cart.items.length === 0) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
        <ZonePageHero
          zone="shop"
          eyebrow="Оформление"
          title="Сначала добавьте товары в корзину"
          subtitle="Мы перенесём состав заказа, адрес и комментарий в заявку. Пустую корзину оформить нельзя — это защищает от случайных заказов."
        >
          <Link to="/shop" style={{ textDecoration: 'none' }}>
            <Button variant="primary">В каталог</Button>
          </Link>
          <Link to="/cart" style={{ textDecoration: 'none' }}>
            <Button variant="secondary">Открыть корзину</Button>
          </Link>
        </ZonePageHero>
        <Card title="Нечего оформлять">
          <p style={{ color: '#64748b', margin: 0 }}>Корзина пуста — выберите позиции на витрине.</p>
        </Card>
      </div>
    );
  }

  const buildDeliveryNote = (): string => {
    const lines: string[] = [];
    if (
      deliveryName ||
      deliveryPhone ||
      deliveryCity ||
      deliveryStreet ||
      deliveryBuilding ||
      deliveryFlat ||
      deliveryZip ||
      deliveryComment
    ) {
      lines.push('— Адрес доставки (витрина, в API пока в составе примечания) —');
      if (deliveryName) lines.push(`Получатель: ${deliveryName}`);
      if (deliveryPhone) lines.push(`Телефон: ${deliveryPhone}`);
      if (deliveryCity || deliveryStreet || deliveryBuilding || deliveryFlat || deliveryZip) {
        lines.push(
          `Адрес: ${[deliveryZip, deliveryCity, deliveryStreet, deliveryBuilding, deliveryFlat].filter(Boolean).join(', ')}`,
        );
      }
      if (deliveryComment) lines.push(`Комментарий курьеру: ${deliveryComment}`);
    }
    const extra = note.trim();
    return [lines.join('\n'), extra].filter(Boolean).join('\n\n');
  };

  const createOrders = async (): Promise<ShopOrder[] | null> => {
    setSubmitting(true);
    try {
      const orders = await checkout({
        items: cart.items.map((it) => ({ product_id: it.productId, quantity: it.quantity })),
        note: buildDeliveryNote(),
      });
      return orders;
    } catch (e: unknown) {
      let msg = 'Не удалось оформить заказ';
      if (axios.isAxiosError(e)) {
        const data = e.response?.data as Record<string, unknown> | undefined;
        if (data?.detail) msg = String(data.detail);
        else if (data?.items) msg = `Проблема с товарами: ${JSON.stringify(data.items)}`;
      }
      toast.error(msg);
      return null;
    } finally {
      setSubmitting(false);
    }
  };

  const handleSBP = async () => {
    const orders = await createOrders();
    if (!orders || orders.length === 0) return;
    if (orders.length > 1) {
      // СБП работает с одной попыткой оплаты на заказ. Для корзины с несколькими
      // продавцами заказы создаются как PENDING, а пользователь оплачивает их в «Моих заказах».
      const ids = orders.map((o) => `#${o.id}`).join(', ');
      toast.success(
        `Созданы заказы ${ids}. Оплатите каждый заказ отдельно из раздела «Мои заказы».`,
        { duration: 6000 },
      );
      cart.clear();
      navigate('/orders');
      return;
    }
    setPendingOrders(orders);
    setShowSBP(true);
  };

  const handlePlain = async () => {
    const orders = await createOrders();
    if (!orders || orders.length === 0) return;
    if (orders.length === 1) {
      toast.success(`Заказ #${orders[0].id} создан!`);
      cart.clear();
      navigate(`/order-success/${orders[0].id}`);
    } else {
      const ids = orders.map((o) => `#${o.id}`).join(', ');
      toast.success(`Созданы заказы ${ids} (по одному на каждого продавца)`);
      cart.clear();
      navigate('/orders');
    }
  };

  // Модальное окно СБП показываем только для checkout с одним продавцом.
  const handleSBPSuccess = () => {
    if (pendingOrders.length === 0) return;
    toast.success(`Заказ #${pendingOrders[0].id} оплачен через СБП!`);
    cart.clear();
    setShowSBP(false);
    navigate(`/order-success/${pendingOrders[0].id}`);
  };

  const handleSBPClose = () => {
    setShowSBP(false);
    if (pendingOrders.length > 0) {
      toast.success(`Заказ #${pendingOrders[0].id} создан. Оплата ожидается.`);
      cart.clear();
      navigate(`/order-success/${pendingOrders[0].id}`);
    }
  };

  const firstPendingOrder = pendingOrders[0] ?? null;

  return (
    <>
      <ZonePageHero
        zone="shop"
        eyebrow="Чекаут"
        title="Проверьте состав и адрес доставки"
        subtitle="Данные адреса попадают в примечание к заказу. После создания заказа оплату можно завершить из раздела «Мои заказы»."
      >
        <Link to="/cart" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Назад в корзину</Button>
        </Link>
      </ZonePageHero>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 320px', gap: 16, alignItems: 'start' }}>
        <Card title="Оформление заказа">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            <h3 style={{ margin: 0, fontSize: 14, color: '#475569' }}>Состав заказа</h3>
            {cart.items.map((it) => (
              <div key={it.productId} style={lineStyle}>
                <div>
                  <div style={{ fontWeight: 600, color: '#1e293b', fontSize: 14 }}>{it.snapshot.name}</div>
                  <div style={{ fontSize: 12, color: '#64748b' }}>
                    {formatMoney(it.snapshot.price, it.snapshot.currency)} × {it.quantity}
                  </div>
                </div>
                <div style={{ fontWeight: 700, color: '#1e293b' }}>
                  {formatMoney(Number(it.snapshot.price) * it.quantity, it.snapshot.currency)}
                </div>
              </div>
            ))}

            <h3 style={{ margin: '8px 0 0', fontSize: 14, color: '#475569' }}>Адрес доставки</h3>
            <p style={{ margin: 0, fontSize: 12, color: '#94a3b8' }}>
              Поля сохраняются в примечании к заказу; отдельный API адреса — в планах (см. README / roadmap).
            </p>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 10 }}>
              <FormField label="Получатель">
                <Input value={deliveryName} onChange={(e) => setDeliveryName(e.target.value)} placeholder="ФИО" />
              </FormField>
              <FormField label="Телефон">
                <Input value={deliveryPhone} onChange={(e) => setDeliveryPhone(e.target.value)} placeholder="+7…" />
              </FormField>
              <FormField label="Город">
                <Input value={deliveryCity} onChange={(e) => setDeliveryCity(e.target.value)} />
              </FormField>
              <FormField label="Индекс">
                <Input value={deliveryZip} onChange={(e) => setDeliveryZip(e.target.value)} />
              </FormField>
              <div style={{ gridColumn: '1 / -1' }}>
                <FormField label="Улица">
                  <Input value={deliveryStreet} onChange={(e) => setDeliveryStreet(e.target.value)} />
                </FormField>
              </div>
              <FormField label="Дом / корпус">
                <Input value={deliveryBuilding} onChange={(e) => setDeliveryBuilding(e.target.value)} />
              </FormField>
              <FormField label="Квартира / офис">
                <Input value={deliveryFlat} onChange={(e) => setDeliveryFlat(e.target.value)} />
              </FormField>
            </div>
            <FormField label="Комментарий курьеру">
              <Textarea
                placeholder="Подъезд, домофон, время доставки"
                value={deliveryComment}
                onChange={(e) => setDeliveryComment(e.target.value)}
                rows={2}
              />
            </FormField>

            <FormField label="Примечание к заказу (необязательно)">
              <Textarea
                placeholder="Например: позвонить за час до доставки"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                maxLength={2000}
                rows={3}
              />
            </FormField>
          </div>
        </Card>

        <Card title="К оплате">
          <div style={summaryRow}><span>Товаров</span><span>{cart.count}</span></div>
          <div style={{ ...summaryRow, fontSize: 18, fontWeight: 700, color: '#1e293b', marginTop: 8 }}>
            <span>Итого</span>
            <span>{formatMoney(cart.total, cart.currency)}</span>
          </div>

          {!featureFlags.payments && (
            <p style={{ fontSize: 13, color: '#b45309' }}>
              Оплата отключена флагом <code>VITE_ENABLE_PAYMENTS</code>. Включите в .env для демо.
            </p>
          )}
          {featureFlags.payments && featureFlags.sbp && (
            <>
              <div style={sbpBannerStyle}>
                ⚠️ Тестовый режим — реальные средства не списываются (СБП-first для РФ)
              </div>
              <Button
                variant="primary"
                size="lg"
                onClick={handleSBP}
                loading={submitting}
                style={{
                  width: '100%',
                  justifyContent: 'center',
                  marginTop: 12,
                  background: '#1a56db',
                  borderColor: '#1e40af',
                }}
              >
                <span style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                  <svg width="28" height="18" viewBox="0 0 280 180" fill="none" xmlns="http://www.w3.org/2000/svg" aria-label="СБП">
                    <rect width="280" height="180" rx="16" fill="#1A56DB" />
                    <text
                      x="50%"
                      y="54%"
                      dominantBaseline="middle"
                      textAnchor="middle"
                      fill="#ffffff"
                      fontSize="72"
                      fontFamily="Arial, sans-serif"
                      fontWeight="700"
                    >
                      СБП
                    </text>
                  </svg>
                  Оплатить через СБП
                </span>
              </Button>
              <div style={{ textAlign: 'center', fontSize: 12, color: '#94a3b8', margin: '8px 0' }}>или</div>
            </>
          )}
          {featureFlags.payments && (
            <Button
              variant="secondary"
              size="lg"
              onClick={handlePlain}
              loading={submitting}
              style={{ width: '100%', justifyContent: 'center' }}
            >
              Подтвердить без оплаты
            </Button>
          )}
          <Link to="/cart">
            <Button variant="ghost" size="sm" style={{ width: '100%', justifyContent: 'center', marginTop: 8 }}>
              ← Вернуться в корзину
            </Button>
          </Link>
        </Card>
      </div>

      {showSBP && firstPendingOrder && (
        <SBPPaymentModal
          orderId={firstPendingOrder.id}
          amount={Number(firstPendingOrder.total_amount)}
          currency={firstPendingOrder.currency}
          onClose={handleSBPClose}
          onSuccess={handleSBPSuccess}
        />
      )}
    </>
  );
}

const lineStyle: React.CSSProperties = {
  display: 'flex',
  justifyContent: 'space-between',
  alignItems: 'center',
  padding: '8px 0',
  borderBottom: '1px solid #f1f5f9',
};
const summaryRow: React.CSSProperties = {
  display: 'flex',
  justifyContent: 'space-between',
  fontSize: 14,
  color: '#475569',
};
const sbpBannerStyle: React.CSSProperties = {
  background: '#fef9c3',
  color: '#854d0e',
  borderRadius: 6,
  padding: '6px 10px',
  fontSize: 11,
  textAlign: 'center',
  marginTop: 12,
  border: '1px solid #fde68a',
};
