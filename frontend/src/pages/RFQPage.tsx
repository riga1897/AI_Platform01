import { useState, useEffect, useCallback } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import api from '../api/client';
import toast from 'react-hot-toast';
import { SupplierChain, type SupplierChainNode } from '../components/network/NodeBadge';
import { useAuth } from '../auth/AuthContext';
import { ZonePageHero } from '../components/ZonePageHero';
import { Button } from '../components/ui/Button';

interface RFQItem {
  id: number;
  product: number;
  product_name: string;
  quantity: number;
  unit_price: string | null;
  note: string;
  line_total: string;
}

interface RFQ {
  id: number;
  supplier_node: number;
  supplier_node_name: string;
  supplier_node_chain?: SupplierChainNode[];
  buyer_org: number | null;
  buyer_org_name: string | null;
  buyer_user: number | null;
  status: 'DRAFT' | 'SUBMITTED' | 'ACCEPTED' | 'REJECTED' | 'CANCELLED';
  status_display: string;
  note: string;
  supplier_note?: string;
  recommended_supplier?: {
    id: number;
    name: string;
    explanation: string;
  } | null;
  deadline: string | null;
  created_at: string;
  updated_at: string;
  items: RFQItem[];
}

const STATUS_STYLES: Record<string, React.CSSProperties> = {
  DRAFT: { color: '#6366f1', background: '#eef2ff', border: '1px solid #c7d2fe' },
  SUBMITTED: { color: '#d97706', background: '#fffbeb', border: '1px solid #fde68a' },
  ACCEPTED: { color: '#16a34a', background: '#f0fdf4', border: '1px solid #bbf7d0' },
  REJECTED: { color: '#dc2626', background: '#fef2f2', border: '1px solid #fecaca' },
  CANCELLED: { color: '#94a3b8', background: '#f8fafc', border: '1px solid #e2e8f0' },
};

type Tab = 'my' | 'incoming';

