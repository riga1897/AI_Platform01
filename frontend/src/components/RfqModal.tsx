import { useState, useEffect } from 'react';
import toast from 'react-hot-toast';
import api from '../api/client';

export interface RfqModalProduct {
  id: number;
  name: string;
  price: string;
  supplier: { id: number; name: string } | null;
}

interface RfqFormItem {
  product_id: number;
  product_name: string;
  quantity: number;
  unit_price: string;
}

interface RecommendedSupplier {
  id: number;
  name: string;
  node_type_display?: string;
  quantity_available?: number;
  explanation?: string;
}

interface Props {
  product: RfqModalProduct;
  onClose: () => void;
  onCreated?: () => void;
}

export function RfqModal({ product, onClose, onCreated }: Props) {
  const [items, setItems] = useState<RfqFormItem[]>([
    { product_id: product.id, product_name: product.name, quantity: 1, unit_price: product.price },
  ]);
  const [note, setNote] = useState('');
  const [submitting, setSubmitting] = useState(false);
  const [recommendation, setRecommendation] = useState<RecommendedSupplier | null>(null);
  const [recLoading, setRecLoading] = useState(false);

  useEffect(() => {
    let cancelled = false;
    setRecLoading(true);
    api
      .get<{ recommended_supplier: RecommendedSupplier | null; explanation?: string }>(
        `/api/v1/b2b/supplier-recommendation/?product_id=${product.id}`,
      )
      .then((r) => {
        if (!cancelled) setRecommendation(r.data.recommended_supplier ?? null);
      })
      .catch(() => {})
      .finally(() => { if (!cancelled) setRecLoading(false); });
    return () => { cancelled = true; };
  }, [product.id]);

  // Используем рекомендованного поставщика (если есть), иначе поставщика товара
  const effectiveSupplierNode = recommendation?.id ?? product.supplier?.id ?? null;

  const submit = async () => {
    setSubmitting(true);
    try {
      await api.post('/api/v1/rfq/', {
        supplier_node: effectiveSupplierNode ?? undefined,
        note,
        items: items.map((i) => ({
          product: i.product_id,
          quantity: i.quantity,
          unit_price: i.unit_price || undefined,
        })),
      });
      toast.success('Заявка на закупку создана');
      onCreated?.();
      onClose();
    } catch {
      toast.error('Ошибка при создании заявки');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={s.overlay} onClick={onClose}>
      <div style={s.modal} onClick={(e) => e.stopPropagation()}>
        <h3 style={s.title}>Заявка на закупку</h3>
        <p style={s.supplier}>
          Поставщик:{' '}
          <strong>
            {recommendation ? recommendation.name : (product.supplier?.name ?? '—')}
          </strong>
          {recommendation && product.supplier && recommendation.id !== product.supplier.id && (
            <span style={s.supplierOrig}> (был: {product.supplier.name})</span>
          )}
        </p>

        {/* Рекомендация поставщика */}
        {!recLoading && recommendation && (
          <div style={s.recommendation}>
            <span style={s.recIcon}>🎯</span>
            <div>
              <div style={s.recTitle}>Рекомендован: <strong>{recommendation.name}</strong></div>
              {recommendation.explanation && (
                <div style={s.recDesc}>{recommendation.explanation}</div>
              )}
              {(recommendation.quantity_available ?? 0) > 0 && (
                <div style={s.recStock}>Остаток: {recommendation.quantity_available} ед.</div>
              )}
            </div>
          </div>
        )}

        <div style={s.section}>
          <label style={s.label}>Позиции заявки</label>
          {items.map((item, i) => (
            <div key={i} style={s.itemRow}>
              <input
                value={item.product_name}
                readOnly
                style={{ ...s.input, flex: 3, background: '#f8fafc', color: '#64748b' }}
                title="Название товара"
              />
              <input
                type="number"
                min={1}
                value={item.quantity}
                onChange={(e) =>
                  setItems((prev) =>
                    prev.map((it, idx) =>
                      idx === i ? { ...it, quantity: parseInt(e.target.value) || 1 } : it,
                    ),
                  )
                }
                style={{ ...s.input, flex: 1 }}
                placeholder="Кол-во"
              />
              <input
                type="number"
                min={0}
                value={item.unit_price}
                onChange={(e) =>
                  setItems((prev) =>
                    prev.map((it, idx) => (idx === i ? { ...it, unit_price: e.target.value } : it))
                  )
                }
                style={{ ...s.input, flex: 2 }}
                placeholder="Цена, ₽"
              />
              {items.length > 1 && (
                <button
                  onClick={() => setItems((prev) => prev.filter((_, idx) => idx !== i))}
                  style={s.removeBtn}
                >
                  ✕
                </button>
              )}
            </div>
          ))}
        </div>

        <div style={s.section}>
          <label style={s.label}>Комментарий</label>
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            style={s.textarea}
            placeholder="Требования, срок, условия..."
            rows={3}
          />
        </div>

        <div style={s.footer}>
          <button onClick={onClose} style={s.cancelBtn}>
            Отмена
          </button>
          <button onClick={submit} disabled={submitting} style={s.submitBtn}>
            {submitting ? 'Отправка...' : 'Отправить заявку'}
          </button>
        </div>
      </div>
    </div>
  );
}

const s: Record<string, React.CSSProperties> = {
  overlay: {
    position: 'fixed',
    inset: 0,
    background: 'rgba(0,0,0,0.4)',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    zIndex: 1000,
  },
  modal: {
    background: '#fff',
    borderRadius: 14,
    padding: 28,
    width: '100%',
    maxWidth: 560,
    maxHeight: '90vh',
    overflow: 'auto',
    boxShadow: '0 20px 60px rgba(0,0,0,0.15)',
  },
  title: { fontSize: 18, fontWeight: 700, color: '#1e293b', margin: '0 0 8px' },
  supplier: { fontSize: 13, color: '#64748b', margin: '0 0 12px' },
  supplierOrig: { fontSize: 12, color: '#94a3b8' },
  recommendation: {
    display: 'flex',
    gap: 10,
    alignItems: 'flex-start',
    background: '#f0f9ff',
    border: '1px solid #bae6fd',
    borderRadius: 8,
    padding: '10px 14px',
    marginBottom: 16,
  },
  recIcon: { fontSize: 18, marginTop: 1 },
  recTitle: { fontSize: 13, color: '#0c4a6e', marginBottom: 2 },
  recDesc: { fontSize: 12, color: '#0369a1' },
  recStock: { fontSize: 12, color: '#16a34a', fontWeight: 600, marginTop: 3 },
  section: { marginBottom: 16 },
  label: {
    display: 'block',
    fontSize: 12,
    fontWeight: 600,
    color: '#475569',
    marginBottom: 6,
    textTransform: 'uppercase',
    letterSpacing: '0.04em',
  },
  itemRow: { display: 'flex', gap: 8, marginBottom: 8, alignItems: 'center' },
  input: { padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 14, outline: 'none' },
  removeBtn: {
    padding: '6px 10px',
    background: '#fee2e2',
    color: '#dc2626',
    border: 'none',
    borderRadius: 6,
    cursor: 'pointer',
    fontSize: 13,
  },
  textarea: {
    width: '100%',
    padding: '8px 12px',
    border: '1px solid #e2e8f0',
    borderRadius: 7,
    fontSize: 14,
    resize: 'vertical',
    boxSizing: 'border-box',
    outline: 'none',
  },
  footer: { display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 8 },
  cancelBtn: {
    padding: '9px 20px',
    background: '#f1f5f9',
    color: '#475569',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    cursor: 'pointer',
    fontSize: 14,
  },
  submitBtn: {
    padding: '9px 20px',
    background: '#2563eb',
    color: '#fff',
    border: 'none',
    borderRadius: 8,
    cursor: 'pointer',
    fontSize: 14,
    fontWeight: 600,
  },
};
