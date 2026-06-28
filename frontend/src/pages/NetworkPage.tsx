import { useEffect, useMemo, useState, useCallback } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import api from '../api/client';
import toast from 'react-hot-toast';
import {
  NodeTypeBadge,
  LevelBadge,
  SupplierChain,
  NODE_TYPE_LABELS,
  type SupplierChainNode,
} from '../components/network/NodeBadge';
import MapView from './MapView';
import { ZonePageHero } from '../components/ZonePageHero';
import { Button } from '../components/ui/Button';

interface NetworkNode {
  id: number;
  name: string;
  node_type: string;
  node_type_display: string;
  hierarchy_level: number;
  supplier: number | null;
  supplier_name: string | null;
  supplier_chain: SupplierChainNode[];
  clients_count: number;
  debt: string;
  email: string;
  country: string;
  city: string;
  street: string;
  house_number: string;
}

interface TreeNode extends NetworkNode {
  children: TreeNode[];
}

const NODE_TYPES: Array<{ value: string; label: string }> = [
  { value: '', label: 'Все типы' },
  { value: 'FACTORY', label: 'Заводы' },
  { value: 'RETAIL_NETWORK', label: 'Розничные сети' },
  { value: 'INDIVIDUAL_ENTREPRENEUR', label: 'ИП' },
];

const LEVELS: Array<{ value: string; label: string }> = [
  { value: '', label: 'Все уровни' },
  { value: '0', label: 'L0 — Заводы' },
  { value: '1', label: 'L1 — Сети' },
  { value: '2', label: 'L2 — ИП' },
];

function buildTree(nodes: NetworkNode[]): TreeNode[] {
  const map = new Map<number, TreeNode>();
  nodes.forEach((n) => map.set(n.id, { ...n, children: [] }));
  const roots: TreeNode[] = [];
  map.forEach((node) => {
    if (node.supplier && map.has(node.supplier)) {
      map.get(node.supplier)!.children.push(node);
    } else {
      roots.push(node);
    }
  });
  const sortFn = (a: TreeNode, b: TreeNode) =>
    a.hierarchy_level - b.hierarchy_level || a.name.localeCompare(b.name);
  const sortRec = (arr: TreeNode[]) => {
    arr.sort(sortFn);
    arr.forEach((n) => sortRec(n.children));
  };
  sortRec(roots);
  return roots;
}

function collectAncestorIds(nodes: NetworkNode[], targetId: number): Set<number> {
  const byId = new Map(nodes.map((n) => [n.id, n]));
  const result = new Set<number>();
  let current = byId.get(targetId);
  while (current && current.supplier && byId.has(current.supplier)) {
    result.add(current.supplier);
    current = byId.get(current.supplier);
  }
  return result;
}

