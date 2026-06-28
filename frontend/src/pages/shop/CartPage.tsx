import { Link } from 'react-router-dom';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { ZonePageHero } from '../../components/ZonePageHero';
import { formatMoney, useCart } from '../../shop/CartContext';

export default function CartPage() {
  const cart = useCart();

  if (cart.items.length === 0) {
    return (
      <div style={{ display: 'flex', flexDirection: 'column', gap: 18 }}>
        <ZonePageHero
          zone="shop"
          eyebrow="Корзина"
          title="Здесь появятся выбранные товары"
          subtitle="Соберите комплектацию в каталоге, сравните цены и оформите доставку одним чеком — как в обычном интернет-магазине."
        >
          <Link to="/shop" style={{ textDecoration: 'none' }}>
            <Button variant="primary">Перейти к покупкам</Button>
          </Link>
          <Link to="/wishlist" style={{ textDecoration: 'none' }}>
            <Button variant="secondary">Открыть список желаний</Button>
          </Link>
        </ZonePageHero>
        <Card title="🛒 Корзина пуста">
          <p style={{ color: '#64748b', margin: 0 }}>
            Начните с витрины — кнопка «В корзину» есть на каждой карточке товара.
          </p>
        </Card>
      </div>
    );
  }

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <ZonePageHero
        zone="shop"
        eyebrow="Оформление"
        title={`В корзине ${cart.count} поз.`}
        subtitle="Проверьте количество и перейдите к оплате. Нужна консультация — откройте AI-чат справа внизу."
      >
        <Link to="/shop" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Добавить ещё из каталога</Button>
        </Link>
      </ZonePageHero>
      <div style={{ display: 'grid', gridTemplateColumns: '1fr 320px', gap: 16, alignItems: 'start' }}>
      <Card title={`🛒 Корзина (${cart.count} шт.)`}>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          {cart.items.map((it) => (
            <div key={it.productId} style={rowStyle}>
              <div style={imgBox}>
                {it.snapshot.image_url ? (
                  <img src={it.snapshot.image_url} alt={it.snapshot.name} style={imgStyle} />
                ) : (
                  <span style={{ fontSize: 28 }}>📦</span>
                )}
              </div>
              <div style={{ flex: 1, minWidth: 0 }}>
                {it.snapshot.brand && (
                  <div style={{ fontSize: 11, color: '#64748b', fontWeight: 600, textTransform: 'uppercase' }}>
                    {it.snapshot.brand}
                  </div>
                )}
                <Link to={`/shop/products/${it.productId}`} style={{ textDecoration: 'none' }}>
                  <div style={{ fontSize: 14, fontWeight: 600, color: '#1e293b' }}>{it.snapshot.name}</div>
                </Link>
                <div style={{ fontSize: 13, color: '#64748b', marginTop: 4 }}>
                  Цена: {formatMoney(it.snapshot.price, it.snapshot.currency)}
                </div>
              </div>
              <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                <button onClick={() => cart.setQuantity(it.productId, it.quantity - 1)} style={qtyBtn}>−</button>
                <input
                  type="number"
                  min={1}
                  value={it.quantity}
                  onChange={(e) => {
                    const n = Number(e.target.value);
                    if (Number.isFinite(n)) cart.setQuantity(it.productId, Math.max(0, Math.floor(n)));
                  }}
                  style={qtyInput}
                />
                <button onClick={() => cart.setQuantity(it.productId, it.quantity + 1)} style={qtyBtn}>+</button>
              </div>
              <div style={{ minWidth: 110, textAlign: 'right', fontWeight: 700, color: '#1e293b' }}>
                {formatMoney(Number(it.snapshot.price) * it.quantity, it.snapshot.currency)}
              </div>
              <button
                onClick={() => cart.remove(it.productId)}
                style={removeBtn}
                aria-label="Удалить"
                title="Удалить"
              >
                ✕
              </button>
            </div>
          ))}
        </div>
      </Card>

      <Card title="Итого">
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 14, color: '#475569', marginBottom: 8 }}>
          <span>Товаров</span>
          <span>{cart.count}</span>
        </div>
        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 18, fontWeight: 700, color: '#1e293b', marginBottom: 16 }}>
          <span>К оплате</span>
          <span>{formatMoney(cart.total, cart.currency)}</span>
        </div>
        <Link to="/checkout">
          <Button variant="primary" size="lg" style={{ width: '100%', justifyContent: 'center' }}>
            Оформить заказ →
          </Button>
        </Link>
        <Button
          variant="ghost"
          size="sm"
          onClick={() => cart.clear()}
          style={{ width: '100%', justifyContent: 'center', marginTop: 8 }}
        >
          Очистить корзину
        </Button>
      </Card>
      </div>
    </div>
  );
}

const rowStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 12,
  padding: '12px 4px',
  borderBottom: '1px solid #f1f5f9',
};
const imgBox: React.CSSProperties = {
  width: 64,
  height: 64,
  background: '#f8fafc',
  borderRadius: 6,
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  flexShrink: 0,
};
const imgStyle: React.CSSProperties = { maxWidth: '100%', maxHeight: '100%', objectFit: 'contain' };
const qtyBtn: React.CSSProperties = {
  width: 26,
  height: 26,
  border: '1px solid #cbd5e1',
  background: '#fff',
  borderRadius: 5,
  cursor: 'pointer',
  fontSize: 14,
};
const qtyInput: React.CSSProperties = {
  width: 44,
  height: 26,
  textAlign: 'center',
  border: '1px solid #cbd5e1',
  borderRadius: 5,
  fontSize: 13,
  outline: 'none',
};
const removeBtn: React.CSSProperties = {
  border: 'none',
  background: 'transparent',
  color: '#ef4444',
  cursor: 'pointer',
  fontSize: 16,
  padding: 4,
};