export default function RFQPage() {
  const navigate = useNavigate();
  const { user } = useAuth();
  const isEmployee = user?.account_type === 'EMPLOYEE' || user?.account_type === 'ADMIN' || user?.is_staff;
  const isB2B = user?.account_type === 'B2B';

  const defaultTab: Tab = isEmployee ? 'incoming' : 'my';
  const [tab, setTab] = useState<Tab>(defaultTab);

  const goToNetwork = (id: number) => navigate(`/network?node=${id}`);
  const [rfqs, setRfqs] = useState<RFQ[]>([]);
  const [loading, setLoading] = useState(true);
  const [expanded, setExpanded] = useState<number | null>(null);
  const [actionLoading, setActionLoading] = useState<Record<number, boolean>>({});
  const [rejectDialogId, setRejectDialogId] = useState<number | null>(null);
  const [rejectNote, setRejectNote] = useState('');
  const [onboardingPrompt, setOnboardingPrompt] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const res = await api.get('/api/v1/rfq/');
      setRfqs(Array.isArray(res.data) ? res.data : (res.data?.results ?? []));
      setOnboardingPrompt(null);
    } catch (err) {
      const errAny = err as { response?: { status?: number; data?: { code?: string; next_steps?: string } } };
      const httpStatus = errAny?.response?.status;
      if (httpStatus === 403) {
        const responseData = errAny?.response?.data;
        if (responseData?.code === 'no_organization' && responseData?.next_steps) {
          setOnboardingPrompt(responseData.next_steps);
        } else {
          toast.error('Нет доступа к заявкам');
        }
      } else {
        toast.error('Ошибка загрузки заявок');
      }
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const handleAccept = async (id: number) => {
    setActionLoading(prev => ({ ...prev, [id]: true }));
    try {
      const res = await api.post(`/api/v1/rfq/${id}/accept/`);
      setRfqs(prev => prev.map(r => r.id === id ? res.data : r));
      toast.success('Заявка принята');
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Ошибка при принятии заявки');
    } finally {
      setActionLoading(prev => ({ ...prev, [id]: false }));
    }
  };

  const openRejectDialog = (id: number) => {
    setRejectDialogId(id);
    setRejectNote('');
  };

  const submitReject = async () => {
    if (rejectDialogId === null) return;
    const id = rejectDialogId;
    setActionLoading(prev => ({ ...prev, [id]: true }));
    try {
      const res = await api.post(`/api/v1/rfq/${id}/set-status/`, {
        status: 'REJECTED',
        supplier_note: rejectNote.trim() || undefined,
      });
      setRfqs(prev => prev.map(r => r.id === id ? res.data : r));
      toast.success('Заявка отклонена');
      setRejectDialogId(null);
      setRejectNote('');
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Ошибка при отклонении заявки');
    } finally {
      setActionLoading(prev => ({ ...prev, [id]: false }));
    }
  };

  const handleSetStatus = async (id: number, newStatus: 'SUBMITTED' | 'CANCELLED') => {
    setActionLoading(prev => ({ ...prev, [id]: true }));
    try {
      const res = await api.post(`/api/v1/rfq/${id}/set-status/`, { status: newStatus });
      setRfqs(prev => prev.map(r => r.id === id ? res.data : r));
      toast.success(newStatus === 'SUBMITTED' ? 'Заявка отправлена поставщику' : 'Заявка отменена');
    } catch (err) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      toast.error(detail || 'Ошибка изменения статуса');
    } finally {
      setActionLoading(prev => ({ ...prev, [id]: false }));
    }
  };

  const myRfqs = rfqs;
  const incomingRfqs = rfqs.filter(r => r.status === 'SUBMITTED');
  const processedBySupplier = rfqs.filter(r =>
    r.status === 'ACCEPTED' || r.status === 'REJECTED' || r.status === 'CANCELLED'
  );

  const totalPending = incomingRfqs.length;
  const totalMy = myRfqs.length;

  if (!loading && onboardingPrompt) {
    return (
      <div style={styles.onboardingBox}>
        <div style={{ fontSize: 48, marginBottom: 16 }}>📋</div>
        <div style={{ fontWeight: 700, color: '#1e293b', fontSize: 18, marginBottom: 8 }}>
          Организация не привязана
        </div>
        <div style={{ fontSize: 14, color: '#475569', marginBottom: 20, maxWidth: 400, lineHeight: 1.6 }}>
          {onboardingPrompt}
        </div>
        <div style={styles.onboardingHint}>
          <span style={{ fontSize: 13, color: '#0369a1' }}>
            После привязки к организации обновите страницу — заявки станут доступны.
          </span>
        </div>
      </div>
    );
  }

  return (
    <div style={styles.root}>
      <ZonePageHero
        zone="b2b"
        eyebrow="Закупки"
        title="Заявки на коммерческое предложение (RFQ)"
        subtitle={
          isEmployee && isB2B
            ? `Входящих: ${totalPending} · всего в работе: ${totalMy}. Обрабатывайте запросы или создавайте свои из каталога.`
            : isEmployee
              ? `Входящих заявок: ${totalPending}. Согласуйте условия с покупателями в одном окне.`
              : `Всего заявок: ${totalMy}. Запросите цену у поставщика прямо из карточки товара в каталоге.`
        }
      >
        <Link to="/supplier-catalog" style={{ textDecoration: 'none' }}>
          <Button variant="primary">Каталог поставщиков</Button>
        </Link>
        <Link to="/b2b" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">Дашборд B2B</Button>
        </Link>
      </ZonePageHero>
      <div style={styles.header}>
        <div>
          <h1 style={styles.title}>Заявки на закупку (RFQ)</h1>
          <p style={styles.subtitle}>
            {isEmployee && isB2B
              ? `Входящих: ${totalPending} · Всего: ${totalMy}`
              : isEmployee
                ? `Входящих: ${totalPending} ожидают обработки`
                : `Всего заявок: ${totalMy}`}
          </p>
        </div>
        <Link to="/supplier-catalog" style={styles.catalogLink}>
          📦 В каталог
        </Link>
      </div>

      {(isEmployee && isB2B) && (
        <div style={styles.tabs}>
          <button
            style={{ ...styles.tab, ...(tab === 'incoming' ? styles.tabActive : {}) }}
            onClick={() => setTab('incoming')}
          >
            📥 Входящие заявки
            {totalPending > 0 && <span style={styles.badge}>{totalPending}</span>}
          </button>
          <button
            style={{ ...styles.tab, ...(tab === 'my' ? styles.tabActive : {}) }}
            onClick={() => setTab('my')}
          >
            📋 Мои заявки
          </button>
        </div>
      )}

      {isEmployee && !isB2B && (
        <div style={styles.tabsSimple}>
          <span style={styles.tabsSimpleTitle}>📥 Входящие заявки</span>
          {totalPending > 0 && <span style={styles.badge}>{totalPending} ожидают</span>}
        </div>
      )}

      {!isEmployee && (
        <div style={styles.tabsSimple}>
          <span style={styles.tabsSimpleTitle}>📋 Мои заявки</span>
        </div>
      )}

      {loading ? (
        <div style={styles.empty}>Загрузка заявок...</div>
      ) : (
        <>
          {(tab === 'incoming' && isEmployee) && (
            <IncomingRFQsView
              incoming={incomingRfqs}
              processed={processedBySupplier}
              expanded={expanded}
              onToggle={id => setExpanded(expanded === id ? null : id)}
              onAccept={handleAccept}
              onOpenReject={openRejectDialog}
              onNodeClick={goToNetwork}
              actionLoading={actionLoading}
            />
          )}
          {(tab === 'my' || !isEmployee) && (
            <MyRFQsView
              rfqs={myRfqs}
              expanded={expanded}
              onToggle={id => setExpanded(expanded === id ? null : id)}
              onSetStatus={handleSetStatus}
              onNodeClick={goToNetwork}
              actionLoading={actionLoading}
            />
          )}
        </>
      )}

      {rejectDialogId !== null && (
        <RejectDialog
          loading={actionLoading[rejectDialogId] ?? false}
          note={rejectNote}
          onNoteChange={setRejectNote}
          onConfirm={submitReject}
          onCancel={() => { setRejectDialogId(null); setRejectNote(''); }}
        />
      )}
    </div>
  );
}