export default function NetworkPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const [allNodes, setAllNodes] = useState<NetworkNode[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState('');
  const [nodeTypeFilter, setNodeTypeFilter] = useState('');
  const [levelFilter, setLevelFilter] = useState('');
  const [expanded, setExpanded] = useState<Set<number>>(new Set());
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [viewMode, setViewMode] = useState<'tree' | 'map'>('tree');

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await api.get('/api/v1/network-nodes/');
      const data = res.data;
      const list: NetworkNode[] = Array.isArray(data) ? data : Array.isArray(data?.results) ? data.results : [];
      setAllNodes(list);
      setExpanded(new Set(list.filter((n) => n.hierarchy_level === 0).map((n) => n.id)));
    } catch (e) {
      setError('Не удалось загрузить дерево сети');
      toast.error('Не удалось загрузить дерево сети');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // Подсветка из query-параметра ?node=ID.
  useEffect(() => {
    const fromQuery = searchParams.get('node');
    if (fromQuery && allNodes.length > 0) {
      const id = parseInt(fromQuery, 10);
      if (!Number.isNaN(id)) {
        setSelectedId(id);
        const ancestors = collectAncestorIds(allNodes, id);
        setExpanded((prev) => new Set([...prev, ...ancestors]));
      }
    }
  }, [searchParams, allNodes]);

  const tree = useMemo(() => buildTree(allNodes), [allNodes]);

  const matchedIds = useMemo(() => {
    const q = search.trim().toLowerCase();
    const matches = new Set<number>();
    allNodes.forEach((n) => {
      if (nodeTypeFilter && n.node_type !== nodeTypeFilter) return;
      if (levelFilter !== '' && String(n.hierarchy_level) !== levelFilter) return;
      if (q && !n.name.toLowerCase().includes(q) && !n.city.toLowerCase().includes(q)) return;
      matches.add(n.id);
    });
    // Добавляем предков совпадений, чтобы корректно отрисовать пути.
    const expanded = new Set<number>(matches);
    matches.forEach((id) => {
      collectAncestorIds(allNodes, id).forEach((a) => expanded.add(a));
    });
    return { matches, withAncestors: expanded };
  }, [allNodes, search, nodeTypeFilter, levelFilter]);

  const hasFilters = !!(search || nodeTypeFilter || levelFilter);
  const selected = selectedId != null ? allNodes.find((n) => n.id === selectedId) ?? null : null;
  const directClients = useMemo(
    () => (selected ? allNodes.filter((n) => n.supplier === selected.id) : []),
    [selected, allNodes],
  );

  const toggle = (id: number) => {
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const expandAll = () => setExpanded(new Set(allNodes.map((n) => n.id)));
  const collapseAll = () => setExpanded(new Set());

  const handleSelect = (id: number) => {
    setSelectedId(id);
    setSearchParams((prev) => {
      const next = new URLSearchParams(prev);
      next.set('node', String(id));
      return next;
    });
    const ancestors = collectAncestorIds(allNodes, id);
    setExpanded((prev) => new Set([...prev, ...ancestors]));
  };

  const renderNode = (node: TreeNode, depth: number): JSX.Element | null => {
    const passes = !hasFilters || matchedIds.withAncestors.has(node.id);
    if (!passes) return null;
    const visibleChildren = node.children
      .map((c) => renderNode(c, depth + 1))
      .filter(Boolean) as JSX.Element[];
    const isExpanded = expanded.has(node.id) || hasFilters;
    const hasChildren = node.children.length > 0;
    const isMatch = !hasFilters || matchedIds.matches.has(node.id);
    const isSelected = selectedId === node.id;

    return (
      <div key={node.id} style={{ marginLeft: depth === 0 ? 0 : 18 }}>
        <div
          style={{
            ...rowStyle,
            background: isSelected ? '#eff6ff' : isMatch ? '#fff' : '#fafafa',
            borderLeft: isSelected ? '3px solid #2563eb' : '3px solid transparent',
            opacity: isMatch ? 1 : 0.55,
          }}
        >
          <button
            type="button"
            onClick={() => hasChildren && toggle(node.id)}
            style={{
              ...chevronBtn,
              visibility: hasChildren ? 'visible' : 'hidden',
            }}
            aria-label={isExpanded ? 'Свернуть' : 'Развернуть'}
          >
            {isExpanded ? '▾' : '▸'}
          </button>
          <button
            type="button"
            onClick={() => handleSelect(node.id)}
            style={nameBtn}
          >
            <span style={{ fontWeight: 700, color: '#1e293b' }}>{node.name}</span>
          </button>
          <NodeTypeBadge nodeType={node.node_type} short />
          <LevelBadge level={node.hierarchy_level} />
          {node.city && <span style={meta}>📍 {node.city}</span>}
          {hasChildren && (
            <span style={meta}>
              {node.children.length} {childrenWord(node.children.length)}
            </span>
          )}
          {parseFloat(node.debt) > 0 && (() => {
            const chainName =
              node.supplier_name ||
              node.supplier_chain?.[node.supplier_chain.length - 1]?.name ||
              null;
            return (
              <span
                style={debtBadge}
                title={
                  chainName
                    ? `Задолженность перед поставщиком «${chainName}»`
                    : 'Задолженность перед поставщиком'
                }
              >
                долг перед {chainName ? `«${chainName}»` : 'поставщиком'}:{' '}
                {parseFloat(node.debt).toLocaleString('ru-RU')} ₽
              </span>
            );
          })()}
        </div>
        {isExpanded && visibleChildren.length > 0 && (
          <div style={{ borderLeft: '1px dashed #e2e8f0', marginLeft: 8, paddingLeft: 0 }}>
            {visibleChildren}
          </div>
        )}
      </div>
    );
  };

  return (
    <div style={styles.root}>
      <ZonePageHero
        zone="ops"
        eyebrow="Топология сети"
        title="Сеть поставщиков и партнёров"
        subtitle={`Иерархия L0 → L1 → L2, задолженности и география. Сейчас в справочнике ${allNodes.length} узлов — фильтруйте и переключайтесь на карту.`}
      >
        <Link to="/dashboard" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">На дашборд</Button>
        </Link>
        <Link to="/supplier-catalog" style={{ textDecoration: 'none' }}>
          <Button variant="ghost">Каталог B2B</Button>
        </Link>
      </ZonePageHero>
      <div style={styles.header}>
        <div>
          <h1 style={styles.title}>Сеть поставщиков</h1>
          <p style={styles.subtitle}>
            Иерархия узлов: Заводы (L0) → Розничные сети (L1) → ИП (L2). Всего {allNodes.length} узлов.
          </p>
        </div>
      </div>

      <div style={styles.toolbar}>
        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Поиск по названию или городу..."
          style={styles.search}
        />
        <select
          value={nodeTypeFilter}
          onChange={(e) => setNodeTypeFilter(e.target.value)}
          style={styles.select}
        >
          {NODE_TYPES.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
        <select
          value={levelFilter}
          onChange={(e) => setLevelFilter(e.target.value)}
          style={styles.select}
        >
          {LEVELS.map((o) => (
            <option key={o.value} value={o.value}>{o.label}</option>
          ))}
        </select>
        {viewMode === 'tree' && (
          <>
            <button onClick={expandAll} style={styles.toolBtn}>Развернуть все</button>
            <button onClick={collapseAll} style={styles.toolBtn}>Свернуть все</button>
          </>
        )}
        <div style={styles.viewToggle}>
          <button
            onClick={() => setViewMode('tree')}
            style={{ ...styles.viewBtn, ...(viewMode === 'tree' ? styles.viewBtnActive : {}) }}
            aria-pressed={viewMode === 'tree'}
          >
            ☰ Дерево
          </button>
          <button
            onClick={() => setViewMode('map')}
            style={{ ...styles.viewBtn, ...(viewMode === 'map' ? styles.viewBtnActive : {}) }}
            aria-pressed={viewMode === 'map'}
          >
            ⬡ Карта
          </button>
        </div>
      </div>

      <div style={styles.layout}>
        <div style={viewMode === 'map' ? styles.mapBox : styles.treeBox}>
          {loading ? (
            <div style={styles.empty}>Загрузка дерева...</div>
          ) : error ? (
            <div style={styles.empty}>{error}</div>
          ) : viewMode === 'map' ? (
            <MapView nodes={allNodes} selectedId={selectedId} onSelect={handleSelect} />
          ) : tree.length === 0 ? (
            <div style={styles.empty}>В сети ещё нет узлов</div>
          ) : (
            <div>{tree.map((n) => renderNode(n, 0))}</div>
          )}
        </div>

        <aside style={styles.detail}>
          {!selected ? (
            <div style={styles.detailEmpty}>
              <div style={{ fontSize: 32, marginBottom: 10 }}>🌐</div>
              <div style={{ fontWeight: 600, color: '#475569', marginBottom: 4 }}>
                Выберите узел в дереве
              </div>
              <div style={{ fontSize: 12, color: '#94a3b8' }}>
                Поставщик, прямые клиенты, контакты и долг будут показаны здесь.
              </div>
            </div>
          ) : (
            <div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center', marginBottom: 6 }}>
                <NodeTypeBadge nodeType={selected.node_type} />
                <LevelBadge level={selected.hierarchy_level} />
              </div>
              <h2 style={styles.detailTitle}>{selected.name}</h2>
              {(selected.city || selected.country) && (
                <div style={{ fontSize: 13, color: '#64748b', marginBottom: 12 }}>
                  📍 {[selected.country, selected.city].filter(Boolean).join(', ')}
                  {selected.street && `, ${selected.street}`}
                  {selected.house_number && ` ${selected.house_number}`}
                </div>
              )}

              <div style={styles.detailSection}>
                <div style={styles.sectionLabel}>Цепочка поставки</div>
                <SupplierChain
                  chain={selected.supplier_chain}
                  current={{ name: selected.name }}
                  onNodeClick={handleSelect}
                />
              </div>

              <div style={styles.detailSection}>
                <div style={styles.sectionLabel}>Поставщик</div>
                {selected.supplier && selected.supplier_name ? (
                  <button
                    type="button"
                    onClick={() => handleSelect(selected.supplier!)}
                    style={styles.linkBtn}
                  >
                    {selected.supplier_name}
                  </button>
                ) : (
                  <span style={{ fontSize: 13, color: '#94a3b8', fontStyle: 'italic' }}>
                    Нет поставщика (корневой узел)
                  </span>
                )}
                {parseFloat(selected.debt) > 0 && (() => {
                  const chainTail =
                    selected.supplier_chain?.[selected.supplier_chain.length - 1] ?? null;
                  const linkId = selected.supplier ?? chainTail?.id ?? null;
                  const linkName = selected.supplier_name || chainTail?.name || null;
                  return (
                    <div style={{ marginTop: 6, fontSize: 13, color: '#dc2626' }}>
                      {linkId && linkName ? (
                        <>
                          Долг перед поставщиком{' '}
                          <button
                            type="button"
                            onClick={() => handleSelect(linkId)}
                            style={{
                              ...styles.linkBtn,
                              color: '#dc2626',
                              fontWeight: 700,
                              padding: 0,
                            }}
                          >
                            «{linkName}»
                          </button>
                          : {parseFloat(selected.debt).toLocaleString('ru-RU')} ₽
                        </>
                      ) : (
                        <>Долг перед поставщиком: {parseFloat(selected.debt).toLocaleString('ru-RU')} ₽</>
                      )}
                    </div>
                  );
                })()}
              </div>

              <div style={styles.detailSection}>
                <div style={styles.sectionLabel}>
                  Прямые клиенты ({directClients.length})
                </div>
                {directClients.length === 0 ? (
                  <div style={{ fontSize: 12, color: '#94a3b8', fontStyle: 'italic' }}>
                    Нет прямых клиентов
                  </div>
                ) : (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 4 }}>
                    {directClients.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => handleSelect(c.id)}
                        style={styles.clientBtn}
                      >
                        <span style={{ fontWeight: 600, color: '#334155' }}>{c.name}</span>
                        <span style={{ display: 'flex', gap: 4, alignItems: 'center' }}>
                          <NodeTypeBadge nodeType={c.node_type} short />
                          {c.city && <span style={{ fontSize: 11, color: '#94a3b8' }}>{c.city}</span>}
                        </span>
                      </button>
                    ))}
                  </div>
                )}
              </div>

              <div style={styles.detailSection}>
                <div style={styles.sectionLabel}>Контакты</div>
                <div style={{ fontSize: 13, color: '#334155' }}>{selected.email || '—'}</div>
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

function childrenWord(n: number): string {
  const mod10 = n % 10;
  const mod100 = n % 100;
  if (mod10 === 1 && mod100 !== 11) return 'клиент';
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return 'клиента';
  return 'клиентов';
}

const rowStyle: React.CSSProperties = {
  display: 'flex',
  alignItems: 'center',
  gap: 8,
  padding: '6px 10px',
  borderRadius: 6,
  marginBottom: 2,
  flexWrap: 'wrap',
};

const chevronBtn: React.CSSProperties = {
  background: 'transparent',
  border: 'none',
  fontSize: 11,
  color: '#64748b',
  cursor: 'pointer',
  padding: 0,
  width: 14,
  textAlign: 'center',
};

const nameBtn: React.CSSProperties = {
  background: 'transparent',
  border: 'none',
  padding: 0,
  cursor: 'pointer',
  fontSize: 13,
  textAlign: 'left',
  flexShrink: 0,
};

const meta: React.CSSProperties = { fontSize: 11, color: '#94a3b8' };
const debtBadge: React.CSSProperties = {
  fontSize: 11,
  color: '#b91c1c',
  background: '#fef2f2',
  border: '1px solid #fecaca',
  borderRadius: 4,
  padding: '1px 6px',
  fontWeight: 600,
};

const styles: Record<string, React.CSSProperties> = {
  root: { maxWidth: 1200, margin: '0 auto' },
  header: { marginBottom: 16 },
  title: { fontSize: 22, fontWeight: 700, color: '#1e293b', margin: 0 },
  subtitle: { fontSize: 13, color: '#64748b', marginTop: 4 },
  toolbar: { display: 'flex', gap: 8, marginBottom: 16, flexWrap: 'wrap', alignItems: 'center' },
  viewToggle: {
    display: 'flex',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    overflow: 'hidden',
    marginLeft: 'auto',
  },
  viewBtn: {
    padding: '8px 14px',
    background: '#f8fafc',
    color: '#64748b',
    border: 'none',
    borderRight: '1px solid #e2e8f0',
    cursor: 'pointer',
    fontSize: 12,
    fontWeight: 500,
  },
  viewBtnActive: {
    background: '#2563eb',
    color: '#fff',
  },
  search: {
    flex: '1 1 220px',
    padding: '8px 12px',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    fontSize: 13,
    outline: 'none',
  },
  select: {
    padding: '8px 12px',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    fontSize: 13,
    background: '#fff',
    color: '#1e293b',
  },
  toolBtn: {
    padding: '8px 12px',
    background: '#f1f5f9',
    color: '#475569',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    cursor: 'pointer',
    fontSize: 12,
  },
  layout: { display: 'grid', gridTemplateColumns: '1fr 340px', gap: 16, alignItems: 'flex-start' },
  treeBox: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 12,
    padding: '14px 12px',
    minHeight: 300,
    maxHeight: 'calc(100vh - 220px)',
    overflowY: 'auto',
  },
  mapBox: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 12,
    padding: '14px 12px',
    minHeight: 300,
  },
  empty: { padding: '40px 0', textAlign: 'center', color: '#94a3b8', fontSize: 14 },
  detail: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 12,
    padding: '18px 18px',
    position: 'sticky',
    top: 16,
  },
  detailEmpty: { textAlign: 'center', padding: '40px 10px', color: '#94a3b8' },
  detailTitle: { fontSize: 17, fontWeight: 700, color: '#1e293b', margin: '0 0 6px' },
  detailSection: {
    paddingTop: 12,
    marginTop: 12,
    borderTop: '1px solid #f1f5f9',
  },
  sectionLabel: {
    fontSize: 10,
    fontWeight: 700,
    color: '#94a3b8',
    textTransform: 'uppercase',
    letterSpacing: '0.07em',
    marginBottom: 6,
  },
  linkBtn: {
    background: 'transparent',
    border: 'none',
    color: '#2563eb',
    cursor: 'pointer',
    padding: 0,
    fontSize: 14,
    fontWeight: 600,
    textDecoration: 'underline',
    textUnderlineOffset: 2,
  },
  clientBtn: {
    background: '#f8fafc',
    border: '1px solid #e2e8f0',
    borderRadius: 7,
    padding: '7px 10px',
    cursor: 'pointer',
    display: 'flex',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 8,
    fontSize: 12,
    textAlign: 'left',
  },
};
