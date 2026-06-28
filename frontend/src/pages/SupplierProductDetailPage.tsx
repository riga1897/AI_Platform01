import { useEffect, useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import toast from 'react-hot-toast';
import api from '../api/client';
import type { GenerateProductDescriptionRequest, GenerateProductDescriptionResponse } from '../api/types';
import { ProductImage } from '../components/ProductImage';
import { RfqModal } from '../components/RfqModal';
import { useAuth } from '../auth/AuthContext';

interface Supplier {
  id: number;
  name: string;
  node_type: string;
  node_type_display: string;
  city: string;
  country: string;
}

interface CatalogProduct {
  id: number;
  name: string;
  model: string;
  brand: string;
  description: string;
  price: string;
  currency: string;
  stock: number;
  category: number | null;
  category_name: string | null;
  image_url: string;
  supplier: Supplier | null;
}

export default function SupplierProductDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { user } = useAuth();
  const [product, setProduct] = useState<CatalogProduct | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [rfqOpen, setRfqOpen] = useState(false);

  const [editingDescription, setEditingDescription] = useState(false);
  const [draftDescription, setDraftDescription] = useState('');
  const [aiPreview, setAiPreview] = useState<string | null>(null);
  const [aiLoading, setAiLoading] = useState(false);
  const [saveLoading, setSaveLoading] = useState(false);

  // Только сотрудники и администраторы могут сохранять описания в карточку товара.
  // B2B-пользователи покупают товары, но не владеют карточками и не меняют данные.
  const canSave =
    user?.account_type === 'EMPLOYEE' ||
    user?.account_type === 'ADMIN' ||
    (user as { is_staff?: boolean } | null)?.is_staff === true;

  useEffect(() => {
    if (!id) return;
    setLoading(true);
    setNotFound(false);
    api
      .get<CatalogProduct>(`/api/v1/supplier-catalog/${id}/`)
      .then((r) => {
        setProduct(r.data);
        setDraftDescription(r.data.description || '');
      })
      .catch((e) => {
        if (e?.response?.status === 404) setNotFound(true);
        else toast.error('Не удалось загрузить товар');
      })
      .finally(() => setLoading(false));
  }, [id]);

  const generateAi = async () => {
    if (!product) return;
    if (canSave && product.description && !editingDescription) {
      const confirmed = window.confirm(
        'Текущее описание будет заменено AI-сгенерированным. Продолжить?'
      );
      if (!confirmed) return;
    }
    setAiLoading(true);
    try {
      const characteristics = [
        `Цена: ${product.price} ${product.currency}`,
        `На складе: ${product.stock} шт.`,
      ]
        .filter(Boolean)
        .join(', ');
      const payload: GenerateProductDescriptionRequest = {
        name: product.name,
        brand: product.brand || '',
        model: product.model || '',
        category: product.category_name || '',
        characteristics,
      };
      const res = await api.post<GenerateProductDescriptionResponse>('/api/v1/ai/generate-product-description/', payload);
      if (canSave) {
        setDraftDescription(res.data.description);
        setEditingDescription(true);
        toast.success('AI-описание сгенерировано — отредактируйте и сохраните');
      } else {
        setAiPreview(res.data.description);
        toast.success('AI-описание сгенерировано');
      }
    } catch {
      toast.error('Не удалось сгенерировать описание');
    } finally {
      setAiLoading(false);
    }
  };

  const saveDescription = async () => {
    if (!product) return;
    setSaveLoading(true);
    try {
      await api.patch(`/api/v1/products/${product.id}/`, {
        description: draftDescription,
      });
      setProduct(prev => prev ? { ...prev, description: draftDescription } : prev);
      setEditingDescription(false);
      toast.success('Описание сохранено');
    } catch {
      toast.error('Не удалось сохранить описание');
    } finally {
      setSaveLoading(false);
    }
  };

  const cancelEdit = () => {
    setDraftDescription(product?.description || '');
    setEditingDescription(false);
  };

  if (loading) return <div style={{ padding: 24, color: '#94a3b8' }}>Загрузка…</div>;
  if (notFound)
    return (
      <div style={{ maxWidth: 720, margin: '0 auto' }}>
        <h2 style={{ color: '#1e293b' }}>Товар не найден</h2>
        <p style={{ color: '#64748b' }}>Похоже, такой товар не существует или закончился.</p>
        <Link to="/supplier-catalog" style={{ color: '#2563eb' }}>
          ← В каталог B2B
        </Link>
      </div>
    );
  if (!product) return null;

  const openRfq = () => {
    if (!product.supplier) {
      toast.error('У этого товара не указан поставщик');
      return;
    }
    setRfqOpen(true);
  };

  const hasDescription = Boolean(product.description);

  return (
    <div style={{ maxWidth: 1000, margin: '0 auto', display: 'flex', flexDirection: 'column', gap: 16 }}>
      <Link to="/b2b/catalog" style={{ color: '#2563eb', fontSize: 13, textDecoration: 'none' }}>
        ← В каталог B2B
      </Link>

      <div
        className="b2b-product-detail"
        style={{
          display: 'grid',
          gridTemplateColumns: 'minmax(260px, 1fr) 1.4fr',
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
          {product.brand && (
            <div
              style={{
                fontSize: 12,
                color: '#64748b',
                textTransform: 'uppercase',
                letterSpacing: '0.05em',
                fontWeight: 600,
              }}
            >
              {product.brand}
            </div>
          )}
          <h2 style={{ margin: 0, fontSize: 24, color: '#1e293b' }}>{product.name}</h2>
          <div style={{ fontSize: 13, color: '#64748b' }}>
            Модель: <b>{product.model}</b>
            {product.category_name && (
              <>
                {' '}
                · Категория: <b>{product.category_name}</b>
              </>
            )}
          </div>

          <div style={{ fontSize: 28, fontWeight: 700, color: '#1e293b', marginTop: 4 }}>
            {parseFloat(product.price).toLocaleString('ru-RU')} {product.currency === 'RUB' ? '₽' : product.currency}
          </div>

          <div
            style={{
              fontSize: 13,
              color: product.stock > 0 ? '#16a34a' : '#ef4444',
              fontWeight: 600,
            }}
          >
            {product.stock > 0 ? `✓ В наличии: ${product.stock} шт.` : '✗ Нет в наличии'}
          </div>

          {product.supplier && (
            <div
              style={{
                background: '#f8fafc',
                borderRadius: 8,
                padding: '10px 14px',
                fontSize: 13,
                color: '#334155',
                marginTop: 4,
              }}
            >
              <div style={{ fontWeight: 600 }}>🏭 {product.supplier.name}</div>
              <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>
                {product.supplier.node_type_display}
                {product.supplier.city && ` · ${product.supplier.city}`}
                {product.supplier.country && `, ${product.supplier.country}`}
              </div>
            </div>
          )}

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(3, minmax(0, 1fr))',
              gap: 8,
              marginTop: 4,
            }}
          >
            <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 8, padding: 10 }}>
              <div style={{ fontSize: 10, color: '#64748b', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Спрос</div>
              <div style={{ fontSize: 12, color: '#0f172a', fontWeight: 700, marginTop: 4 }}>Проверить в Shop/AI</div>
            </div>
            <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 8, padding: 10 }}>
              <div style={{ fontSize: 10, color: '#64748b', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Закупка</div>
              <div style={{ fontSize: 12, color: '#0f172a', fontWeight: 700, marginTop: 4 }}>Собрать RFQ</div>
            </div>
            <div style={{ background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 8, padding: 10 }}>
              <div style={{ fontSize: 10, color: '#64748b', fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.05em' }}>Риск</div>
              <div style={{ fontSize: 12, color: product.stock < 5 ? '#b45309' : '#166534', fontWeight: 700, marginTop: 4 }}>
                {product.stock < 5 ? 'Низкий остаток' : 'Остаток есть'}
              </div>
            </div>
          </div>

          <div style={{ marginTop: 8 }}>
            <div style={{ fontSize: 11, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: 6 }}>
              Описание товара
            </div>

            {canSave && editingDescription ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <textarea
                  value={draftDescription}
                  onChange={e => setDraftDescription(e.target.value)}
                  rows={6}
                  style={{
                    width: '100%',
                    padding: '10px 12px',
                    border: '1.5px solid #6366f1',
                    borderRadius: 8,
                    fontSize: 13,
                    color: '#1e293b',
                    lineHeight: 1.55,
                    resize: 'vertical',
                    outline: 'none',
                    boxSizing: 'border-box',
                    fontFamily: 'inherit',
                    background: '#fafafe',
                  }}
                />
                <div style={{ display: 'flex', gap: 8 }}>
                  <button
                    onClick={saveDescription}
                    disabled={saveLoading}
                    style={{
                      padding: '8px 18px',
                      background: '#2563eb',
                      color: '#fff',
                      border: 'none',
                      borderRadius: 7,
                      fontSize: 13,
                      cursor: saveLoading ? 'not-allowed' : 'pointer',
                      fontWeight: 600,
                      opacity: saveLoading ? 0.7 : 1,
                    }}
                  >
                    {saveLoading ? 'Сохранение…' : '💾 Сохранить'}
                  </button>
                  <button
                    onClick={cancelEdit}
                    disabled={saveLoading}
                    style={{
                      padding: '8px 14px',
                      background: '#f1f5f9',
                      color: '#64748b',
                      border: '1px solid #e2e8f0',
                      borderRadius: 7,
                      fontSize: 13,
                      cursor: 'pointer',
                    }}
                  >
                    Отмена
                  </button>
                </div>
              </div>
            ) : aiPreview && !canSave ? (
              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div
                  style={{
                    fontSize: 13,
                    color: '#475569',
                    lineHeight: 1.55,
                    whiteSpace: 'pre-wrap',
                    background: '#f8fafc',
                    border: '1px solid #e2e8f0',
                    borderRadius: 8,
                    padding: '10px 12px',
                  }}
                >
                  {aiPreview}
                </div>
                <div style={{ fontSize: 12, color: '#94a3b8', fontStyle: 'italic' }}>
                  Только просмотр. Обратитесь к поставщику для сохранения описания.
                </div>
                <button
                  onClick={() => setAiPreview(null)}
                  style={{
                    alignSelf: 'flex-start',
                    padding: '5px 12px',
                    background: '#f1f5f9',
                    color: '#64748b',
                    border: '1px solid #e2e8f0',
                    borderRadius: 6,
                    fontSize: 12,
                    cursor: 'pointer',
                  }}
                >
                  Скрыть
                </button>
              </div>
            ) : hasDescription ? (
              <div
                style={{
                  fontSize: 14,
                  color: '#475569',
                  lineHeight: 1.55,
                  whiteSpace: 'pre-wrap',
                  cursor: 'text',
                }}
                title={canSave ? 'Нажмите «Редактировать» чтобы изменить описание' : undefined}
              >
                {product.description}
              </div>
            ) : (
              <div style={{ fontSize: 13, color: '#94a3b8', fontStyle: 'italic' }}>
                {canSave
                  ? 'Описание не заполнено. Сгенерируйте с помощью AI или введите вручную.'
                  : 'Описание не заполнено.'}
              </div>
            )}
          </div>

          <div style={{ display: 'flex', gap: 10, marginTop: 12, flexWrap: 'wrap' }}>
            <button
              onClick={generateAi}
              disabled={aiLoading || saveLoading}
              style={{
                padding: '10px 16px',
                background: '#f0fdf4',
                color: '#16a34a',
                border: '1px solid #bbf7d0',
                borderRadius: 8,
                fontSize: 14,
                cursor: aiLoading ? 'not-allowed' : 'pointer',
                fontWeight: 600,
                opacity: aiLoading ? 0.7 : 1,
              }}
            >
              {aiLoading ? '⏳ Генерация...' : hasDescription ? '🔄 Перегенерировать' : '✨ AI-описание'}
            </button>
            {canSave && !editingDescription && (
              <button
                onClick={() => setEditingDescription(true)}
                style={{
                  padding: '10px 16px',
                  background: '#f8fafc',
                  color: '#334155',
                  border: '1px solid #e2e8f0',
                  borderRadius: 8,
                  fontSize: 14,
                  cursor: 'pointer',
                  fontWeight: 600,
                }}
              >
                ✏️ Редактировать
              </button>
            )}
            <button
              onClick={openRfq}
              style={{
                padding: '10px 16px',
                background: '#2563eb',
                color: '#fff',
                border: 'none',
                borderRadius: 8,
                fontSize: 14,
                cursor: 'pointer',
                fontWeight: 600,
              }}
            >
              📋 Создать заявку
            </button>
          </div>
        </div>
      </div>

      {rfqOpen && product.supplier && (
        <RfqModal
          product={{
            id: product.id,
            name: product.name,
            price: product.price,
            supplier: { id: product.supplier.id, name: product.supplier.name },
          }}
          onClose={() => setRfqOpen(false)}
        />
      )}
    </div>
  );
}