function IncomingRFQsView({
  incoming,
  processed,
  expanded,
  onToggle,
  onAccept,
  onOpenReject,
  onNodeClick,
  actionLoading,
}: {
  incoming: RFQ[];
  processed: RFQ[];
  expanded: number | null;
  onToggle: (id: number) => void;
  onAccept: (id: number) => void;
  onOpenReject: (id: number) => void;
  onNodeClick: (id: number) => void;
  actionLoading: Record<number, boolean>;
}) {
  if (incoming.length === 0 && processed.length === 0) {
    return (
      <div style={styles.emptyBox}>
        <div style={{ fontSize: 40, marginBottom: 12 }}>📭</div>
        <div style={{ fontWeight: 600, color: '#334155', marginBottom: 6 }}>Входящих заявок нет</div>
        <div style={{ fontSize: 13, color: '#64748b' }}>
          Здесь появятся заявки от покупателей, когда они их отправят
        </div>
      </div>
    );
  }

  return (
    <>
      {incoming.length > 0 && (
        <div style={styles.section}>
          <div style={styles.sectionTitle}>Ожидают вашего решения</div>
          {incoming.map(rfq => (
            <SupplierRFQCard
              key={rfq.id}
              rfq={rfq}
              expanded={expanded === rfq.id}
              onToggle={() => onToggle(rfq.id)}
              onAccept={() => onAccept(rfq.id)}
              onReject={() => onOpenReject(rfq.id)}
              onNodeClick={onNodeClick}
              actionLoading={actionLoading[rfq.id] ?? false}
            />
          ))}
        </div>
      )}
      {processed.length > 0 && (
        <div style={styles.section}>
          <div style={styles.sectionTitle}>Обработанные</div>
          {processed.map(rfq => (
            <RFQCard
              key={rfq.id}
              rfq={rfq}
              expanded={expanded === rfq.id}
              onToggle={() => onToggle(rfq.id)}
              onNodeClick={onNodeClick}
            />
          ))}
        </div>
      )}
    </>
  );
}

