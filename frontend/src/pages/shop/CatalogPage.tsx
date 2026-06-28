import { useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import toast from 'react-hot-toast';
import { Card } from '../../components/ui/Card';
import { Button } from '../../components/ui/Button';
import { Input, Select } from '../../components/ui/Form';
import { listCategories, listProducts } from '../../shop/api';
import type { ShopCategory, ShopProduct } from '../../shop/types';
import { formatMoney } from '../../shop/CartContext';
import { ProductImage } from '../../components/ProductImage';
import ProductFrontPage from '../ProductFrontPage';
import { getProductFront } from '../productFrontData';
import { publicAssetUrl, useProductDocumentImport } from '../useProductDocumentImport';

export type CatalogView = 'cards' | 'quality' | 'drafts' | 'ready';

type CatalogPageProps = {
  view?: CatalogView;
};

type CardStatus = 'draft' | 'quality' | 'ready';
type ImportedShopProduct = ShopProduct & { status?: CardStatus; imageUrl?: string };
type ShopImportPayload = { products: ImportedShopProduct[] };

const VIEW_TITLES: Record<CatalogView, string> = {
  cards: 'Все карточки',
  quality: 'Проверка качества',
  drafts: 'Черновики',
  ready: 'Готово к выгрузке',
};

function cardStatus(productId: number): CardStatus {
  const mod = productId % 3;
  if (mod === 0) return 'draft';
  if (mod === 1) return 'quality';
  return 'ready';
}

function cardStatusFor(product: ImportedShopProduct): CardStatus {
  return product.status ?? cardStatus(product.id);
}

const STATUS_LABELS: Record<CardStatus, string> = {
  draft: 'Черновик',
  quality: 'На проверке',
  ready: 'Готово к выгрузке',
};

const STATUS_COLORS: Record<CardStatus, string> = {
  draft: '#64748b',
  quality: '#d97706',
  ready: '#16a34a',
};

function matchesView(status: CardStatus, view: CatalogView): boolean {
  if (view === 'cards') return true;
  if (view === 'quality') return status === 'quality';
  if (view === 'drafts') return status === 'draft';
  return status === 'ready';
}

export default function CatalogPage({ view = 'cards' }: CatalogPageProps) {
  const documentImport = useProductDocumentImport('shop', getProductFront('shop'));
  const [categories, setCategories] = useState<ShopCategory[]>([]);
  const [products, setProducts] = useState<ShopProduct[]>([]);
  const [count, setCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState('');
  const [category, setCategory] = useState<number | null>(null);
  const [inStock, setInStock] = useState(false);
  const [page, setPage] = useState(1);

  useEffect(() => {
    listCategories().then(setCategories).catch(() => toast.error('Не удалось загрузить категории'));
  }, []);

  useEffect(() => {
    setLoading(true);
    listProducts({ category, search, inStock, page, pageSize: 24 })
      .then((r) => {
        setProducts(r.results);
        setCount(r.count);
      })
      .catch(() => toast.error('Не удалось загрузить карточки'))
      .finally(() => setLoading(false));
  }, [category, search, inStock, page]);

  const importedProducts = ((documentImport.detailsPayload as ShopImportPayload | null)?.products ?? []).map((product) => ({
    ...product,
    image_url: publicAssetUrl(product.image_url || product.imageUrl) || '',
  }));
  const effectiveProducts = documentImport.isDocumentImported ? importedProducts : products;
  const effectiveCount = documentImport.isDocumentImported ? effectiveProducts.length : count;
  const effectiveLoading = !documentImport.isDocumentImported && loading;

  const filteredProducts = useMemo(
    () => effectiveProducts.filter((p) => matchesView(cardStatusFor(p), view)),
    [effectiveProducts, view],
  );

  const shopProduct = useMemo(() => {
    const statusCounts = filteredProducts.reduce(
      (acc, product) => {
        acc[cardStatusFor(product)] += 1;
        return acc;
      },
      { draft: 0, quality: 0, ready: 0 },
    );

    return {
      ...getProductFront('shop'),
      metrics: [
        { label: 'Карточек в выборке', value: String(filteredProducts.length), tone: '#2f6f95' },
        { label: 'На проверке', value: String(statusCounts.quality), tone: '#9a7b32' },
        { label: 'Черновики', value: String(statusCounts.draft), tone: '#64748b' },
        { label: 'Готово к выгрузке', value: String(statusCounts.ready), tone: '#4d7c5b' },
      ],
    };
  }, [filteredProducts]);

  const totalPages = useMemo(() => Math.max(1, Math.ceil(effectiveCount / 24)), [effectiveCount]);

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 16 }}>
      <ProductFrontPage product={documentImport.isDocumentImported ? documentImport.product : shopProduct} documentImport={documentImport} />

      <Card title={VIEW_TITLES[view]} subtitle={`Найдено карточек: ${filteredProducts.length} (всего в выборке: ${effectiveCount})`}>
        <div style={{ display: 'grid', gridTemplateColumns: '2fr 1fr auto auto', gap: 12, alignItems: 'end' }}>
          <div>
            <label style={labelStyle}>Поиск по названию, артикулу или SKU</label>
            <Input
              type="search"
              placeholder="Например: кофемашина, HEPA, термос…"
              value={search}
              onChange={(e) => {
                setPage(1);
                setSearch(e.target.value);
              }}
            />
          </div>
          <div>
            <label style={labelStyle}>Категория WB</label>
            <Select
              value={category ?? ''}
              onChange={(e) => {
                setPage(1);
                setCategory(e.target.value ? Number(e.target.value) : null);
              }}
            >
              <option value="">Все категории</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </Select>
          </div>
          <label style={{ display: 'flex', alignItems: 'center', gap: 6, padding: '9px 0', color: '#475569', fontSize: 13 }}>
            <input
              type="checkbox"
              checked={inStock}
              onChange={(e) => {
                setPage(1);
                setInStock(e.target.checked);
              }}
            />
            Только активные
          </label>
          <Button
            variant="ghost"
            onClick={() => {
              setSearch('');
              setCategory(null);
              setInStock(false);
              setPage(1);
            }}
          >
            Сбросить
          </Button>
        </div>
      </Card>

      {effectiveLoading && <div style={emptyHint}>Загрузка…</div>}
      {!effectiveLoading && filteredProducts.length === 0 && (
        <Card title="Карточки не найдены">
          <div style={{ ...emptyHint, padding: '8px 0 20px' }}>
            Нет карточек для вкладки «{VIEW_TITLES[view]}». Попробуйте импорт XLSX или смените фильтры.
          </div>
          <Button variant="primary" disabled title="Демо MVP: загрузка файла не выполняется">
            Импорт XLSX (демо)
          </Button>
        </Card>
      )}

      {!effectiveLoading && filteredProducts.length > 0 && (
        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))',
            gap: 16,
          }}
        >
          {filteredProducts.map((p) => {
            const status = cardStatusFor(p);
            return (
              <div key={p.id} style={cardStyle}>
                <Link to={`/shop/products/${p.id}`} style={{ textDecoration: 'none', color: 'inherit' }}>
                  <ProductImage
                    src={p.image_url}
                    alt={p.name}
                    placeholderSize={42}
                    containerStyle={imageBox}
                    imgStyle={{ maxWidth: '100%', maxHeight: '100%', objectFit: 'contain' }}
                  />
                  <div style={{ padding: '12px 14px 4px' }}>
                    <span style={{ ...statusBadgeStyle, color: STATUS_COLORS[status], borderColor: STATUS_COLORS[status] }}>
                      {STATUS_LABELS[status]}
                    </span>
                    {p.brand && <div style={brandStyle}>{p.brand}</div>}
                    <div style={nameStyle}>{p.name}</div>
                    {p.category_name && (
                      <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 2 }}>{p.category_name}</div>
                    )}
                  </div>
                </Link>
                <div style={{ padding: '4px 14px 14px', marginTop: 'auto' }}>
                  <div style={priceRow}>
                    <span style={priceStyle}>{formatMoney(p.price, p.currency)}</span>
                    <span style={{ fontSize: 11, color: '#64748b' }}>WB</span>
                  </div>
                  <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                    <Button
                      variant="secondary"
                      size="sm"
                      disabled
                      title="Демо MVP: проверка показана как статус карточки"
                      style={{ flex: 1, justifyContent: 'center', minWidth: 90 }}
                    >
                      Проверить
                    </Button>
                    <Button
                      variant="primary"
                      size="sm"
                      disabled
                      title="Демо MVP: доработка не изменяет карточку"
                      style={{ flex: 1, justifyContent: 'center', minWidth: 90 }}
                    >
                      Доработать
                    </Button>
                  </div>
                  <Button
                    variant="ghost"
                    size="sm"
                    disabled
                    title="Демо MVP: подтверждение правок не выполняется"
                    style={{ width: '100%', marginTop: 6, justifyContent: 'center' }}
                  >
                    Подтвердить
                  </Button>
                </div>
              </div>
            );
          })}
        </div>
      )}

      {!effectiveLoading && filteredProducts.length > 0 && (
        <span style={footerNote}>
          Демо MVP: статусы и рекомендации уже показаны на экране. Импорт XLSX, изменение карточек, подтверждение правок и выгрузка файла не выполняются.
        </span>
      )}

      {totalPages > 1 && (
        <div style={{ display: 'flex', gap: 8, justifyContent: 'center', alignItems: 'center' }}>
          <Button variant="secondary" size="sm" onClick={() => setPage((prev) => Math.max(1, prev - 1))} disabled={page === 1}>
            ← Назад
          </Button>
          <span style={{ fontSize: 13, color: '#64748b' }}>
            Страница {page} из {totalPages}
          </span>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => setPage((prev) => Math.min(totalPages, prev + 1))}
            disabled={page === totalPages}
          >
            Вперёд →
          </Button>
        </div>
      )}
    </div>
  );
}

