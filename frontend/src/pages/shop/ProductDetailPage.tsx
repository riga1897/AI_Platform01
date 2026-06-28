import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { getProduct } from '../../shop/api';
import type { ShopProduct } from '../../shop/types';
import { formatMoney } from '../../shop/CartContext';
import { ProductImage } from '../../components/ProductImage';
import { useProductPage } from '../../shop/ProductPageContext';

export default function ProductDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { setCurrentProduct } = useProductPage();
  const [product, setProduct] = useState<ShopProduct | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    setNotFound(false);
    getProduct(Number(id))
      .then((p) => {
        setProduct(p);
        setCurrentProduct(p);
      })
      .catch((e) => {
        if (e.response?.status === 404) setNotFound(true);
        else toast.error('Не удалось загрузить карточку');
      })
      .finally(() => setLoading(false));
    return () => setCurrentProduct(null);
  }, [id, setCurrentProduct]);

  if (loading) return <div style={{ padding: 24, color: '#94a3b8' }}>Загрузка…</div>;
  if (notFound)
    return (
      <Card title="Карточка не найдена">
        <p style={{ color: '#64748b' }}>Карточка не существует или была удалена из демо-набора.</p>
        <Link to="/shop"><Button variant="primary">← К карточкам</Button></Link>
      </Card>
    );
  if (!product) return null;

  const acceptAiEdits = () => toast.success(`Демо: правки AI по «${product.name}» приняты`);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Link to="/shop" style={{ color: '#2563eb', fontSize: 13, textDecoration: 'none' }}>← К карточкам</Link>
      <div
        style={{
          display: 'grid',
          gridTemplateColumns: 'minmax(280px, 1fr) 1.3fr',
          gap: 24,
          background: '#fff',
          border: '1px solid #e2e8f0',
          borderRadius: 12,
          padding: 24,
        }}
      >
        <ProductImage
          src={product.image_url}
          alt={product.name}
          placeholderSize={80}
          containerStyle={{
            background: '#f8fafc',
            borderRadius: 10,
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            minHeight: 320,
            padding: 16,
          }}
          imgStyle={{ maxWidth: '100%', maxHeight: 320, objectFit: 'contain' }}
        />

        <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
          <div style={{ fontSize: 11, color: '#c2410c', fontWeight: 700, textTransform: 'uppercase' }}>
            Карточка маркетплейса · WB
          </div>
          {product.brand && (
            <div style={{ fontSize: 12, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 600 }}>
              {product.brand}
            </div>
          )}
          <h2 style={{ margin: 0, fontSize: 24, color: '#1e293b' }}>{product.name}</h2>
          <div style={{ fontSize: 13, color: '#64748b' }}>
            Модель: <b>{product.model}</b>
            {product.sku && <> · SKU: <b>{product.sku}</b></>}
            {product.category_name && <> · Категория WB: <b>{product.category_name}</b></>}
          </div>

          <div style={{ fontSize: 28, fontWeight: 700, color: '#1e293b', marginTop: 4 }}>
            {formatMoney(product.price, product.currency)}
          </div>

          <div style={{ fontSize: 13, color: product.stock > 0 ? '#16a34a' : '#d97706', fontWeight: 600 }}>
            {product.stock > 0 ? `Активна · остаток для демо: ${product.stock}` : 'Требует доработки перед выгрузкой'}
          </div>

          {product.description && (
            <div style={{ fontSize: 14, color: '#475569', lineHeight: 1.55, marginTop: 8, whiteSpace: 'pre-wrap' }}>
              {product.description}
            </div>
          )}

          <div style={{ display: 'flex', gap: 10, marginTop: 12, flexWrap: 'wrap' }}>
            <Button variant="secondary" onClick={() => toast.success('Демо: AI проверяет карточку')}>
              Проверить
            </Button>
            <Button variant="primary" onClick={() => toast.success('Демо: AI предлагает описание и характеристики')}>
              Доработать AI
            </Button>
            <Button variant="ghost" onClick={acceptAiEdits} data-testid="wishlist-btn">
              Принять правки AI
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
