import { useEffect, useState, useCallback } from 'react';
import api from '../../api/client';
import toast from 'react-hot-toast';
import { useEmployeeNode, ChildNode } from '../../hooks/useEmployeeNode';

interface OrderItem {
  id: number;
  product: number;
  product_name: string;
  quantity: number;
  unit_price: string;
  line_total: string;
}

interface Order {
  id: number;
  buyer: number;
  buyer_display: string;
  seller_node: number;
  seller_node_name: string;
  status: string;
  status_display: string;
  total_amount: string;
  currency: string;
  note: string;
  items: OrderItem[];
  created_at: string;
  updated_at: string;
}

interface PagedResponse<T> {
  results: T[];
  count: number;
}

const ORDER_STATUSES = [
  { value: '', label: 'Все статусы' },
  { value: 'PENDING', label: 'Ожидает' },
  { value: 'CONFIRMED', label: 'Подтверждён' },
  { value: 'SHIPPED', label: 'Отправлен' },
  { value: 'DELIVERED', label: 'Доставлен' },
  { value: 'CANCELLED', label: 'Отменён' },
];

const STATUS_TRANSITIONS: Record<string, string[]> = {
  PENDING: ['CONFIRMED', 'CANCELLED'],
  CONFIRMED: ['SHIPPED', 'CANCELLED'],
  SHIPPED: ['DELIVERED', 'CANCELLED'],
  DELIVERED: [],
  CANCELLED: [],
};

const STATUS_COLORS: Record<string, string> = {
  PENDING: '#f59e0b',
  CONFIRMED: '#3b82f6',
  SHIPPED: '#8b5cf6',
  DELIVERED: '#22c55e',
  CANCELLED: '#ef4444',
};