function MyRFQsView({
  rfqs,
  expanded,
  onToggle,
  onSetStatus,
  onNodeClick,
  actionLoading,
}: {
  rfqs: RFQ[];
  expanded: number | null;
  onToggle: (id: number) => void;
  onSetStatus: (id: number, status: 'SUBMITTED' | 'CANCELLED') => void;
  onNodeClick: (id: number) => void;
  actionLoading: Record<number, boolean>;
}) {
  if (rfqs.length === 0) {
    return (
      <div style={styles.emptyBox}>
        <div style={{ fontSize: 40, marginBottom: 12 }}>📋</div>
        <div style={{ fontWeight: 600, color: '#334155', marginBottom: 6 }}>Нет заявок</div>
        <div style={{ fontSize: 13, color: '#64748b' }}>
          Перейдите в каталог поставщиков и создайте первую заявку на закупку
        </div>
        <Link to="/supplier-catalog" style={{ ...styles.catalogLink, marginTop: 16, display: 'inline-block' }}>
          📦 Открыть каталог
        </Link>
      </div>
    );
  }

  const drafts = rfqs.filter(r => r.status === 'DRAFT');
  const submitted = rfqs.filter(r => r.status === 'SUBMITTED');
  const done = rfqs.filter(r => r.status !== 'DRAFT' && r.status !== 'SUBMITTED');

  return (
    <>
      {drafts.length > 0 && (
        <div style={styles.section}>
          <div style={styles.sectionTitle}>Черновики — готовы к отправке</div>
          {drafts.map(rfq => (
            <BuyerRFQCard
              key={rfq.id}
              rfq={rfq}
              expanded={expanded === rfq.id}
              onToggle={() => onToggle(rfq.id)}
              onSetStatus={onSetStatus}
              onNodeClick={onNodeClick}
              actionLoading={actionLoading[rfq.id] ?? false}
            />
          ))}
        </div>
      )}
      {submitted.length > 0 && (
        <div style={styles.section}>
          <div style={styles.sectionTitle}>Ожидают ответа поставщика</div>
          {submitted.map(rfq => (
            <BuyerRFQCard
              key={rfq.id}
              rfq={rfq}
              expanded={expanded === rfq.id}
              onToggle={() => onToggle(rfq.id)}
              onSetStatus={onSetStatus}
              onNodeClick={onNodeClick}
              actionLoading={actionLoading[rfq.id] ?? false}
            />
          ))}
        </div>
      )}
      {done.length > 0 && (
        <div style={styles.section}>
          <div style={styles.sectionTitle}>Завершённые</div>
          {done.map(rfq => (
            <RFQCard
              key={rfq.id}
              rfq={rfq}
              expanded={expanded === rfq.id}
              onToggle={() => onToggle(rfq.id)}
              onNodeClick={onNodeClick}
            />
          ))}
        </div>
      )}
    </>
  );
}