const labelStyle: React.CSSProperties = { fontSize: 12, color: '#64748b', fontWeight: 600, marginBottom: 5, display: 'block' };
const emptyHint: React.CSSProperties = { padding: 32, textAlign: 'center', color: '#94a3b8', fontSize: 14 };
const cardStyle: React.CSSProperties = {
  background: '#fff',
  border: '1px solid #e2e8f0',
  borderRadius: 10,
  boxShadow: '0 1px 3px rgba(0,0,0,0.05)',
  display: 'flex',
  flexDirection: 'column',
  overflow: 'hidden',
};
const imageBox: React.CSSProperties = {
  height: 160,
  background: '#f8fafc',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  borderBottom: '1px solid #f1f5f9',
};
const brandStyle: React.CSSProperties = { fontSize: 11, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.04em', fontWeight: 600, marginTop: 6 };
const nameStyle: React.CSSProperties = { fontSize: 14, fontWeight: 600, color: '#1e293b', marginTop: 2, lineHeight: 1.35 };
const priceRow: React.CSSProperties = { display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', marginBottom: 8 };
const priceStyle: React.CSSProperties = { fontSize: 16, fontWeight: 700, color: '#1e293b' };
const statusBadgeStyle: React.CSSProperties = {
  fontSize: 10,
  fontWeight: 700,
  textTransform: 'uppercase',
  letterSpacing: '0.04em',
  border: '1px solid',
  borderRadius: 999,
  padding: '2px 8px',
  display: 'inline-block',
};
const footerNote: React.CSSProperties = {
  display: 'block',
  color: '#64748b',
  fontSize: 12,
  lineHeight: 1.45,
  textAlign: 'center',
};
