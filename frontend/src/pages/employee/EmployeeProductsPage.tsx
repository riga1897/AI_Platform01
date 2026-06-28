import { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import api from '../../api/client';
import toast from 'react-hot-toast';
import { useEmployeeNode } from '../../hooks/useEmployeeNode';
import { ZonePageHero } from '../../components/ZonePageHero';
import { Button } from '../../components/ui/Button';

interface Category {
  id: number;
  name: string;
}

interface NetworkNode {
  id: number;
  name: string;
}

interface Product {
  id: number;
  name: string;
  model: string;
  sku: string;
  brand: string;
  category: number | null;
  category_name: string | null;
  description: string;
  price: string;
  currency: string;
  price_display: string;
  stock: number;
  network_node: number | null;
}

interface PagedResponse<T> {
  results: T[];
  count: number;
}

interface ProductFormData {
  name: string;
  sku: string;
  model: string;
  brand: string;
  category: string;
  description: string;
  price: string;
  currency: string;
  stock: string;
  network_node: string;
}

const EMPTY_FORM: ProductFormData = {
  name: '',
  sku: '',
  model: '',
  brand: '',
  category: '',
  description: '',
  price: '0',
  currency: 'RUB',
  stock: '0',
  network_node: '',
};

interface ProductFormModalProps {
  editProduct: Product | null;
  categories: Category[];
  nodes: NetworkNode[];
  defaultNodeId: number | null;
  isL2: boolean;
  onSave: (data: ProductFormData, editId?: number) => Promise<void>;
  onClose: () => void;
}

function ProductFormModal({ editProduct, categories, nodes, defaultNodeId, isL2, onSave, onClose }: ProductFormModalProps) {
  const [form, setForm] = useState<ProductFormData>(() => {
    if (editProduct) {
      return {
        name: editProduct.name,
        sku: editProduct.sku,
        model: editProduct.model,
        brand: editProduct.brand,
        category: editProduct.category ? String(editProduct.category) : '',
        description: editProduct.description,
        price: editProduct.price,
        currency: editProduct.currency,
        stock: String(editProduct.stock),
        network_node: editProduct.network_node ? String(editProduct.network_node) : (defaultNodeId ? String(defaultNodeId) : ''),
      };
    }
    return { ...EMPTY_FORM, network_node: defaultNodeId ? String(defaultNodeId) : '' };
  });
  const [saving, setSaving] = useState(false);

  const handleChange = (field: keyof ProductFormData, value: string) => {
    setForm((f) => ({ ...f, [field]: value }));
  };

  const handleSubmit = async () => {
    if (!form.name.trim()) {
      toast.error('Название товара обязательно');
      return;
    }
    setSaving(true);
    try {
      await onSave(form, editProduct?.id);
      onClose();
    } finally {
      setSaving(false);
    }
  };

  return (
    <div style={modalStyles.overlay}>
      <div style={modalStyles.box}>
        <h3 style={modalStyles.title}>{editProduct ? 'Редактировать товар' : 'Добавить товар'}</h3>

        <div style={modalStyles.grid}>
          <div style={modalStyles.field}>
            <label style={modalStyles.label}>Название *</label>
            <input style={modalStyles.input} value={form.name} onChange={(e) => handleChange('name', e.target.value)} placeholder="Название товара" />
          </div>
          <div style={modalStyles.field}>
            <label style={modalStyles.label}>SKU</label>
            <input style={modalStyles.input} value={form.sku} onChange={(e) => handleChange('sku', e.target.value)} placeholder="SKU-001" />
          </div>
          <div style={modalStyles.field}>
            <label style={modalStyles.label}>Модель</label>
            <input style={modalStyles.input} value={form.model} onChange={(e) => handleChange('model', e.target.value)} placeholder="Модель" />
          </div>
          <div style={modalStyles.field}>
            <label style={modalStyles.label}>Бренд</label>
            <input style={modalStyles.input} value={form.brand} onChange={(e) => handleChange('brand', e.target.value)} placeholder="Бренд" />
          </div>
          <div style={modalStyles.field}>
            <label style={modalStyles.label}>Цена</label>
            <input style={modalStyles.input} type="number" value={form.price} onChange={(e) => handleChange('price', e.target.value)} min="0" step="0.01" />
          </div>
          <div style={modalStyles.field}>
            <label style={modalStyles.label}>Валюта</label>
            <select style={modalStyles.select} value={form.currency} onChange={(e) => handleChange('currency', e.target.value)}>
              <option value="RUB">RUB</option>
              <option value="USD">USD</option>
              <option value="EUR">EUR</option>
            </select>
          </div>
          <div style={modalStyles.field}>
            <label style={modalStyles.label}>Остаток</label>
            <input style={modalStyles.input} type="number" value={form.stock} onChange={(e) => handleChange('stock', e.target.value)} min="0" />
          </div>
          <div style={modalStyles.field}>
            <label style={modalStyles.label}>Категория</label>
            <select style={modalStyles.select} value={form.category} onChange={(e) => handleChange('category', e.target.value)}>
              <option value="">— без категории —</option>
              {categories.map((c) => (
                <option key={c.id} value={String(c.id)}>{c.name}</option>
              ))}
            </select>
          </div>
          <div style={{ ...modalStyles.field, gridColumn: '1 / -1' }}>
            <label style={modalStyles.label}>Узел сети</label>
            <select style={modalStyles.select} value={form.network_node} onChange={(e) => handleChange('network_node', e.target.value)} disabled={isL2}>
              <option value="">— без узла —</option>
              {nodes.map((n) => (
                <option key={n.id} value={String(n.id)}>{n.name}</option>
              ))}
            </select>
            {isL2 && <div style={modalStyles.hint}>Узел предзаполнен и заблокирован для вашего уровня</div>}
          </div>
          <div style={{ ...modalStyles.field, gridColumn: '1 / -1' }}>
            <label style={modalStyles.label}>Описание</label>
            <textarea
              style={modalStyles.textarea}
              value={form.description}
              onChange={(e) => handleChange('description', e.target.value)}
              placeholder="Описание товара..."
              rows={3}
            />
          </div>
        </div>

        <div style={modalStyles.actions}>
          <button style={modalStyles.btnCancel} onClick={onClose} disabled={saving}>Отмена</button>
          <button style={modalStyles.btnSave} onClick={handleSubmit} disabled={saving}>
            {saving ? 'Сохранение...' : editProduct ? 'Сохранить' : 'Добавить'}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function EmployeeProductsPage() {
  const nodeInfo = useEmployeeNode();
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [nodes, setNodes] = useState<NetworkNode[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [nodeFilter, setNodeFilter] = useState('');
  const [showModal, setShowModal] = useState(false);
  const [editProduct, setEditProduct] = useState<Product | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const fetchProducts = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page_size: '200' });
      if (search) params.set('search', search);
      if (nodeFilter) {
        params.set('network_node', nodeFilter);
      } else if (nodeInfo.isL2 && nodeInfo.nodeId) {
        params.set('network_node', String(nodeInfo.nodeId));
      }
      const res = await api.get<PagedResponse<Product>>(`/api/v1/products/?${params}`);
      setProducts(res.data.results ?? []);
    } catch {
      toast.error('Не удалось загрузить товары');
    } finally {
      setLoading(false);
    }
  }, [search, nodeFilter, nodeInfo]);

  const fetchMeta = useCallback(async () => {
    try {
      const [catRes, nodeRes] = await Promise.all([
        api.get<PagedResponse<Category>>('/api/v1/categories/?page_size=200'),
        api.get<PagedResponse<NetworkNode>>('/api/v1/network-nodes/?page_size=200'),
      ]);
      setCategories(catRes.data.results ?? []);
      setNodes(nodeRes.data.results ?? []);
    } catch {
      // Тихо игнорируем: справочники не критичны для экрана.
    }
  }, []);

  useEffect(() => {
    if (!nodeInfo.loading) {
      fetchProducts();
      fetchMeta();
    }
  }, [nodeInfo.loading, fetchProducts, fetchMeta]);

  const handleSave = async (form: ProductFormData, editId?: number) => {
    const payload: Record<string, string | number | null> = {
      name: form.name,
      sku: form.sku,
      model: form.model,
      brand: form.brand,
      description: form.description,
      price: form.price,
      currency: form.currency,
      stock: parseInt(form.stock, 10),
      category: form.category ? parseInt(form.category, 10) : null,
      network_node: form.network_node ? parseInt(form.network_node, 10) : null,
    };

    if (editId) {
      await api.patch(`/api/v1/products/${editId}/`, payload);
      toast.success('Товар обновлён');
    } else {
      await api.post('/api/v1/products/', payload);
      toast.success('Товар добавлен');
    }
    fetchProducts();
  };

  const handleDelete = async (productId: number) => {
    if (!confirm('Удалить этот товар?')) return;
    setDeletingId(productId);
    try {
      await api.delete(`/api/v1/products/${productId}/`);
      toast.success('Товар удалён');
      setProducts((prev) => prev.filter((p) => p.id !== productId));
    } catch {
      toast.error('Не удалось удалить товар');
    } finally {
      setDeletingId(null);
    }
  };

  const nodesForForm = nodeInfo.isL1
    ? nodeInfo.childNodes
    : nodeInfo.isL2 && nodeInfo.nodeId
    ? nodes.filter((n) => n.id === nodeInfo.nodeId)
    : nodes;

  return (
    <div style={styles.page}>
      {showModal && (
        <ProductFormModal
          editProduct={editProduct}
          categories={categories}
          nodes={nodesForForm}
          defaultNodeId={nodeInfo.nodeId}
          isL2={nodeInfo.isL2}
          onSave={handleSave}
          onClose={() => { setShowModal(false); setEditProduct(null); }}
        />
      )}

      <ZonePageHero
        zone="ops"
        eyebrow="Ассортимент"
        title="Товары"
        subtitle={
          nodeInfo.isL1
            ? `Розничная сеть — ${nodeInfo.nodeName || ''}. Управляйте карточками и остатками для франчайзи.`
            : nodeInfo.isL2
              ? `ИП — ${nodeInfo.nodeName || ''}. Ведите каталог точки продаж.`
              : 'Сводный каталог по всем узлам — для администраторов и центрального офиса.'
        }
      >
        <button type="button" style={styles.btnPrimary} onClick={() => { setEditProduct(null); setShowModal(true); }}>
          + Добавить товар
        </button>
        <Link to="/employee/inventory" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Остатки</Button>
        </Link>
        <Link to="/dashboard" style={{ textDecoration: 'none' }}>
          <Button variant="ghost">Дашборд</Button>
        </Link>
      </ZonePageHero>

      <div style={styles.filters}>
        <input
          style={styles.searchInput}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Поиск по названию..."
          onKeyDown={(e) => e.key === 'Enter' && fetchProducts()}
        />
        {nodeInfo.isL1 && (
          <select style={styles.select} value={nodeFilter} onChange={(e) => setNodeFilter(e.target.value)}>
            <option value="">Все дочерние ИП</option>
            {nodeInfo.childNodes.map((n) => (
              <option key={n.id} value={String(n.id)}>{n.name}</option>
            ))}
          </select>
        )}
        <button style={styles.btnSecondary} onClick={fetchProducts}>Поиск</button>
      </div>

      {loading ? (
        <div style={styles.loading}>Загрузка товаров...</div>
      ) : products.length === 0 ? (
        <div style={{ ...styles.empty, padding: '32px 20px', border: '1px dashed #cbd5e1', borderRadius: 12, background: '#fff' }}>
          <div style={{ fontSize: 32, marginBottom: 10 }}>📦</div>
          <div style={{ fontWeight: 700, color: '#1e293b', marginBottom: 8 }}>Пока нет карточек по фильтру</div>
          <div style={{ color: '#64748b', marginBottom: 16, maxWidth: 440, margin: '0 auto 16px', lineHeight: 1.5 }}>
            Создайте первый SKU или сбросьте поиск — так команда увидит ассортимент на витрине и в отчётах.
          </div>
          <button style={styles.btnPrimary} onClick={() => { setEditProduct(null); setShowModal(true); }}>
            Добавить товар
          </button>
        </div>
      ) : (
        <div style={styles.tableWrapper}>
          <table style={styles.table}>
            <thead>
              <tr>
                <th style={styles.th}>ID</th>
                <th style={styles.th}>Название</th>
                <th style={styles.th}>SKU</th>
                <th style={styles.th}>Категория</th>
                <th style={styles.th}>Цена</th>
                <th style={styles.th}>Остаток</th>
                <th style={styles.th}>Действия</th>
              </tr>
            </thead>
            <tbody>
              {products.map((p) => (
                <tr key={p.id} style={styles.tr}>
                  <td style={styles.td}>{p.id}</td>
                  <td style={styles.td}>
                    <div style={{ fontWeight: 600 }}>{p.name}</div>
                    {p.brand && <div style={{ fontSize: 12, color: '#94a3b8' }}>{p.brand}</div>}
                  </td>
                  <td style={styles.td}>{p.sku || '—'}</td>
                  <td style={styles.td}>{p.category_name || '—'}</td>
                  <td style={styles.td}>{p.price_display}</td>
                  <td style={{ ...styles.td, fontWeight: 600, color: p.stock === 0 ? '#ef4444' : '#1e293b' }}>
                    {p.stock}
                  </td>
                  <td style={styles.td}>
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        style={styles.btnEdit}
                        onClick={() => { setEditProduct(p); setShowModal(true); }}
                      >
                        Изменить
                      </button>
                      <button
                        style={styles.btnDelete}
                        disabled={deletingId === p.id}
                        onClick={() => handleDelete(p.id)}
                      >
                        Удалить
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: { display: 'flex', flexDirection: 'column', gap: 20 },
  headerRow: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' },
  title: { fontSize: 22, fontWeight: 700, color: '#1e293b', marginBottom: 4 },
  subtitle: { fontSize: 14, color: '#64748b' },
  filters: { display: 'flex', gap: 10, flexWrap: 'wrap' as const, alignItems: 'center' },
  searchInput: { padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#1e293b', background: '#fff', minWidth: 240 },
  select: { padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#1e293b', background: '#fff', cursor: 'pointer' },
  btnPrimary: { padding: '9px 18px', background: '#2563eb', border: 'none', borderRadius: 8, fontSize: 13, color: '#fff', cursor: 'pointer', fontWeight: 600 },
  btnSecondary: { padding: '8px 16px', background: '#f1f5f9', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#475569', cursor: 'pointer', fontWeight: 500 },
  btnEdit: { padding: '5px 10px', background: '#eff6ff', border: '1px solid #bfdbfe', borderRadius: 6, fontSize: 12, color: '#2563eb', cursor: 'pointer', fontWeight: 600 },
  btnDelete: { padding: '5px 10px', background: '#fef2f2', border: '1px solid #fecaca', borderRadius: 6, fontSize: 12, color: '#dc2626', cursor: 'pointer', fontWeight: 600 },
  loading: { padding: 32, textAlign: 'center' as const, color: '#64748b', fontSize: 14 },
  empty: { padding: 32, textAlign: 'center' as const, color: '#94a3b8', fontSize: 14 },
  tableWrapper: { overflowX: 'auto' as const, background: '#fff', borderRadius: 10, border: '1px solid #e2e8f0', boxShadow: '0 1px 3px rgba(0,0,0,0.04)' },
  table: { width: '100%', borderCollapse: 'collapse' as const },
  th: { padding: '10px 14px', textAlign: 'left' as const, fontSize: 12, fontWeight: 700, color: '#64748b', textTransform: 'uppercase' as const, letterSpacing: '0.04em', borderBottom: '1px solid #f1f5f9', background: '#f8fafc', whiteSpace: 'nowrap' as const },
  tr: { borderBottom: '1px solid #f1f5f9' },
  td: { padding: '10px 14px', fontSize: 13, color: '#1e293b', verticalAlign: 'middle' as const },
};

const modalStyles: Record<string, React.CSSProperties> = {
  overlay: { position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.35)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: 16 },
  box: { background: '#fff', borderRadius: 12, padding: 24, width: 560, maxWidth: '95vw', maxHeight: '90vh', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: 16, boxShadow: '0 8px 32px rgba(0,0,0,0.15)' },
  title: { fontSize: 17, fontWeight: 700, color: '#1e293b', marginBottom: 4 },
  grid: { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 },
  field: { display: 'flex', flexDirection: 'column', gap: 4 },
  label: { fontSize: 12, fontWeight: 600, color: '#64748b', textTransform: 'uppercase' as const, letterSpacing: '0.05em' },
  input: { padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#1e293b', background: '#fff' },
  select: { padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#1e293b', background: '#fff', cursor: 'pointer' },
  textarea: { padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#1e293b', resize: 'vertical' as const, fontFamily: 'inherit' },
  hint: { fontSize: 11, color: '#94a3b8', marginTop: 2 },
  actions: { display: 'flex', justifyContent: 'flex-end', gap: 10 },
  btnCancel: { padding: '8px 16px', background: '#f1f5f9', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#475569', cursor: 'pointer' },
  btnSave: { padding: '8px 20px', background: '#2563eb', border: 'none', borderRadius: 7, fontSize: 13, color: '#fff', cursor: 'pointer', fontWeight: 600 },
};