function SupplierRFQCard({
  rfq,
  expanded,
  onToggle,
  onAccept,
  onReject,
  onNodeClick,
  actionLoading,
}: {
  rfq: RFQ;
  expanded: boolean;
  onToggle: () => void;
  onAccept: () => void;
  onReject: () => void;
  onNodeClick: (id: number) => void;
  actionLoading: boolean;
}) {
  return (
    <div style={{ ...cardStyles.root, borderLeft: '4px solid #d97706' }}>
      <RFQCardHeader rfq={rfq} expanded={expanded} onToggle={onToggle} onNodeClick={onNodeClick} />
      {expanded && (
        <div style={cardStyles.detail}>
          <RFQItemsTable items={rfq.items} />
          {rfq.note && (
            <div style={cardStyles.notes}>
              <span style={cardStyles.notesLabel}>Комментарий покупателя:</span> {rfq.note}
            </div>
          )}
          {rfq.buyer_org_name && (
            <div style={{ fontSize: 12, color: '#6366f1', marginBottom: 10 }}>
              🏢 Организация: <strong>{rfq.buyer_org_name}</strong>
            </div>
          )}
          {rfq.recommended_supplier && (
            <div style={{ fontSize: 12, color: '#0369a1', background: '#f0f9ff', borderRadius: 6, padding: '6px 12px', border: '1px solid #bae6fd', marginBottom: 12 }}>
              🎯 Рекомендован: <strong>{rfq.recommended_supplier.name}</strong> — {rfq.recommended_supplier.explanation}
            </div>
          )}
          <div style={cardStyles.actions}>
            <button onClick={onAccept} disabled={actionLoading} style={cardStyles.acceptBtn}>
              {actionLoading ? '...' : '✓ Принять'}
            </button>
            <button onClick={onReject} disabled={actionLoading} style={cardStyles.rejectBtn}>
              {actionLoading ? '...' : '✕ Отклонить с комментарием'}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

function BuyerRFQCard({
  rfq,
  expanded,
  onToggle,
  onSetStatus,
  onNodeClick,
  actionLoading,
}: {
  rfq: RFQ;
  expanded: boolean;
  onToggle: () => void;
  onSetStatus: (id: number, status: 'SUBMITTED' | 'CANCELLED') => void;
  onNodeClick: (id: number) => void;
  actionLoading: boolean;
}) {
  const borderColor = rfq.status === 'DRAFT' ? '#6366f1' : '#d97706';
  return (
    <div style={{ ...cardStyles.root, borderLeft: `4px solid ${borderColor}` }}>
      <RFQCardHeader rfq={rfq} expanded={expanded} onToggle={onToggle} onNodeClick={onNodeClick} />
      {expanded && (
        <div style={cardStyles.detail}>
          <RFQItemsTable items={rfq.items} />
          {rfq.note && (
            <div style={cardStyles.notes}>
              <span style={cardStyles.notesLabel}>Комментарий:</span> {rfq.note}
            </div>
          )}
          {rfq.supplier_note && (
            <div style={{ ...cardStyles.notes, background: '#f0fdf4', borderRadius: 6, padding: '8px 12px', border: '1px solid #bbf7d0' }}>
              <span style={{ ...cardStyles.notesLabel, color: '#16a34a' }}>Ответ поставщика:</span> {rfq.supplier_note}
            </div>
          )}
          {rfq.recommended_supplier && (
            <div style={{ fontSize: 12, color: '#0369a1', background: '#f0f9ff', borderRadius: 6, padding: '6px 12px', border: '1px solid #bae6fd', marginBottom: 12 }}>
              🎯 Рекомендован: <strong>{rfq.recommended_supplier.name}</strong> — {rfq.recommended_supplier.explanation}
            </div>
          )}
          <div style={cardStyles.actions}>
            {rfq.status === 'DRAFT' && (
              <button
                onClick={() => onSetStatus(rfq.id, 'SUBMITTED')}
                disabled={actionLoading}
                style={cardStyles.submitBtn}
              >
                {actionLoading ? '...' : '📤 Отправить поставщику'}
              </button>
            )}
            {(rfq.status === 'DRAFT' || rfq.status === 'SUBMITTED') && (
              <button
                onClick={() => onSetStatus(rfq.id, 'CANCELLED')}
                disabled={actionLoading}
                style={cardStyles.cancelActionBtn}
              >
                {actionLoading ? '...' : 'Отменить заявку'}
              </button>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function RFQCard({
  rfq,
  expanded,
  onToggle,
  onNodeClick,
}: {
  rfq: RFQ;
  expanded: boolean;
  onToggle: () => void;
  onNodeClick: (id: number) => void;
}) {
  return (
    <div style={cardStyles.root}>
      <RFQCardHeader rfq={rfq} expanded={expanded} onToggle={onToggle} onNodeClick={onNodeClick} />
      {expanded && (
        <div style={cardStyles.detail}>
          <RFQItemsTable items={rfq.items} />
          {rfq.note && (
            <div style={cardStyles.notes}>
              <span style={cardStyles.notesLabel}>Комментарий:</span> {rfq.note}
            </div>
          )}
          {rfq.supplier_note && (
            <div style={{ ...cardStyles.notes, background: '#f0fdf4', borderRadius: 6, padding: '8px 12px', border: '1px solid #bbf7d0' }}>
              <span style={{ ...cardStyles.notesLabel, color: '#16a34a' }}>Ответ поставщика:</span> {rfq.supplier_note}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

function RFQCardHeader({
  rfq,
  expanded,
  onToggle,
  onNodeClick,
}: {
  rfq: RFQ;
  expanded: boolean;
  onToggle: () => void;
  onNodeClick: (id: number) => void;
}) {
  const createdDate = new Date(rfq.created_at).toLocaleDateString('ru-RU', {
    day: '2-digit', month: 'short', year: 'numeric',
  });

  return (
    <div style={cardStyles.row} onClick={onToggle}>
      <div style={cardStyles.left}>
        <div style={cardStyles.rfqId}>RFQ #{rfq.id}</div>
        <div style={{ display: 'flex', flexDirection: 'column', gap: 2 }}>
          <div style={cardStyles.supplier}>{rfq.supplier_node_name}</div>
          {rfq.supplier_node_chain && rfq.supplier_node_chain.length > 0 && (
            <div onClick={(e) => e.stopPropagation()}>
              <SupplierChain
                chain={rfq.supplier_node_chain}
                current={{ name: rfq.supplier_node_name }}
                onNodeClick={onNodeClick}
                compact
              />
            </div>
          )}
        </div>
        {rfq.buyer_org_name && <div style={cardStyles.org}>{rfq.buyer_org_name}</div>}
        <div style={cardStyles.date}>{createdDate}</div>
      </div>
      <div style={cardStyles.right}>
        <span style={{ ...cardStyles.statusBadge, ...STATUS_STYLES[rfq.status] }}>
          {rfq.status_display}
        </span>
        <span style={cardStyles.itemsCount}>{rfq.items.length} позиц.</span>
        <span style={cardStyles.chevron}>{expanded ? '▲' : '▼'}</span>
      </div>
    </div>
  );
}

function RFQItemsTable({ items }: { items: RFQItem[] }) {
  if (items.length === 0) return null;
  return (
    <table style={cardStyles.table}>
      <thead>
        <tr>
          <th style={cardStyles.th}>Товар</th>
          <th style={cardStyles.th}>Кол-во</th>
          <th style={cardStyles.th}>Цена, ₽</th>
          <th style={cardStyles.th}>Примечание</th>
        </tr>
      </thead>
      <tbody>
        {items.map(item => (
          <tr key={item.id}>
            <td style={cardStyles.td}>{item.product_name}</td>
            <td style={cardStyles.td}>{item.quantity}</td>
            <td style={cardStyles.td}>
              {item.unit_price ? parseFloat(item.unit_price).toLocaleString('ru-RU') : '—'}
            </td>
            <td style={cardStyles.td}>{item.note || '—'}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

function RejectDialog({
  loading,
  note,
  onNoteChange,
  onConfirm,
  onCancel,
}: {
  loading: boolean;
  note: string;
  onNoteChange: (v: string) => void;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  return (
    <div style={dialogStyles.overlay} onClick={onCancel}>
      <div style={dialogStyles.box} onClick={e => e.stopPropagation()}>
        <h3 style={dialogStyles.title}>Отклонить заявку</h3>
        <p style={dialogStyles.hint}>
          Укажите причину отклонения — покупатель её увидит. Поле необязательное.
        </p>
        <textarea
          value={note}
          onChange={e => onNoteChange(e.target.value)}
          placeholder="Например: нет в наличии, неподходящий объём, изменилась цена..."
          rows={4}
          style={dialogStyles.textarea}
          autoFocus
        />
        <div style={dialogStyles.footer}>
          <button onClick={onCancel} disabled={loading} style={dialogStyles.cancelBtn}>
            Назад
          </button>
          <button onClick={onConfirm} disabled={loading} style={dialogStyles.confirmBtn}>
            {loading ? 'Отклонение...' : '✕ Подтвердить отклонение'}
          </button>
        </div>
      </div>
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  root: { maxWidth: 900, margin: '0 auto' },
  header: { display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 20 },
  title: { fontSize: 22, fontWeight: 700, color: '#1e293b', margin: 0 },
  subtitle: { fontSize: 13, color: '#64748b', marginTop: 4 },
  catalogLink: { padding: '8px 16px', background: '#eff6ff', color: '#2563eb', border: '1px solid #bfdbfe', borderRadius: 8, fontSize: 13, textDecoration: 'none', fontWeight: 600 },
  empty: { textAlign: 'center', color: '#94a3b8', padding: '60px 0' },
  emptyBox: { textAlign: 'center', padding: '60px 20px', background: '#fff', borderRadius: 12, border: '1px solid #e2e8f0' },
  section: { marginBottom: 28 },
  sectionTitle: { fontSize: 12, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '0.07em', marginBottom: 10 },
  tabs: { display: 'flex', gap: 4, marginBottom: 20, background: '#f1f5f9', borderRadius: 10, padding: 4 },
  tab: { flex: 1, padding: '9px 16px', background: 'transparent', border: 'none', borderRadius: 8, fontSize: 14, fontWeight: 600, color: '#64748b', cursor: 'pointer', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 8 },
  tabActive: { background: '#fff', color: '#1e293b', boxShadow: '0 1px 4px rgba(0,0,0,0.08)' },
  tabsSimple: { display: 'flex', alignItems: 'center', gap: 10, marginBottom: 16 },
  tabsSimpleTitle: { fontSize: 16, fontWeight: 700, color: '#1e293b' },
  badge: { display: 'inline-flex', alignItems: 'center', justifyContent: 'center', background: '#d97706', color: '#fff', fontSize: 11, fontWeight: 700, borderRadius: 10, padding: '2px 7px', minWidth: 20 },
  onboardingBox: { textAlign: 'center', padding: '60px 24px', background: '#f0f9ff', borderRadius: 12, border: '1px solid #bae6fd', maxWidth: 500, margin: '60px auto' },
  onboardingHint: { background: '#e0f2fe', borderRadius: 8, padding: '12px 16px', display: 'inline-block', border: '1px solid #7dd3fc' },
};

const cardStyles: Record<string, React.CSSProperties> = {
  root: { background: '#fff', borderRadius: 10, border: '1px solid #e2e8f0', marginBottom: 8, overflow: 'hidden' },
  row: { display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '14px 18px', cursor: 'pointer' },
  left: { display: 'flex', alignItems: 'center', gap: 16, flexWrap: 'wrap' },
  rfqId: { fontSize: 13, fontWeight: 700, color: '#475569', minWidth: 60 },
  supplier: { fontSize: 14, fontWeight: 600, color: '#1e293b' },
  org: { fontSize: 12, color: '#6366f1', background: '#eef2ff', borderRadius: 4, padding: '1px 7px' },
  date: { fontSize: 12, color: '#94a3b8' },
  right: { display: 'flex', alignItems: 'center', gap: 12, flexShrink: 0 },
  statusBadge: { fontSize: 12, fontWeight: 600, borderRadius: 6, padding: '3px 10px', whiteSpace: 'nowrap' },
  itemsCount: { fontSize: 12, color: '#94a3b8', whiteSpace: 'nowrap' },
  chevron: { fontSize: 11, color: '#94a3b8' },
  detail: { borderTop: '1px solid #f1f5f9', padding: '16px 18px', background: '#fafafa' },
  notes: { fontSize: 13, color: '#475569', marginBottom: 12 },
  notesLabel: { fontWeight: 600 },
  table: { width: '100%', borderCollapse: 'collapse', fontSize: 13, marginBottom: 14 },
  th: { textAlign: 'left', padding: '6px 10px', background: '#f1f5f9', color: '#475569', fontWeight: 600, fontSize: 12 },
  td: { padding: '7px 10px', borderBottom: '1px solid #f1f5f9', color: '#334155' },
  actions: { display: 'flex', gap: 10, flexWrap: 'wrap' },
  acceptBtn: { padding: '8px 20px', background: '#16a34a', color: '#fff', border: 'none', borderRadius: 7, fontSize: 13, cursor: 'pointer', fontWeight: 600 },
  rejectBtn: { padding: '8px 20px', background: '#fff', color: '#dc2626', border: '2px solid #fecaca', borderRadius: 7, fontSize: 13, cursor: 'pointer', fontWeight: 600 },
  submitBtn: { padding: '8px 20px', background: '#2563eb', color: '#fff', border: 'none', borderRadius: 7, fontSize: 13, cursor: 'pointer', fontWeight: 600 },
  cancelActionBtn: { padding: '8px 20px', background: '#f8fafc', color: '#94a3b8', border: '1px solid #e2e8f0', borderRadius: 7, fontSize: 13, cursor: 'pointer' },
};

const dialogStyles: Record<string, React.CSSProperties> = {
  overlay: { position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.4)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 },
  box: { background: '#fff', borderRadius: 14, padding: 28, width: '100%', maxWidth: 480, boxShadow: '0 20px 60px rgba(0,0,0,0.15)' },
  title: { fontSize: 18, fontWeight: 700, color: '#1e293b', margin: '0 0 8px' },
  hint: { fontSize: 13, color: '#64748b', margin: '0 0 16px' },
  textarea: { width: '100%', padding: '10px 12px', border: '1.5px solid #e2e8f0', borderRadius: 8, fontSize: 14, resize: 'vertical', boxSizing: 'border-box', outline: 'none', fontFamily: 'inherit', lineHeight: 1.5 },
  footer: { display: 'flex', justifyContent: 'flex-end', gap: 10, marginTop: 16 },
  cancelBtn: { padding: '9px 20px', background: '#f1f5f9', color: '#475569', border: '1px solid #e2e8f0', borderRadius: 8, cursor: 'pointer', fontSize: 14 },
  confirmBtn: { padding: '9px 20px', background: '#dc2626', color: '#fff', border: 'none', borderRadius: 8, cursor: 'pointer', fontSize: 14, fontWeight: 600 },
};
