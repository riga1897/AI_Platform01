import { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import api from '../../api/client';
import toast from 'react-hot-toast';
import { useEmployeeNode } from '../../hooks/useEmployeeNode';
import { ZonePageHero } from '../../components/ZonePageHero';
import { Button } from '../../components/ui/Button';

interface InventoryRecord {
  id: number;
  node: number;
  node_name: string;
  product: number;
  product_name: string;
  quantity: number;
  min_stock_level: number;
  is_low_stock: boolean;
}

interface PagedResponse<T> {
  results: T[];
  count: number;
}

interface EditState {
  id: number;
  quantity: string;
  min_stock_level: string;
  saving: boolean;
}

export default function EmployeeInventoryPage() {
  const nodeInfo = useEmployeeNode();
  const [records, setRecords] = useState<InventoryRecord[]>([]);
  const [loading, setLoading] = useState(true);
  const [nodeFilter, setNodeFilter] = useState('');
  const [lowStockOnly, setLowStockOnly] = useState(false);
  const [editState, setEditState] = useState<EditState | null>(null);

  const fetchInventory = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page_size: '200' });
      if (lowStockOnly) params.set('low_stock', 'true');
      if (nodeFilter) {
        params.set('node', nodeFilter);
      } else if (nodeInfo.isL2 && nodeInfo.nodeId) {
        params.set('node', String(nodeInfo.nodeId));
      }
      const res = await api.get<PagedResponse<InventoryRecord>>(`/api/v1/inventory/?${params}`);
      setRecords(res.data.results ?? []);
    } catch {
      toast.error('Не удалось загрузить остатки');
    } finally {
      setLoading(false);
    }
  }, [nodeFilter, lowStockOnly, nodeInfo]);

  useEffect(() => {
    if (!nodeInfo.loading) fetchInventory();
  }, [nodeInfo.loading, fetchInventory]);

  const openEdit = (r: InventoryRecord) => {
    setEditState({ id: r.id, quantity: String(r.quantity), min_stock_level: String(r.min_stock_level), saving: false });
  };

  const cancelEdit = () => setEditState(null);

  const saveEdit = async () => {
    if (!editState) return;
    const qty = parseInt(editState.quantity, 10);
    const minLevel = parseInt(editState.min_stock_level, 10);
    if (isNaN(qty) || qty < 0) {
      toast.error('Количество должно быть неотрицательным числом');
      return;
    }
    if (isNaN(minLevel) || minLevel < 0) {
      toast.error('Мин. порог должен быть неотрицательным числом');
      return;
    }
    setEditState((s) => s ? { ...s, saving: true } : null);
    try {
      const res = await api.patch<InventoryRecord>(`/api/v1/inventory/${editState.id}/`, {
        quantity: qty,
        min_stock_level: minLevel,
      });
      setRecords((prev) => prev.map((r) => (r.id === editState.id ? res.data : r)));
      toast.success('Остаток обновлён');
      setEditState(null);
    } catch {
      toast.error('Не удалось сохранить изменения');
      setEditState((s) => s ? { ...s, saving: false } : null);
    }
  };

  const lowCount = records.filter((r) => r.is_low_stock).length;

  const nodeSummaries = nodeInfo.isL1
    ? (() => {
        const map = new Map<number, { nodeId: number; nodeName: string; total: number; low: number }>();
        for (const cn of nodeInfo.childNodes) {
          map.set(cn.id, { nodeId: cn.id, nodeName: cn.name, total: 0, low: 0 });
        }
        for (const r of records) {
          const card = map.get(r.node);
          if (card) {
            card.total += 1;
            if (r.is_low_stock) card.low += 1;
          }
        }
        return Array.from(map.values());
      })()
    : [];

  return (
    <div style={styles.page}>
      <ZonePageHero
        zone="ops"
        eyebrow="Склад и точки"
        title="Остатки по узлам"
        subtitle="Контролируйте минимальные пороги и низкие остатки. Для сети L1 видны агрегаты по каждому франчайзи."
      >
        <Link to="/employee/products" style={{ textDecoration: 'none' }}>
          <Button variant="primary">Карточки товаров</Button>
        </Link>
        <Link to="/dashboard" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Дашборд</Button>
        </Link>
      </ZonePageHero>
      <div style={styles.header}>
        <h1 style={styles.title}>Остатки</h1>
        <p style={styles.subtitle}>
          {nodeInfo.isL1
            ? `Розничная сеть — ${nodeInfo.nodeName || ''}`
            : nodeInfo.isL2
            ? `ИП — ${nodeInfo.nodeName || ''}`
            : 'Все узлы'}
          {lowCount > 0 && (
            <span style={styles.lowBadge}>{lowCount} позиций на низком уровне</span>
          )}
        </p>
      </div>

      {nodeInfo.isL1 && nodeSummaries.length > 0 && (
        <div style={styles.summaryRow}>
          {nodeSummaries.map((s) => (
            <div key={s.nodeId} style={styles.summaryCard}>
              <div style={styles.summaryCardName}>{s.nodeName}</div>
              <div style={styles.summaryCardStat}>
                <span style={styles.summaryLabel}>Позиций</span>
                <span style={styles.summaryValue}>{s.total}</span>
              </div>
              <div style={styles.summaryCardStat}>
                <span style={styles.summaryLabel}>Низкий уровень</span>
                <span style={{ ...styles.summaryValue, color: s.low > 0 ? '#ef4444' : '#22c55e' }}>{s.low}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      <div style={styles.filters}>
        {nodeInfo.isL1 && (
          <select style={styles.select} value={nodeFilter} onChange={(e) => setNodeFilter(e.target.value)}>
            <option value="">Все дочерние ИП</option>
            {nodeInfo.childNodes.map((n) => (
              <option key={n.id} value={String(n.id)}>{n.name}</option>
            ))}
          </select>
        )}
        <label style={styles.checkboxLabel}>
          <input
            type="checkbox"
            checked={lowStockOnly}
            onChange={(e) => setLowStockOnly(e.target.checked)}
            style={{ marginRight: 6 }}
          />
          Только низкий уровень
        </label>
        <button style={styles.btnSecondary} onClick={fetchInventory}>Обновить</button>
      </div>

      {loading ? (
        <div style={styles.loading}>Загрузка остатков...</div>
      ) : records.length === 0 ? (
        <div style={{ ...styles.empty, padding: '32px 20px', border: '1px dashed #cbd5e1', borderRadius: 12, background: '#fff' }}>
          <div style={{ fontSize: 32, marginBottom: 10 }}>📊</div>
          <div style={{ fontWeight: 700, color: '#1e293b', marginBottom: 8 }}>Остатков не видно</div>
          <div style={{ color: '#64748b', marginBottom: 16, maxWidth: 440, margin: '0 auto 16px', lineHeight: 1.5 }}>
            Снимите фильтр «Только низкий уровень», выберите другой узел или заведите товары — тогда складские записи появятся автоматически.
          </div>
          <Link to="/employee/products" style={{ textDecoration: 'none' }}>
            <Button variant="primary">Перейти к товарам</Button>
          </Link>
        </div>
      ) : (
        <div style={styles.tableWrapper}>
          <table style={styles.table}>
            <thead>
              <tr>
                <th style={styles.th}>Узел</th>
                <th style={styles.th}>Товар</th>
                <th style={styles.th}>Количество</th>
                <th style={styles.th}>Мин. порог</th>
                <th style={styles.th}>Статус</th>
                <th style={styles.th}></th>
              </tr>
            </thead>
            <tbody>
              {records.map((r) => {
                const isEditing = editState?.id === r.id;
                return (
                  <tr
                    key={r.id}
                    style={{
                      ...styles.tr,
                      background: isEditing ? '#f0f9ff' : r.is_low_stock ? '#fef2f2' : undefined,
                    }}
                  >
                    <td style={styles.td}>{r.node_name}</td>
                    <td style={styles.td}>{r.product_name}</td>
                    <td style={{ ...styles.td, fontWeight: 700, color: r.is_low_stock && !isEditing ? '#ef4444' : '#1e293b' }}>
                      {isEditing ? (
                        <input
                          type="number"
                          min={0}
                          style={styles.editInput}
                          value={editState!.quantity}
                          onChange={(e) => setEditState((s) => s ? { ...s, quantity: e.target.value } : null)}
                          disabled={editState!.saving}
                          autoFocus
                        />
                      ) : r.quantity}
                    </td>
                    <td style={styles.td}>
                      {isEditing ? (
                        <input
                          type="number"
                          min={0}
                          style={styles.editInput}
                          value={editState!.min_stock_level}
                          onChange={(e) => setEditState((s) => s ? { ...s, min_stock_level: e.target.value } : null)}
                          disabled={editState!.saving}
                        />
                      ) : r.min_stock_level}
                    </td>
                    <td style={styles.td}>
                      {r.is_low_stock && !isEditing ? (
                        <span style={styles.lowBadgeInline}>⚠ Низкий уровень</span>
                      ) : !isEditing ? (
                        <span style={styles.okBadge}>✓ В норме</span>
                      ) : null}
                    </td>
                    <td style={{ ...styles.td, whiteSpace: 'nowrap' as const }}>
                      {isEditing ? (
                        <span style={styles.editActions}>
                          <button
                            style={styles.btnSave}
                            onClick={saveEdit}
                            disabled={editState!.saving}
                          >
                            {editState!.saving ? 'Сохранение...' : 'Сохранить'}
                          </button>
                          <button
                            style={styles.btnCancel}
                            onClick={cancelEdit}
                            disabled={editState!.saving}
                          >
                            Отмена
                          </button>
                        </span>
                      ) : (
                        <button
                          style={styles.btnEdit}
                          onClick={() => openEdit(r)}
                        >
                          Изменить
                        </button>
                      )}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  page: { display: 'flex', flexDirection: 'column', gap: 20 },
  header: { marginBottom: 4 },
  title: { fontSize: 22, fontWeight: 700, color: '#1e293b', marginBottom: 4 },
  subtitle: { fontSize: 14, color: '#64748b', display: 'flex', alignItems: 'center', gap: 12 },
  lowBadge: { background: '#fef2f2', color: '#ef4444', border: '1px solid #fecaca', borderRadius: 20, padding: '2px 10px', fontSize: 12, fontWeight: 600 },
  summaryRow: { display: 'flex', gap: 12, flexWrap: 'wrap' as const },
  summaryCard: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 10,
    padding: '14px 20px',
    minWidth: 180,
    display: 'flex',
    flexDirection: 'column' as const,
    gap: 8,
    boxShadow: '0 1px 3px rgba(0,0,0,0.04)',
  },
  summaryCardName: { fontSize: 13, fontWeight: 700, color: '#1e293b' },
  summaryCardStat: { display: 'flex', justifyContent: 'space-between', alignItems: 'center' },
  summaryLabel: { fontSize: 12, color: '#64748b' },
  summaryValue: { fontSize: 14, fontWeight: 700, color: '#1e293b' },
  filters: { display: 'flex', gap: 10, flexWrap: 'wrap' as const, alignItems: 'center' },
  select: { padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#1e293b', background: '#fff', cursor: 'pointer' },
  checkboxLabel: { fontSize: 13, color: '#475569', display: 'flex', alignItems: 'center', cursor: 'pointer' },
  btnSecondary: { padding: '8px 16px', background: '#f1f5f9', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#475569', cursor: 'pointer', fontWeight: 500 },
  loading: { padding: 32, textAlign: 'center' as const, color: '#64748b', fontSize: 14 },
  empty: { padding: 32, textAlign: 'center' as const, color: '#94a3b8', fontSize: 14 },
  tableWrapper: { overflowX: 'auto' as const, background: '#fff', borderRadius: 10, border: '1px solid #e2e8f0', boxShadow: '0 1px 3px rgba(0,0,0,0.04)' },
  table: { width: '100%', borderCollapse: 'collapse' as const },
  th: { padding: '10px 14px', textAlign: 'left' as const, fontSize: 12, fontWeight: 700, color: '#64748b', textTransform: 'uppercase' as const, letterSpacing: '0.04em', borderBottom: '1px solid #f1f5f9', background: '#f8fafc', whiteSpace: 'nowrap' as const },
  tr: { borderBottom: '1px solid #f1f5f9' },
  td: { padding: '10px 14px', fontSize: 13, color: '#1e293b', verticalAlign: 'middle' as const },
  lowBadgeInline: { display: 'inline-block', padding: '3px 10px', borderRadius: 20, fontSize: 12, fontWeight: 600, background: '#fef2f2', color: '#ef4444', border: '1px solid #fecaca' },
  okBadge: { display: 'inline-block', padding: '3px 10px', borderRadius: 20, fontSize: 12, fontWeight: 600, background: '#f0fdf4', color: '#22c55e', border: '1px solid #bbf7d0' },
  editInput: { width: 80, padding: '4px 8px', border: '1px solid #93c5fd', borderRadius: 5, fontSize: 13, color: '#1e293b', outline: 'none' },
  editActions: { display: 'inline-flex', gap: 6 },
  btnEdit: { padding: '5px 12px', background: '#f1f5f9', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 12, color: '#475569', cursor: 'pointer', fontWeight: 500 },
  btnSave: { padding: '5px 12px', background: '#2563eb', border: 'none', borderRadius: 6, fontSize: 12, color: '#fff', cursor: 'pointer', fontWeight: 600 },
  btnCancel: { padding: '5px 12px', background: '#f1f5f9', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 12, color: '#6b7280', cursor: 'pointer', fontWeight: 500 },
};