function formatCurrency(amount: string, currency: string): string {
  const num = parseFloat(amount);
  return new Intl.NumberFormat('ru-RU', {
    style: 'currency',
    currency: currency || 'RUB',
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(num);
}

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString('ru-RU', {
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}

interface NodeSummaryCard {
  nodeId: number;
  nodeName: string;
  orderCount: number;
  revenue: number;
}

function buildNodeSummaries(orders: Order[], childNodes: ChildNode[]): NodeSummaryCard[] {
  const map = new Map<number, NodeSummaryCard>();
  for (const cn of childNodes) {
    map.set(cn.id, { nodeId: cn.id, nodeName: cn.name, orderCount: 0, revenue: 0 });
  }
  for (const o of orders) {
    const card = map.get(o.seller_node);
    if (card) {
      card.orderCount += 1;
      if (o.status !== 'CANCELLED') {
        card.revenue += parseFloat(o.total_amount || '0');
      }
    }
  }
  return Array.from(map.values());
}

export default function EmployeeOrdersPage() {
  const nodeInfo = useEmployeeNode();
  const [orders, setOrders] = useState<Order[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('');
  const [nodeFilter, setNodeFilter] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [changingStatus, setChangingStatus] = useState<number | null>(null);

  const fetchOrders = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page_size: '200' });
      if (statusFilter) params.set('status', statusFilter);
      if (nodeFilter) params.set('seller_node', nodeFilter);
      if (dateFrom) params.set('created_after', dateFrom);
      if (dateTo) params.set('created_before', dateTo);
      if (!nodeInfo.isOrphan && !nodeFilter) {
        if (nodeInfo.isL2 && nodeInfo.nodeId) {
          params.set('seller_node', String(nodeInfo.nodeId));
        }
      }
      const res = await api.get<PagedResponse<Order>>(`/api/v1/orders/?${params}`);
      setOrders(res.data.results ?? []);
    } catch {
      toast.error('Не удалось загрузить заказы');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, nodeFilter, dateFrom, dateTo, nodeInfo]);

  useEffect(() => {
    if (!nodeInfo.loading) fetchOrders();
  }, [nodeInfo.loading, fetchOrders]);

  const handleStatusChange = async (orderId: number, newStatus: string) => {
    setChangingStatus(orderId);
    try {
      await api.patch(`/api/v1/orders/${orderId}/`, { status: newStatus });
      toast.success('Статус обновлён');
      setOrders((prev) =>
        prev.map((o) =>
          o.id === orderId
            ? { ...o, status: newStatus, status_display: ORDER_STATUSES.find((s) => s.value === newStatus)?.label ?? newStatus }
            : o,
        ),
      );
    } catch {
      toast.error('Не удалось обновить статус');
    } finally {
      setChangingStatus(null);
    }
  };

  const nodeSummaries = nodeInfo.isL1 ? buildNodeSummaries(orders, nodeInfo.childNodes) : [];

  return (
    <div style={styles.page}>
      <div style={styles.header}>
        <h1 style={styles.title}>Заказы</h1>
        <p style={styles.subtitle}>
          {nodeInfo.isL1
            ? `Розничная сеть — ${nodeInfo.nodeName || ''} (все дочерние ИП)`
            : nodeInfo.isL2
            ? `ИП — ${nodeInfo.nodeName || ''}`
            : 'Все узлы'}
        </p>
      </div>

      {nodeInfo.isL1 && nodeSummaries.length > 0 && (
        <div style={styles.summaryRow}>
          {nodeSummaries.map((s) => (
            <div key={s.nodeId} style={styles.summaryCard}>
              <div style={styles.summaryCardName}>{s.nodeName}</div>
              <div style={styles.summaryCardStat}>
                <span style={styles.summaryLabel}>Заказов</span>
                <span style={styles.summaryValue}>{s.orderCount}</span>
              </div>
              <div style={styles.summaryCardStat}>
                <span style={styles.summaryLabel}>Выручка</span>
                <span style={{ ...styles.summaryValue, color: '#22c55e' }}>
                  {new Intl.NumberFormat('ru-RU', { style: 'currency', currency: 'RUB', maximumFractionDigits: 0 }).format(s.revenue)}
                </span>
              </div>
            </div>
          ))}
        </div>
      )}

      <div style={styles.filters}>
        <select style={styles.select} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          {ORDER_STATUSES.map((s) => (
            <option key={s.value} value={s.value}>{s.label}</option>
          ))}
        </select>
        {nodeInfo.isL1 && (
          <select style={styles.select} value={nodeFilter} onChange={(e) => setNodeFilter(e.target.value)}>
            <option value="">Все дочерние ИП</option>
            {nodeInfo.childNodes.map((n) => (
              <option key={n.id} value={String(n.id)}>{n.name}</option>
            ))}
          </select>
        )}
        <input
          type="date"
          style={styles.input}
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
          placeholder="С даты"
        />
        <input
          type="date"
          style={styles.input}
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
          placeholder="По дату"
        />
        <button style={styles.btnSecondary} onClick={fetchOrders}>Обновить</button>
      </div>

      {loading ? (
        <div style={styles.loading}>Загрузка заказов...</div>
      ) : orders.length === 0 ? (
        <div style={styles.empty}>Заказы не найдены</div>
      ) : (
        <div style={styles.tableWrapper}>
          <table style={styles.table}>
            <thead>
              <tr>
                <th style={styles.th}>№</th>
                <th style={styles.th}>Покупатель</th>
                <th style={styles.th}>Узел-продавец</th>
                <th style={styles.th}>Сумма</th>
                <th style={styles.th}>Статус</th>
                <th style={styles.th}>Дата</th>
                <th style={styles.th}>Действие</th>
              </tr>
            </thead>
            <tbody>
              {orders.map((order) => {
                const nextStatuses = STATUS_TRANSITIONS[order.status] ?? [];
                return (
                  <tr key={order.id} style={styles.tr}>
                    <td style={styles.td}>#{order.id}</td>
                    <td style={styles.td}>{order.buyer_display}</td>
                    <td style={styles.td}>{order.seller_node_name}</td>
                    <td style={styles.td}>{formatCurrency(order.total_amount, order.currency)}</td>
                    <td style={styles.td}>
                      <span style={{ ...styles.statusBadge, background: STATUS_COLORS[order.status] + '22', color: STATUS_COLORS[order.status], borderColor: STATUS_COLORS[order.status] + '44' }}>
                        {order.status_display}
                      </span>
                    </td>
                    <td style={styles.td}>{formatDate(order.created_at)}</td>
                    <td style={styles.td}>
                      {nextStatuses.length > 0 ? (
                        <select
                          style={styles.selectSmall}
                          value=""
                          disabled={changingStatus === order.id}
                          onChange={(e) => {
                            if (e.target.value) handleStatusChange(order.id, e.target.value);
                          }}
                        >
                          <option value="">Сменить статус</option>
                          {nextStatuses.map((s) => (
                            <option key={s} value={s}>
                              → {ORDER_STATUSES.find((x) => x.value === s)?.label ?? s}
                            </option>
                          ))}
                        </select>
                      ) : (
                        <span style={{ fontSize: 12, color: '#94a3b8' }}>—</span>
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
  subtitle: { fontSize: 14, color: '#64748b' },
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
  selectSmall: { padding: '4px 8px', border: '1px solid #e2e8f0', borderRadius: 6, fontSize: 12, color: '#1e293b', background: '#fff', cursor: 'pointer' },
  input: { padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#1e293b', background: '#fff' },
  btnSecondary: { padding: '8px 16px', background: '#f1f5f9', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#475569', cursor: 'pointer', fontWeight: 500 },
  loading: { padding: 32, textAlign: 'center' as const, color: '#64748b', fontSize: 14 },
  empty: { padding: 32, textAlign: 'center' as const, color: '#94a3b8', fontSize: 14 },
  tableWrapper: { overflowX: 'auto' as const, background: '#fff', borderRadius: 10, border: '1px solid #e2e8f0', boxShadow: '0 1px 3px rgba(0,0,0,0.04)' },
  table: { width: '100%', borderCollapse: 'collapse' as const },
  th: { padding: '10px 14px', textAlign: 'left' as const, fontSize: 12, fontWeight: 700, color: '#64748b', textTransform: 'uppercase' as const, letterSpacing: '0.04em', borderBottom: '1px solid #f1f5f9', background: '#f8fafc', whiteSpace: 'nowrap' as const },
  tr: { borderBottom: '1px solid #f1f5f9' },
  td: { padding: '10px 14px', fontSize: 13, color: '#1e293b', verticalAlign: 'middle' as const },
  statusBadge: { display: 'inline-block', padding: '3px 10px', borderRadius: 20, fontSize: 12, fontWeight: 600, border: '1px solid', whiteSpace: 'nowrap' as const },
};
