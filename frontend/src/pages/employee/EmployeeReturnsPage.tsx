import { useEffect, useState, useCallback } from 'react';
import { Link } from 'react-router-dom';
import api from '../../api/client';
import toast from 'react-hot-toast';
import { useEmployeeNode } from '../../hooks/useEmployeeNode';
import { ZonePageHero } from '../../components/ZonePageHero';
import { Button } from '../../components/ui/Button';

interface ReturnRequest {
  id: number;
  order: number;
  product: number;
  product_name: string;
  buyer: number;
  node: number;
  node_name?: string;
  reason: string;
  reason_display: string;
  status: string;
  status_display: string;
  description: string;
  resolution_note: string;
  created_at: string;
  updated_at: string;
}

interface PagedResponse<T> {
  results: T[];
  count: number;
}

const RETURN_STATUSES = [
  { value: '', label: 'Все статусы' },
  { value: 'PENDING', label: 'На рассмотрении' },
  { value: 'APPROVED', label: 'Одобрен' },
  { value: 'REJECTED', label: 'Отклонён' },
];

const STATUS_COLORS: Record<string, string> = {
  PENDING: '#f59e0b',
  APPROVED: '#22c55e',
  REJECTED: '#ef4444',
};

function formatDate(iso: string): string {
  return new Date(iso).toLocaleString('ru-RU', {
    day: '2-digit', month: '2-digit', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}

interface ResolutionModalProps {
  returnId: number;
  newStatus: string;
  onConfirm: (note: string) => void;
  onCancel: () => void;
}

function ResolutionModal({ returnId, newStatus, onConfirm, onCancel }: ResolutionModalProps) {
  const [note, setNote] = useState('');
  return (
    <div style={modalStyles.overlay}>
      <div style={modalStyles.box}>
        <h3 style={{ fontSize: 16, fontWeight: 700, color: '#1e293b', marginBottom: 12 }}>
          {newStatus === 'APPROVED' ? 'Одобрить возврат' : 'Отклонить возврат'} #{returnId}
        </h3>
        <label style={modalStyles.label}>Комментарий к решению (необязательно)</label>
        <textarea
          style={modalStyles.textarea}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Укажите причину решения..."
          rows={3}
        />
        <div style={modalStyles.actions}>
          <button style={modalStyles.btnCancel} onClick={onCancel}>Отмена</button>
          <button
            style={newStatus === 'APPROVED' ? modalStyles.btnApprove : modalStyles.btnReject}
            onClick={() => onConfirm(note)}
          >
            {newStatus === 'APPROVED' ? 'Одобрить' : 'Отклонить'}
          </button>
        </div>
      </div>
    </div>
  );
}

export default function EmployeeReturnsPage() {
  const nodeInfo = useEmployeeNode();
  const [returns, setReturns] = useState<ReturnRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [statusFilter, setStatusFilter] = useState('');
  const [nodeFilter, setNodeFilter] = useState('');
  const [pendingAction, setPendingAction] = useState<{ id: number; status: string } | null>(null);

  const fetchReturns = useCallback(async () => {
    setLoading(true);
    try {
      const params = new URLSearchParams({ page_size: '200' });
      if (statusFilter) params.set('status', statusFilter);
      if (nodeFilter) {
        params.set('node', nodeFilter);
      } else if (nodeInfo.isL2 && nodeInfo.nodeId) {
        params.set('node', String(nodeInfo.nodeId));
      }
      const res = await api.get<PagedResponse<ReturnRequest>>(`/api/v1/return-requests/?${params}`);
      setReturns(res.data.results ?? []);
    } catch {
      toast.error('Не удалось загрузить заявки на возврат');
    } finally {
      setLoading(false);
    }
  }, [statusFilter, nodeFilter, nodeInfo]);

  useEffect(() => {
    if (!nodeInfo.loading) fetchReturns();
  }, [nodeInfo.loading, fetchReturns]);

  const handleStatusChange = async (returnId: number, newStatus: string, note: string) => {
    setPendingAction(null);
    try {
      const payload: Record<string, string> = { status: newStatus };
      if (note) payload.resolution_note = note;
      await api.patch(`/api/v1/return-requests/${returnId}/`, payload);
      toast.success('Статус возврата обновлён');
      setReturns((prev) =>
        prev.map((r) =>
          r.id === returnId
            ? {
                ...r,
                status: newStatus,
                status_display: RETURN_STATUSES.find((s) => s.value === newStatus)?.label ?? newStatus,
                resolution_note: note || r.resolution_note,
              }
            : r,
        ),
      );
    } catch {
      toast.error('Не удалось обновить статус');
    }
  };

  return (
    <div style={styles.page}>
      {pendingAction && (
        <ResolutionModal
          returnId={pendingAction.id}
          newStatus={pendingAction.status}
          onConfirm={(note) => handleStatusChange(pendingAction.id, pendingAction.status, note)}
          onCancel={() => setPendingAction(null)}
        />
      )}

      <ZonePageHero
        zone="ops"
        eyebrow="Сервис и CRM"
        title="Заявки на возврат"
        subtitle="Согласуйте возвраты по узлам сети: статусы, комментарии покупателей и решение фиксируются в одной таблице."
      >
        <Link to="/employee/orders" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Заказы узла</Button>
        </Link>
        <Link to="/dashboard" style={{ textDecoration: 'none' }}>
          <Button variant="ghost">Дашборд</Button>
        </Link>
      </ZonePageHero>
      <div style={styles.header}>
        <h1 style={styles.title}>Заявки на возврат</h1>
        <p style={styles.subtitle}>
          {nodeInfo.isL1
            ? `Розничная сеть — ${nodeInfo.nodeName || ''}`
            : nodeInfo.isL2
            ? `ИП — ${nodeInfo.nodeName || ''}`
            : 'Все узлы'}
        </p>
      </div>

      <div style={styles.filters}>
        <select style={styles.select} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          {RETURN_STATUSES.map((s) => (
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
        <button style={styles.btnSecondary} onClick={fetchReturns}>Обновить</button>
      </div>

      {loading ? (
        <div style={styles.loading}>Загрузка заявок...</div>
      ) : returns.length === 0 ? (
        <div style={{ ...styles.empty, padding: '32px 20px', border: '1px dashed #cbd5e1', borderRadius: 12, background: '#fff' }}>
          <div style={{ fontSize: 32, marginBottom: 10 }}>↩️</div>
          <div style={{ fontWeight: 700, color: '#1e293b', marginBottom: 8 }}>Заявок пока нет</div>
          <div style={{ color: '#64748b', marginBottom: 16, maxWidth: 440, margin: '0 auto 16px', lineHeight: 1.5 }}>
            Когда покупатель инициирует возврат, карточка появится здесь. Проверьте фильтр статуса или откройте журнал заказов.
          </div>
          <Link to="/employee/orders" style={{ textDecoration: 'none' }}>
            <Button variant="primary">К заказам</Button>
          </Link>
        </div>
      ) : (
        <div style={styles.tableWrapper}>
          <table style={styles.table}>
            <thead>
              <tr>
                <th style={styles.th}>№</th>
                <th style={styles.th}>Товар</th>
                <th style={styles.th}>Покупатель</th>
                <th style={styles.th}>Причина</th>
                <th style={styles.th}>Статус</th>
                <th style={styles.th}>Комментарий</th>
                <th style={styles.th}>Дата</th>
                <th style={styles.th}>Действие</th>
              </tr>
            </thead>
            <tbody>
              {returns.map((r) => (
                <tr key={r.id} style={styles.tr}>
                  <td style={styles.td}>#{r.id}</td>
                  <td style={styles.td}>{r.product_name}</td>
                  <td style={styles.td}>{r.buyer}</td>
                  <td style={styles.td}>{r.reason_display}</td>
                  <td style={styles.td}>
                    <span style={{ ...styles.statusBadge, background: (STATUS_COLORS[r.status] ?? '#64748b') + '22', color: STATUS_COLORS[r.status] ?? '#64748b', borderColor: (STATUS_COLORS[r.status] ?? '#64748b') + '44' }}>
                      {r.status_display}
                    </span>
                  </td>
                  <td style={{ ...styles.td, maxWidth: 200, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                    {r.resolution_note || '—'}
                  </td>
                  <td style={styles.td}>{formatDate(r.created_at)}</td>
                  <td style={styles.td}>
                    {r.status === 'PENDING' ? (
                      <div style={{ display: 'flex', gap: 6 }}>
                        <button
                          style={styles.btnApprove}
                          onClick={() => setPendingAction({ id: r.id, status: 'APPROVED' })}
                        >
                          Одобрить
                        </button>
                        <button
                          style={styles.btnReject}
                          onClick={() => setPendingAction({ id: r.id, status: 'REJECTED' })}
                        >
                          Отклонить
                        </button>
                      </div>
                    ) : (
                      <span style={{ fontSize: 12, color: '#94a3b8' }}>—</span>
                    )}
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
  header: { marginBottom: 4 },
  title: { fontSize: 22, fontWeight: 700, color: '#1e293b', marginBottom: 4 },
  subtitle: { fontSize: 14, color: '#64748b' },
  filters: { display: 'flex', gap: 10, flexWrap: 'wrap' as const, alignItems: 'center' },
  select: { padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#1e293b', background: '#fff', cursor: 'pointer' },
  btnSecondary: { padding: '8px 16px', background: '#f1f5f9', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#475569', cursor: 'pointer', fontWeight: 500 },
  btnApprove: { padding: '5px 10px', background: '#f0fdf4', border: '1px solid #bbf7d0', borderRadius: 6, fontSize: 12, color: '#16a34a', cursor: 'pointer', fontWeight: 600 },
  btnReject: { padding: '5px 10px', background: '#fef2f2', border: '1px solid #fecaca', borderRadius: 6, fontSize: 12, color: '#dc2626', cursor: 'pointer', fontWeight: 600 },
  loading: { padding: 32, textAlign: 'center' as const, color: '#64748b', fontSize: 14 },
  empty: { padding: 32, textAlign: 'center' as const, color: '#94a3b8', fontSize: 14 },
  tableWrapper: { overflowX: 'auto' as const, background: '#fff', borderRadius: 10, border: '1px solid #e2e8f0', boxShadow: '0 1px 3px rgba(0,0,0,0.04)' },
  table: { width: '100%', borderCollapse: 'collapse' as const },
  th: { padding: '10px 14px', textAlign: 'left' as const, fontSize: 12, fontWeight: 700, color: '#64748b', textTransform: 'uppercase' as const, letterSpacing: '0.04em', borderBottom: '1px solid #f1f5f9', background: '#f8fafc', whiteSpace: 'nowrap' as const },
  tr: { borderBottom: '1px solid #f1f5f9' },
  td: { padding: '10px 14px', fontSize: 13, color: '#1e293b', verticalAlign: 'middle' as const },
  statusBadge: { display: 'inline-block', padding: '3px 10px', borderRadius: 20, fontSize: 12, fontWeight: 600, border: '1px solid', whiteSpace: 'nowrap' as const },
};

const modalStyles: Record<string, React.CSSProperties> = {
  overlay: { position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.35)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 },
  box: { background: '#fff', borderRadius: 12, padding: 24, width: 420, maxWidth: '90vw', display: 'flex', flexDirection: 'column', gap: 12, boxShadow: '0 8px 32px rgba(0,0,0,0.15)' },
  label: { fontSize: 12, fontWeight: 600, color: '#64748b', textTransform: 'uppercase' as const, letterSpacing: '0.05em' },
  textarea: { padding: '8px 12px', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#1e293b', resize: 'vertical' as const, fontFamily: 'inherit' },
  actions: { display: 'flex', justifyContent: 'flex-end', gap: 10 },
  btnCancel: { padding: '8px 16px', background: '#f1f5f9', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, color: '#475569', cursor: 'pointer' },
  btnApprove: { padding: '8px 16px', background: '#22c55e', border: 'none', borderRadius: 7, fontSize: 13, color: '#fff', cursor: 'pointer', fontWeight: 600 },
  btnReject: { padding: '8px 16px', background: '#ef4444', border: 'none', borderRadius: 7, fontSize: 13, color: '#fff', cursor: 'pointer', fontWeight: 600 },
};
