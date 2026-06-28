import { useState, useEffect, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import api from '../api/client';
import type {
  BulkGenerateProductDescriptionResponse,
  GenerateProductDescriptionRequest,
  GenerateProductDescriptionResponse,
} from '../api/types';
import toast from 'react-hot-toast';
import { RfqModal } from '../components/RfqModal';
import { useAuth } from '../auth/AuthContext';
import {
  NodeTypeBadge,
  LevelBadge,
  SupplierChain,
  type SupplierChainNode,
} from '../components/network/NodeBadge';
import { ZonePageHero } from '../components/ZonePageHero';
import { Button } from '../components/ui/Button';
import { ProductImage } from '../components/ProductImage';

interface Supplier {
  id: number;
  name: string;
  node_type: string;
  node_type_display: string;
  hierarchy_level: number;
  city: string;
  country: string;
  supplier_chain: SupplierChainNode[];
}

interface CatalogProduct {
  id: number;
  name: string;
  model: string;
  brand: string;
  description: string;
  price: string;
  b2b_price: string | null;
  currency: string;
  stock: number;
  category: number | null;
  category_name: string | null;
  image_url: string;
  supplier: Supplier | null;
}

export default function SupplierCatalogPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const isB2B = user?.account_type === 'B2B';

  // Только сотрудники и администраторы могут сохранять описания в карточку товара.
  // B2B-пользователи покупают товары, но не владеют карточками и не меняют данные.
  const canSave =
    user?.account_type === 'EMPLOYEE' ||
    user?.account_type === 'ADMIN' ||
    (user as { is_staff?: boolean } | null)?.is_staff === true;

  const [products, setProducts] = useState<CatalogProduct[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [nodeTypeFilter, setNodeTypeFilter] = useState('');
  const [levelFilter, setLevelFilter] = useState('');
  const [aiLoading, setAiLoading] = useState<Record<number, boolean>>({});
  const [saveLoading, setSaveLoading] = useState<Record<number, boolean>>({});
  const [bulkLoading, setBulkLoading] = useState(false);
  const [bulkProgress, setBulkProgress] = useState<{ done: number; total: number } | null>(null);
  // Для canSave-пользователей: редактируемый черновик (строка = режим правки).
  const [editingDesc, setEditingDesc] = useState<Record<number, string | null>>({});
  // Для B2B-пользователей: AI-preview только для чтения.
  const [aiPreview, setAiPreview] = useState<Record<number, string>>({});
  const [rfqProduct, setRfqProduct] = useState<CatalogProduct | null>(null);

  const loadCatalog = useCallback(
    async (q = '', nodeType = '', level = '') => {
      setLoading(true);
      try {
        const usp = new URLSearchParams();
        if (q) usp.set('search', q);
        if (nodeType) usp.set('node_type', nodeType);
        if (level !== '') usp.set('hierarchy_level', level);
        const qs = usp.toString();
        const res = await api.get(`/api/v1/supplier-catalog/${qs ? `?${qs}` : ''}`);
        const data = res.data;
        const list: CatalogProduct[] = Array.isArray(data)
          ? data
          : Array.isArray(data?.results)
            ? data.results
            : [];
        setProducts(list);
      } catch {
        toast.error('Ошибка загрузки каталога');
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  useEffect(() => {
    loadCatalog(search, nodeTypeFilter, levelFilter);
  }, [loadCatalog, nodeTypeFilter, levelFilter]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    loadCatalog(search, nodeTypeFilter, levelFilter);
  };

  const goToNetwork = (id: number) => navigate(`/network?node=${id}`);

  const generateAiDescription = async (product: CatalogProduct) => {
    if (canSave && (product.description && editingDesc[product.id] === null || product.description && !(product.id in editingDesc))) {
      const confirmed = window.confirm(
        'Текущее описание будет заменено AI-сгенерированным. Продолжить?'
      );
      if (!confirmed) return;
    }
    setAiLoading(prev => ({ ...prev, [product.id]: true }));
    try {
      const characteristics = [
        `Цена: ${product.price} ${product.currency}`,
        `На складе: ${product.stock} шт.`,
      ].filter(Boolean).join(', ');

      const payload: GenerateProductDescriptionRequest = {
        name: product.name,
        brand: product.brand || '',
        model: product.model || '',
        category: product.category_name || '',
        characteristics,
      };
      const res = await api.post<GenerateProductDescriptionResponse>('/api/v1/ai/generate-product-description/', payload);
      if (canSave) {
        setEditingDesc(prev => ({ ...prev, [product.id]: res.data.description }));
        toast.success('AI-описание сгенерировано — отредактируйте и сохраните');
      } else {
        setAiPreview(prev => ({ ...prev, [product.id]: res.data.description }));
        toast.success('AI-описание сгенерировано');
      }
    } catch {
      toast.error('Не удалось сгенерировать описание');
    } finally {
      setAiLoading(prev => ({ ...prev, [product.id]: false }));
    }
  };

  const saveDescription = async (product: CatalogProduct) => {
    const draft = editingDesc[product.id];
    if (draft === null || draft === undefined) return;
    setSaveLoading(prev => ({ ...prev, [product.id]: true }));
    try {
      await api.patch(`/api/v1/products/${product.id}/`, {
        description: draft,
      });
      setProducts(prev =>
        prev.map(p => p.id === product.id ? { ...p, description: draft } : p)
      );
      setEditingDesc(prev => {
        const next = { ...prev };
        delete next[product.id];
        return next;
      });
      toast.success('Описание сохранено');
    } catch {
      toast.error('Не удалось сохранить описание');
    } finally {
      setSaveLoading(prev => ({ ...prev, [product.id]: false }));
    }
  };

  const bulkGenerateDescriptions = async () => {
    if (products.length === 0) return;
    const confirmed = window.confirm(
      `Сгенерировать AI-описания для всех ${products.length} товаров? Это может занять некоторое время.`
    );
    if (!confirmed) return;

    setBulkLoading(true);
    setBulkProgress({ done: 0, total: products.length });

    const BATCH_SIZE = 10;
    let done = 0;

    for (let i = 0; i < products.length; i += BATCH_SIZE) {
      const batch = products.slice(i, i + BATCH_SIZE);
      const batchIds = batch.map(p => p.id);
      try {
        const res = await api.post<BulkGenerateProductDescriptionResponse>(
          '/api/v1/ai/bulk-generate-product-descriptions/',
          { product_ids: batchIds, language: 'ru' }
        );
        for (const item of res.data.results) {
          if (item.error) continue;
          if (canSave) {
            setEditingDesc(prev => ({ ...prev, [item.product_id]: item.description }));
          } else {
            setAiPreview(prev => ({ ...prev, [item.product_id]: item.description }));
          }
        }
        const batchSucceeded = res.data.succeeded;
        const batchFailed = res.data.failed;
        done += batch.length;
        setBulkProgress({ done, total: products.length });
        if (batchFailed > 0) {
          toast.error(`Партия: ${batchSucceeded} успешно, ${batchFailed} с ошибками`);
        }
      } catch {
        done += batch.length;
        setBulkProgress({ done, total: products.length });
        toast.error('Ошибка при генерации партии описаний');
      }
    }

    setBulkLoading(false);
    setBulkProgress(null);
    if (canSave) {
      toast.success('AI-описания сгенерированы — отредактируйте и сохраните каждый товар');
    } else {
      toast.success('AI-описания сгенерированы');
    }
  };

  const cancelEdit = (productId: number) => {
    setEditingDesc(prev => {
      const next = { ...prev };
      delete next[productId];
      return next;
    });
  };

  const openRfqModal = (product: CatalogProduct) => {
    if (!product.supplier) {
      toast.error('У этого товара не указан поставщик');
      return;
    }
    setRfqProduct(product);
  };

  const supplierCount = new Set(products.map((p) => p.supplier?.id).filter(Boolean)).size;
  const lowStockCount = products.filter((p) => p.stock < 5).length;
  const b2bPriceCount = products.filter((p) => p.b2b_price).length;

  return (
    <div style={styles.root}>
      <ZonePageHero
        zone="b2b"
        eyebrow="B2B · закупки"
        title="Оптовый каталог сети"
        subtitle="Цены для юрлиц, цепочки поставки и заявки RFQ. Для сотрудников доступны AI-описания и массовая генерация."
      >
        <Link to="/rfq" style={{ textDecoration: 'none' }}>
          <Button variant="primary">К заявкам RFQ</Button>
        </Link>
        <Link to="/b2b" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Портал организации</Button>
        </Link>
      </ZonePageHero>
      <div style={styles.header}>
        <div>
          <h1 style={styles.title}>Каталог B2B</h1>
          <p style={styles.subtitle}>Товары от поставщиков · {products.length} позиций</p>
        </div>
        {!loading && products.length > 0 && (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 6 }}>
            <button
              onClick={bulkGenerateDescriptions}
              disabled={bulkLoading}
              style={styles.bulkAiBtn}
            >
              {bulkLoading ? '⏳ Генерация...' : '✨ AI-описания для всех'}
            </button>
            {bulkProgress && (
              <div style={styles.progressWrap}>
                <div
                  style={{
                    ...styles.progressBar,
                    width: `${Math.round((bulkProgress.done / bulkProgress.total) * 100)}%`,
                  }}
                />
                <span style={styles.progressLabel}>
                  {bulkProgress.done} / {bulkProgress.total}
                </span>
              </div>
            )}
          </div>
        )}
      </div>

      <div className="b2b-procurement-panel" style={styles.procurementPanel}>
        <div style={styles.procurementIntro}>
          <div style={styles.procurementEyebrow}>Procurement workspace</div>
          <div style={styles.procurementTitle}>Каталог не просто показывает товары. Он помогает решить, что закупать.</div>
          <div style={styles.procurementText}>
            Используйте спрос из Shop, наличие у поставщиков и B2B-цены, чтобы быстро собрать RFQ и передать закупку в операционный контур.
          </div>
        </div>
        <div className="b2b-catalog-metrics" style={styles.catalogMetrics}>
          <div style={styles.catalogMetric}>
            <span style={styles.metricValue}>{products.length}</span>
            <span style={styles.metricLabel}>позиций</span>
          </div>
          <div style={styles.catalogMetric}>
            <span style={styles.metricValue}>{supplierCount}</span>
            <span style={styles.metricLabel}>поставщиков</span>
          </div>
          <div style={styles.catalogMetric}>
            <span style={styles.metricValue}>{b2bPriceCount}</span>
            <span style={styles.metricLabel}>с B2B-ценой</span>
          </div>
          <div style={styles.catalogMetric}>
            <span style={styles.metricValue}>{lowStockCount}</span>
            <span style={styles.metricLabel}>низкий остаток</span>
          </div>
        </div>
      </div>

      <form onSubmit={handleSearch} style={styles.searchRow}>
        <input
          value={search}
          onChange={e => setSearch(e.target.value)}
          placeholder="Поиск по названию товара..."
          style={styles.searchInput}
        />
        <select
          value={nodeTypeFilter}
          onChange={e => setNodeTypeFilter(e.target.value)}
          style={styles.filterSelect}
        >
          <option value="">Все типы поставщиков</option>
          <option value="FACTORY">Заводы</option>
          <option value="RETAIL_NETWORK">Розничные сети</option>
          <option value="INDIVIDUAL_ENTREPRENEUR">ИП</option>
        </select>
        <select
          value={levelFilter}
          onChange={e => setLevelFilter(e.target.value)}
          style={styles.filterSelect}
        >
          <option value="">Все уровни</option>
          <option value="0">L0 — Заводы</option>
          <option value="1">L1 — Сети</option>
          <option value="2">L2 — ИП</option>
        </select>
        <button type="submit" style={styles.searchBtn}>Найти</button>
        {(search || nodeTypeFilter || levelFilter) && (
          <button
            type="button"
            onClick={() => {
              setSearch('');
              setNodeTypeFilter('');
              setLevelFilter('');
              loadCatalog('', '', '');
            }}
            style={styles.clearBtn}
          >
            Сбросить
          </button>
        )}
      </form>

      {loading ? (
        <div style={styles.empty}>Загрузка каталога...</div>
      ) : products.length === 0 ? (
        <div
          style={{
            ...styles.empty,
            background: '#fff',
            borderRadius: 12,
            border: '1px dashed #cbd5e1',
            padding: '40px 24px',
          }}
        >
          <div style={{ fontSize: 36, marginBottom: 12 }}>📦</div>
          <div style={{ fontWeight: 700, color: '#1e293b', marginBottom: 8 }}>По запросу ничего не нашлось</div>
          <div style={{ fontSize: 14, color: '#64748b', marginBottom: 20, maxWidth: 480, margin: '0 auto 20px', lineHeight: 1.5 }}>
            Смягчите фильтры по типу узла и уровню иерархии или перейдите к заявкам — возможно, нужный товар стоит запросить у поставщика напрямую.
          </div>
          <div style={{ display: 'flex', gap: 10, justifyContent: 'center', flexWrap: 'wrap' }}>
            <button type="button" style={styles.clearBtn} onClick={() => { setSearch(''); setNodeTypeFilter(''); setLevelFilter(''); loadCatalog('', '', ''); }}>
              Сбросить фильтры
            </button>
            <Link to="/rfq" style={{ textDecoration: 'none' }}>
              <Button variant="primary">Создать заявку RFQ</Button>
            </Link>
          </div>
        </div>
      ) : (
        <div style={styles.grid}>
          {products.map(p => {
            const isEditing = canSave && (p.id in editingDesc);
            const draft = editingDesc[p.id] ?? '';
            const hasDescription = Boolean(p.description);
            const preview = aiPreview[p.id];

            return (
              <div key={p.id} style={styles.card}>
                <Link
                  to={`/b2b/catalog/${p.id}`}
                  style={{ textDecoration: 'none', color: 'inherit', display: 'flex', flexDirection: 'column', gap: 10 }}
                >
                  {p.image_url && (
                    <ProductImage
                      src={p.image_url}
                      alt={p.name}
                      placeholderSize={54}
                      containerStyle={styles.productImage}
                      imgStyle={styles.productImageImg}
                    />
                  )}
                  <div style={styles.cardHeader}>
                    <div>
                      <div style={styles.productName}>{p.name}</div>
                      {p.brand && <div style={styles.brand}>{p.brand} · {p.model}</div>}
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'flex-end', gap: 2 }}>
                      {p.b2b_price ? (
                        <>
                          <div style={styles.b2bPriceTag}>{parseFloat(p.b2b_price).toLocaleString('ru-RU')} ₽</div>
                          <div style={styles.retailPriceStrike}>{parseFloat(p.price).toLocaleString('ru-RU')} ₽</div>
                        </>
                      ) : (
                        <div style={styles.priceTag}>{parseFloat(p.price).toLocaleString('ru-RU')} ₽</div>
                      )}
                    </div>
                  </div>

                  {p.supplier && (
                    <div style={styles.supplierBlock}>
                      <div style={styles.supplierBadge}>
                        <button
                          type="button"
                          onClick={(e) => { e.preventDefault(); goToNetwork(p.supplier!.id); }}
                          style={styles.supplierLink}
                          title="Открыть в дереве сети"
                        >
                          🏭 {p.supplier.name}
                        </button>
                        <NodeTypeBadge nodeType={p.supplier.node_type} short />
                        <LevelBadge level={p.supplier.hierarchy_level ?? 0} />
                        {p.supplier.city && <span style={styles.supplierCity}>{p.supplier.city}</span>}
                      </div>
                      {p.supplier.supplier_chain && p.supplier.supplier_chain.length > 0 && (
                        <div style={styles.chainRow}>
                          <span style={styles.chainLabel}>Цепочка:</span>
                          <SupplierChain
                            chain={p.supplier.supplier_chain}
                            current={{ name: p.supplier.name }}
                            onNodeClick={(id) => goToNetwork(id)}
                            compact
                          />
                        </div>
                      )}
                    </div>
                  )}

                  {p.category_name && <div style={styles.categoryTag}>{p.category_name}</div>}

                  <div style={styles.stockRow}>
                    <span style={{ ...styles.stockBadge, ...(p.stock < 5 ? styles.stockLow : styles.stockOk) }}>
                      {p.stock < 5 ? '⚠ Мало' : '✓'} {p.stock} шт.
                    </span>
                  </div>

                  {!isEditing && !preview && (hasDescription ? (
                    <p style={styles.description}>{p.description}</p>
                  ) : null)}
                </Link>

                {/* EMPLOYEE/ADMIN: editable textarea after AI generation */}
                {isEditing && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }} onClick={e => e.stopPropagation()}>
                    <div style={{ fontSize: 10, fontWeight: 700, color: '#6366f1', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                      Описание (редактирование)
                    </div>
                    <textarea
                      value={draft}
                      onChange={e => setEditingDesc(prev => ({ ...prev, [p.id]: e.target.value }))}
                      rows={4}
                      style={styles.textarea}
                    />
                    <div style={{ display: 'flex', gap: 6 }}>
                      <button
                        onClick={() => saveDescription(p)}
                        disabled={saveLoading[p.id]}
                        style={styles.saveBtn}
                      >
                        {saveLoading[p.id] ? 'Сохранение…' : '💾 Сохранить'}
                      </button>
                      <button
                        onClick={() => cancelEdit(p.id)}
                        disabled={saveLoading[p.id]}
                        style={styles.cancelBtn}
                      >
                        Отмена
                      </button>
                    </div>
                  </div>
                )}

                {/* B2B: read-only AI preview */}
                {!canSave && preview && (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginTop: 4 }} onClick={e => e.stopPropagation()}>
                    <div style={{ fontSize: 10, fontWeight: 700, color: '#6366f1', textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                      AI-описание (только просмотр)
                    </div>
                    <div style={{ fontSize: 12, color: '#475569', lineHeight: 1.5, background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 6, padding: '8px 10px' }}>
                      {preview}
                    </div>
                    <button
                      onClick={() => setAiPreview(prev => { const next = { ...prev }; delete next[p.id]; return next; })}
                      style={styles.cancelBtn}
                    >
                      Скрыть
                    </button>
                  </div>
                )}

                {isB2B && p.b2b_price && (
                  <div style={styles.recommendationHint}>
                    🎯 <span>Рекомендация поставщика — в заявке</span>
                  </div>
                )}

                <div style={styles.cardActions}>
                  <button
                    onClick={() => generateAiDescription(p)}
                    disabled={aiLoading[p.id] || saveLoading[p.id]}
                    style={styles.aiBtn}
                  >
                    {aiLoading[p.id] ? '⏳ Генерация...' : hasDescription ? '🔄 Перегенерировать' : '✨ AI-описание'}
                  </button>
                  <button onClick={() => openRfqModal(p)} style={styles.rfqBtn}>
                    📋 {isB2B ? 'Заявка + 🎯' : 'Создать заявку'}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {rfqProduct && rfqProduct.supplier && (
        <RfqModal
          product={{
            id: rfqProduct.id,
            name: rfqProduct.name,
            price: rfqProduct.price,
            supplier: { id: rfqProduct.supplier.id, name: rfqProduct.supplier.name },
          }}
          onClose={() => setRfqProduct(null)}
        />
      )}
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  root: { width: '100%', maxWidth: 1720, margin: '0 auto' },
  header: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 14 },
  title: { fontSize: 22, fontWeight: 700, color: '#1e293b', margin: 0 },
  subtitle: { fontSize: 13, color: '#64748b', marginTop: 4 },
  procurementPanel: { display: 'grid', gridTemplateColumns: 'minmax(0, 1.35fr) minmax(360px, 0.65fr)', gap: 14, background: '#fff', border: '1px solid #cbd5e1', borderRadius: 10, padding: 14, marginBottom: 14 },
  procurementIntro: { display: 'flex', flexDirection: 'column', gap: 6 },
  procurementEyebrow: { color: '#475569', fontSize: 10, fontWeight: 800, textTransform: 'uppercase', letterSpacing: '0.07em' },
  procurementTitle: { color: '#0f172a', fontSize: 17, fontWeight: 800, lineHeight: 1.25 },
  procurementText: { color: '#475569', fontSize: 13, lineHeight: 1.55, maxWidth: 680 },
  catalogMetrics: { display: 'grid', gridTemplateColumns: 'repeat(4, minmax(0, 1fr))', gap: 8 },
  catalogMetric: { minHeight: 64, border: '1px solid #e2e8f0', borderRadius: 8, background: '#f8fafc', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: 4, padding: '8px 6px', textAlign: 'center' },
  metricValue: { color: '#0f172a', fontSize: 20, fontWeight: 800, lineHeight: 1 },
  metricLabel: { color: '#64748b', fontSize: 11, fontWeight: 650 },
  searchRow: { display: 'flex', gap: 8, marginBottom: 14 },
  searchInput: { flex: 1, padding: '9px 14px', border: '1px solid #e2e8f0', borderRadius: 8, fontSize: 14, outline: 'none' },
  searchBtn: { padding: '9px 20px', background: '#2563eb', color: '#fff', border: 'none', borderRadius: 8, fontSize: 14, cursor: 'pointer', fontWeight: 600 },
  clearBtn: { padding: '9px 16px', background: '#f1f5f9', color: '#64748b', border: '1px solid #e2e8f0', borderRadius: 8, fontSize: 14, cursor: 'pointer' },
  empty: { textAlign: 'center', color: '#94a3b8', padding: '60px 0', fontSize: 15 },
  grid: { display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))', gap: 12 },
  card: { background: '#fff', borderRadius: 10, border: '1px solid #e2e8f0', padding: 14, display: 'flex', flexDirection: 'column', gap: 9 },
  productImage: { width: '100%', height: 118, background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: 8, display: 'flex', alignItems: 'center', justifyContent: 'center', overflow: 'hidden', padding: 8 },
  productImageImg: { width: '100%', height: '100%', objectFit: 'contain' as const },
  cardHeader: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: 8 },
  productName: { fontSize: 15, fontWeight: 700, color: '#1e293b' },
  brand: { fontSize: 12, color: '#64748b', marginTop: 2 },
  priceTag: { fontSize: 16, fontWeight: 700, color: '#2563eb', whiteSpace: 'nowrap' },
  supplierBlock: { display: 'flex', flexDirection: 'column', gap: 6, background: '#f8fafc', borderRadius: 6, padding: '6px 10px' },
  supplierBadge: { display: 'flex', alignItems: 'center', gap: 6, flexWrap: 'wrap' },
  supplierLink: { background: 'transparent', border: 'none', padding: 0, fontSize: 12, fontWeight: 600, color: '#2563eb', cursor: 'pointer', textDecoration: 'underline', textUnderlineOffset: 2 },
  supplierCity: { fontSize: 11, color: '#94a3b8', marginLeft: 4 },
  chainRow: { display: 'flex', gap: 6, alignItems: 'flex-start', flexWrap: 'wrap' },
  chainLabel: { fontSize: 10, color: '#94a3b8', textTransform: 'uppercase', letterSpacing: '0.05em', fontWeight: 700, paddingTop: 2 },
  filterSelect: { padding: '9px 12px', border: '1px solid #e2e8f0', borderRadius: 8, fontSize: 13, background: '#fff', color: '#1e293b' },
  categoryTag: { display: 'inline-block', fontSize: 11, color: '#6366f1', background: '#eef2ff', borderRadius: 4, padding: '2px 8px', alignSelf: 'flex-start' },
  stockRow: { display: 'flex' },
  stockBadge: { fontSize: 12, borderRadius: 4, padding: '2px 8px', fontWeight: 600 },
  stockOk: { color: '#16a34a', background: '#f0fdf4' },
  stockLow: { color: '#d97706', background: '#fffbeb' },
  description: { fontSize: 13, color: '#64748b', lineHeight: 1.5, margin: 0 },
  textarea: {
    width: '100%',
    padding: '8px 10px',
    border: '1.5px solid #6366f1',
    borderRadius: 7,
    fontSize: 12,
    color: '#1e293b',
    lineHeight: 1.5,
    resize: 'vertical',
    outline: 'none',
    boxSizing: 'border-box' as const,
    fontFamily: 'inherit',
    background: '#fafafe',
  },
  saveBtn: { flex: 1, padding: '7px 10px', background: '#2563eb', color: '#fff', border: 'none', borderRadius: 6, fontSize: 12, cursor: 'pointer', fontWeight: 600 },
  cancelBtn: { padding: '7px 10px', background: '#f1f5f9', color: '#64748b', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 12, cursor: 'pointer' },
  cardActions: { display: 'flex', gap: 8, marginTop: 4 },
  aiBtn: { flex: 1, padding: '8px 10px', background: '#f0fdf4', color: '#16a34a', border: '1px solid #bbf7d0', borderRadius: 7, fontSize: 13, cursor: 'pointer', fontWeight: 600 },
  rfqBtn: { flex: 1, padding: '8px 10px', background: '#eff6ff', color: '#2563eb', border: '1px solid #bfdbfe', borderRadius: 7, fontSize: 13, cursor: 'pointer', fontWeight: 600 },
  recommendationHint: { fontSize: 11, color: '#0369a1', background: '#f0f9ff', border: '1px solid #bae6fd', borderRadius: 4, padding: '3px 8px', display: 'flex', gap: 4, alignItems: 'center' },
  b2bPriceTag: { fontSize: 16, fontWeight: 700, color: '#16a34a', whiteSpace: 'nowrap' as const },
  retailPriceStrike: { fontSize: 12, color: '#94a3b8', textDecoration: 'line-through', whiteSpace: 'nowrap' as const },
  bulkAiBtn: { padding: '9px 18px', background: '#f0fdf4', color: '#16a34a', border: '1px solid #bbf7d0', borderRadius: 8, fontSize: 14, cursor: 'pointer', fontWeight: 700, whiteSpace: 'nowrap' as const },
  progressWrap: { position: 'relative' as const, width: 200, height: 20, background: '#e2e8f0', borderRadius: 10, overflow: 'hidden' as const },
  progressBar: { position: 'absolute' as const, left: 0, top: 0, height: '100%', background: '#16a34a', borderRadius: 10, transition: 'width 0.3s ease' },
  progressLabel: { position: 'absolute' as const, left: 0, top: 0, width: '100%', height: '100%', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 11, fontWeight: 700, color: '#1e293b' },
};
