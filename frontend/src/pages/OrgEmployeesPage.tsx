import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import api from '../api/client';
import toast from 'react-hot-toast';
import { Card } from '../components/ui/Card';
import { ZonePageHero } from '../components/ZonePageHero';
import { Button } from '../components/ui/Button';

interface Organization {
  id: number;
  name: string;
  inn: string;
  is_active?: boolean;
}

interface ActiveMember {
  id: number;
  username: string;
  email: string;
  first_name: string;
  last_name: string;
  account_type: string;
  account_type_display: string;
  two_factor_enabled: boolean;
  joined: string;
  status: 'active';
}

interface PendingInvite {
  id: number;
  email: string;
  invited_at: string;
  status: 'pending';
}

interface OrgB2BMembersResponse {
  organization: Organization;
  members_count: number;
  pending_count: number;
  members: ActiveMember[];
  pending_invites: PendingInvite[];
}

interface OrgStats {
  organization: Organization;
  members_count: number;
  stats: {
    total_interactions: number;
    total_tokens_input: number;
    total_tokens_output: number;
    avg_latency_ms: number;
    total_cost_usd: string;
  };
  top_users: {
    user__username: string;
    user__email: string;
    interactions: number;
    tokens_in: number;
    tokens_out: number;
  }[];
}

type OrgListResponse = Organization[] | { results: Organization[]; count?: number };

export default function OrgEmployeesPage() {
  const [orgs, setOrgs] = useState<Organization[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState<number | null>(null);
  const [data, setData] = useState<OrgB2BMembersResponse | null>(null);
  const [stats, setStats] = useState<OrgStats | null>(null);
  const [loadingOrgs, setLoadingOrgs] = useState(true);
  const [loadingMembers, setLoadingMembers] = useState(false);
  const [loadingStats, setLoadingStats] = useState(false);
  const [inviteEmail, setInviteEmail] = useState('');
  const [inviting, setInviting] = useState(false);
  const [showInviteForm, setShowInviteForm] = useState(false);
  const [activeTab, setActiveTab] = useState<'members' | 'stats'>('members');
  const [removingId, setRemovingId] = useState<number | string | null>(null);

  useEffect(() => {
    api.get<OrgListResponse>('/api/v1/organizations/')
      .then(r => {
        const list = Array.isArray(r.data) ? r.data : (r.data as { results: Organization[] }).results ?? [];
        setOrgs(list);
        if (list.length === 1) setSelectedOrgId(list[0].id);
      })
      .catch(() => toast.error('Не удалось загрузить организации'))
      .finally(() => setLoadingOrgs(false));
  }, []);

  const fetchMembers = (orgId: number) => {
    setLoadingMembers(true);
    setData(null);
    api.get<OrgB2BMembersResponse>(`/api/v1/b2b/organizations/${orgId}/members/`)
      .then(r => setData(r.data))
      .catch(() => {
        api.get<{ organization: Organization; members_count: number; members: ActiveMember[] }>(
          `/api/v1/organizations/${orgId}/members/`
        )
          .then(r2 => {
            setData({
              organization: r2.data.organization,
              members_count: r2.data.members_count,
              pending_count: 0,
              members: r2.data.members.map(m => ({ ...m, status: 'active' as const })),
              pending_invites: [],
            });
          })
          .catch(() => toast.error('Не удалось загрузить сотрудников'));
      })
      .finally(() => setLoadingMembers(false));
  };

  useEffect(() => {
    if (!selectedOrgId) return;
    setStats(null);
    setActiveTab('members');
    fetchMembers(selectedOrgId);
  }, [selectedOrgId]);

  useEffect(() => {
    if (activeTab === 'stats' && selectedOrgId && !stats && !loadingStats) {
      setLoadingStats(true);
      api.get<OrgStats>(`/api/v1/b2b/organizations/${selectedOrgId}/stats/`)
        .then(r => setStats(r.data))
        .catch(() => toast.error('Не удалось загрузить статистику'))
        .finally(() => setLoadingStats(false));
    }
  }, [activeTab, selectedOrgId]);

  const handleInvite = async () => {
    if (!selectedOrgId || !inviteEmail.trim()) return;
    setInviting(true);
    try {
      const r = await api.post<{ detail: string; email: string; accepted: boolean; member_added: boolean }>(
        `/api/v1/b2b/organizations/${selectedOrgId}/invite/`,
        { email: inviteEmail.trim() }
      );
      toast.success(r.data.detail);
      setInviteEmail('');
      setShowInviteForm(false);
      fetchMembers(selectedOrgId);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { email?: string[]; detail?: string } } };
      const msg =
        axiosErr?.response?.data?.email?.[0] ||
        axiosErr?.response?.data?.detail ||
        'Ошибка при отправке приглашения';
      toast.error(msg);
    } finally {
      setInviting(false);
    }
  };

  const handleRemoveMember = async (member: ActiveMember) => {
    if (!selectedOrgId) return;
    if (!window.confirm(`Удалить сотрудника ${member.email} из организации? Его аккаунт будет переведён в статус покупателя.`)) return;
    setRemovingId(member.id);
    try {
      const r = await api.delete<{ detail: string }>(
        `/api/v1/b2b/organizations/${selectedOrgId}/members/${member.id}/`
      );
      toast.success(r.data.detail);
      fetchMembers(selectedOrgId);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      toast.error(axiosErr?.response?.data?.detail || 'Ошибка при удалении сотрудника');
    } finally {
      setRemovingId(null);
    }
  };

  const handleCancelInvite = async (invite: PendingInvite) => {
    if (!selectedOrgId) return;
    if (!window.confirm(`Отменить приглашение для ${invite.email}?`)) return;
    setRemovingId(`invite-${invite.id}`);
    try {
      const r = await api.delete<{ detail: string }>(
        `/api/v1/b2b/organizations/${selectedOrgId}/invites/${invite.id}/`
      );
      toast.success(r.data.detail);
      fetchMembers(selectedOrgId);
    } catch (err: unknown) {
      const axiosErr = err as { response?: { data?: { detail?: string } } };
      toast.error(axiosErr?.response?.data?.detail || 'Ошибка при отмене приглашения');
    } finally {
      setRemovingId(null);
    }
  };

  const displayName = (m: ActiveMember) =>
    [m.first_name, m.last_name].filter(Boolean).join(' ') || m.username;

  const initials = (m: ActiveMember) => displayName(m).slice(0, 2).toUpperCase();

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 24 }}>
      <ZonePageHero
        zone="b2b"
        eyebrow="Корпоративный доступ"
        title="Сотрудники и приглашения"
        subtitle="Назначайте роли, приглашайте коллег по email и отслеживайте использование AI-ассистента в рамках организации."
      >
        <Link to="/b2b" style={{ textDecoration: 'none' }}>
          <Button variant="secondary">B2B-кабинет</Button>
        </Link>
        <Link to="/supplier-catalog" style={{ textDecoration: 'none' }}>
          <Button variant="ghost">Каталог поставщиков</Button>
        </Link>
        {selectedOrgId && (
          <button type="button" onClick={() => setShowInviteForm((v) => !v)} style={styles.inviteBtn}>
            + Пригласить сотрудника
          </button>
        )}
      </ZonePageHero>

      {showInviteForm && selectedOrgId && (
        <Card title="Пригласить сотрудника по email">
          <div style={{ display: 'flex', gap: 10, alignItems: 'center', flexWrap: 'wrap' }}>
            <input
              type="email"
              value={inviteEmail}
              onChange={e => setInviteEmail(e.target.value)}
              placeholder="email@company.ru"
              style={styles.emailInput}
              onKeyDown={e => { if (e.key === 'Enter') handleInvite(); }}
              autoFocus
            />
            <button
              onClick={handleInvite}
              disabled={inviting || !inviteEmail.trim()}
              style={{ ...styles.inviteBtn, opacity: inviting || !inviteEmail.trim() ? 0.6 : 1 }}
            >
              {inviting ? 'Отправка...' : 'Пригласить'}
            </button>
            <button onClick={() => { setShowInviteForm(false); setInviteEmail(''); }} style={styles.cancelBtn}>
              Отмена
            </button>
          </div>
          <p style={{ fontSize: 12, color: '#64748b', marginTop: 8 }}>
            Если пользователь уже зарегистрирован — он сразу получит корпоративный доступ. Иначе — создастся ожидающее приглашение.
          </p>
        </Card>
      )}

      {loadingOrgs ? (
        <div style={styles.empty}>Загрузка организаций...</div>
      ) : orgs.length === 0 ? (
        <div style={styles.empty}>Нет доступных организаций</div>
      ) : (
        <>
          {orgs.length > 1 && (
            <Card title="Выберите организацию">
              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                {orgs.map(org => (
                  <button
                    key={org.id}
                    onClick={() => setSelectedOrgId(org.id)}
                    style={{ ...styles.orgBtn, ...(selectedOrgId === org.id ? styles.orgBtnActive : {}) }}
                  >
                    <span style={{ fontWeight: 700 }}>{org.name}</span>
                    <span style={{ fontSize: 11, opacity: 0.7 }}>ИНН {org.inn}</span>
                    {org.is_active === false && (
                      <span style={{ fontSize: 10, color: '#ef4444', fontWeight: 600 }}>НЕАКТИВНА</span>
                    )}
                  </button>
                ))}
              </div>
            </Card>
          )}

          {selectedOrgId && (
            <>
              {loadingMembers ? (
                <div style={styles.empty}>Загрузка сотрудников...</div>
              ) : data ? (
                <>
                  <div style={styles.statsRow}>
                    <div style={styles.statBox}>
                      <div style={{ fontSize: 28, fontWeight: 700, color: '#2563eb' }}>
                        {data.members_count}
                      </div>
                      <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>Активных сотрудников</div>
                    </div>
                    <div style={styles.statBox}>
                      <div style={{ fontSize: 28, fontWeight: 700, color: '#f59e0b' }}>
                        {data.pending_count}
                      </div>
                      <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>Ожидают принятия</div>
                    </div>
                    <div style={styles.statBox}>
                      <div style={{ fontSize: 28, fontWeight: 700, color: '#22c55e' }}>
                        {data.members.filter(m => m.two_factor_enabled).length}
                      </div>
                      <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>С 2FA-защитой</div>
                    </div>
                    <div style={styles.statBox}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <div style={{
                          width: 10,
                          height: 10,
                          borderRadius: '50%',
                          background: data.organization.is_active !== false ? '#22c55e' : '#ef4444',
                        }} />
                        <span style={{ fontSize: 16, fontWeight: 700, color: data.organization.is_active !== false ? '#16a34a' : '#dc2626' }}>
                          {data.organization.is_active !== false ? 'Активна' : 'Неактивна'}
                        </span>
                      </div>
                      <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>Статус организации</div>
                    </div>
                  </div>

                  <div style={{ display: 'flex', gap: 0, borderBottom: '2px solid #e2e8f0' }}>
                    {(['members', 'stats'] as const).map(tab => (
                      <button
                        key={tab}
                        onClick={() => setActiveTab(tab)}
                        style={{ ...styles.tabBtn, ...(activeTab === tab ? styles.tabBtnActive : {}) }}
                      >
                        {tab === 'members' ? `Сотрудники (${data.members_count + data.pending_count})` : 'Статистика AI'}
                      </button>
                    ))}
                  </div>

                  {activeTab === 'members' && (
                    <Card
                      title={`Сотрудники · ${data.organization.name}`}
                      subtitle={`ИНН ${data.organization.inn}`}
                    >
                      {data.members.length === 0 && data.pending_invites.length === 0 ? (
                        <div style={{ textAlign: 'center', color: '#94a3b8', padding: '24px 0', fontSize: 13 }}>
                          Нет сотрудников. Нажмите «Пригласить сотрудника» чтобы добавить первого.
                        </div>
                      ) : (
                        <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                          {data.members.map(member => (
                            <div key={member.id} style={styles.memberRow}>
                              <div style={{ ...styles.avatar, background: '#dbeafe', color: '#2563eb' }}>
                                {initials(member)}
                              </div>
                              <div style={{ flex: 1, minWidth: 0 }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
                                  <span style={{ fontSize: 14, fontWeight: 600, color: '#1e293b' }}>
                                    {displayName(member)}
                                  </span>
                                  <span style={{
                                    ...styles.badge,
                                    background: member.account_type === 'B2B' ? '#eff6ff' : '#f0fdf4',
                                    color: member.account_type === 'B2B' ? '#2563eb' : '#16a34a',
                                  }}>
                                    {member.account_type_display}
                                  </span>
                                  {member.two_factor_enabled && (
                                    <span style={{ ...styles.badge, background: '#fefce8', color: '#854d0e' }}>
                                      2FA
                                    </span>
                                  )}
                                </div>
                                <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>{member.email}</div>
                              </div>
                              <div style={{ fontSize: 11, color: '#94a3b8', textAlign: 'right', flexShrink: 0 }}>
                                Регистрация<br />{new Date(member.joined).toLocaleDateString('ru-RU')}
                              </div>
                              <button
                                onClick={() => handleRemoveMember(member)}
                                disabled={removingId === member.id}
                                style={styles.removeBtn}
                                title="Удалить из организации"
                              >
                                {removingId === member.id ? '...' : '✕'}
                              </button>
                            </div>
                          ))}
                          {data.pending_invites.map(invite => (
                            <div key={invite.id} style={{ ...styles.memberRow, opacity: 0.75 }}>
                              <div style={{ ...styles.avatar, background: '#fef3c7', color: '#92400e', fontSize: 18 }}>
                                ✉
                              </div>
                              <div style={{ flex: 1, minWidth: 0 }}>
                                <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                                  <span style={{ fontSize: 14, fontWeight: 600, color: '#78350f' }}>
                                    {invite.email}
                                  </span>
                                  <span style={{ ...styles.badge, background: '#fefce8', color: '#854d0e' }}>
                                    Ожидает
                                  </span>
                                </div>
                                <div style={{ fontSize: 12, color: '#92400e', marginTop: 2 }}>
                                  Приглашение отправлено
                                </div>
                              </div>
                              <div style={{ fontSize: 11, color: '#94a3b8', textAlign: 'right', flexShrink: 0 }}>
                                Приглашён<br />{new Date(invite.invited_at).toLocaleDateString('ru-RU')}
                              </div>
                              <button
                                onClick={() => handleCancelInvite(invite)}
                                disabled={removingId === `invite-${invite.id}`}
                                style={{ ...styles.removeBtn, background: '#fef9c3', color: '#92400e', borderColor: '#fde68a' }}
                                title="Отменить приглашение"
                              >
                                {removingId === `invite-${invite.id}` ? '...' : '✕'}
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </Card>
                  )}

                  {activeTab === 'stats' && (
                    <>
                      {loadingStats ? (
                        <div style={styles.empty}>Загрузка статистики AI...</div>
                      ) : stats ? (
                        <>
                          <div style={styles.statsRow}>
                            <div style={styles.statBox}>
                              <div style={{ fontSize: 28, fontWeight: 700, color: '#7c3aed' }}>
                                {stats.stats.total_interactions}
                              </div>
                              <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>AI-запросов всего</div>
                            </div>
                            <div style={styles.statBox}>
                              <div style={{ fontSize: 24, fontWeight: 700, color: '#0891b2' }}>
                                {(stats.stats.total_tokens_input + stats.stats.total_tokens_output).toLocaleString()}
                              </div>
                              <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>Токенов использовано</div>
                            </div>
                            <div style={styles.statBox}>
                              <div style={{ fontSize: 28, fontWeight: 700, color: '#059669' }}>
                                {stats.stats.avg_latency_ms} мс
                              </div>
                              <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>Средняя задержка</div>
                            </div>
                            <div style={styles.statBox}>
                              <div style={{ fontSize: 22, fontWeight: 700, color: '#d97706' }}>
                                ${parseFloat(stats.stats.total_cost_usd).toFixed(4)}
                              </div>
                              <div style={{ fontSize: 12, color: '#64748b', marginTop: 2 }}>Стоимость (USD)</div>
                            </div>
                          </div>

                          {stats.top_users.length > 0 ? (
                            <Card title="Топ пользователей по AI-активности">
                              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                                {stats.top_users.map((u, i) => (
                                  <div key={u.user__email} style={styles.memberRow}>
                                    <div style={{ ...styles.avatar, background: '#ede9fe', color: '#7c3aed', fontWeight: 700 }}>
                                      #{i + 1}
                                    </div>
                                    <div style={{ flex: 1 }}>
                                      <div style={{ fontSize: 14, fontWeight: 600, color: '#1e293b' }}>
                                        {u.user__username}
                                      </div>
                                      <div style={{ fontSize: 12, color: '#64748b' }}>{u.user__email}</div>
                                    </div>
                                    <div style={{ textAlign: 'right', fontSize: 13 }}>
                                      <div style={{ fontWeight: 700, color: '#7c3aed' }}>{u.interactions} запросов</div>
                                      <div style={{ fontSize: 11, color: '#94a3b8' }}>
                                        {(u.tokens_in + u.tokens_out).toLocaleString()} токенов
                                      </div>
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </Card>
                          ) : (
                            <div style={styles.empty}>
                              Сотрудники ещё не обращались к AI-помощнику на витрине. Статистика появится после первых запросов.
                            </div>
                          )}
                        </>
                      ) : null}
                    </>
                  )}
                </>
              ) : null}
            </>
          )}
        </>
      )}
    </div>
  );
}

const styles: Record<string, React.CSSProperties> = {
  empty: {
    textAlign: 'center',
    color: '#94a3b8',
    fontSize: 14,
    padding: '40px 20px',
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 10,
  },
  statsRow: {
    display: 'grid',
    gridTemplateColumns: 'repeat(4, 1fr)',
    gap: 16,
  },
  statBox: {
    background: '#fff',
    border: '1px solid #e2e8f0',
    borderRadius: 10,
    padding: '20px 24px',
    boxShadow: '0 1px 3px rgba(0,0,0,0.05)',
  },
  orgBtn: {
    display: 'flex',
    flexDirection: 'column',
    padding: '10px 16px',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    background: '#f8fafc',
    cursor: 'pointer',
    fontSize: 13,
    color: '#334155',
    gap: 2,
    textAlign: 'left',
  },
  orgBtnActive: {
    background: '#eff6ff',
    borderColor: '#2563eb',
    color: '#2563eb',
  },
  memberRow: {
    display: 'flex',
    alignItems: 'center',
    gap: 12,
    padding: '10px 12px',
    background: '#f8fafc',
    borderRadius: 8,
    border: '1px solid #f1f5f9',
  },
  avatar: {
    width: 38,
    height: 38,
    borderRadius: '50%',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    fontSize: 13,
    fontWeight: 700,
    flexShrink: 0,
  },
  badge: {
    padding: '2px 8px',
    borderRadius: 20,
    fontSize: 11,
    fontWeight: 600,
  },
  inviteBtn: {
    padding: '8px 18px',
    background: '#2563eb',
    color: '#fff',
    border: 'none',
    borderRadius: 8,
    fontWeight: 600,
    fontSize: 14,
    cursor: 'pointer',
  },
  cancelBtn: {
    padding: '8px 14px',
    background: 'transparent',
    border: '1px solid #e2e8f0',
    borderRadius: 8,
    fontSize: 13,
    color: '#64748b',
    cursor: 'pointer',
  },
  emailInput: {
    padding: '8px 14px',
    border: '1px solid #cbd5e1',
    borderRadius: 8,
    fontSize: 14,
    flex: 1,
    minWidth: 220,
    outline: 'none',
  },
  tabBtn: {
    padding: '8px 20px',
    background: 'transparent',
    border: 'none',
    borderBottom: '2px solid transparent',
    cursor: 'pointer',
    fontSize: 14,
    fontWeight: 500,
    color: '#64748b',
    marginBottom: -2,
  },
  tabBtnActive: {
    color: '#2563eb',
    borderBottomColor: '#2563eb',
    fontWeight: 700,
  },
  removeBtn: {
    width: 28,
    height: 28,
    borderRadius: 6,
    border: '1px solid #fecaca',
    background: '#fef2f2',
    color: '#ef4444',
    fontSize: 13,
    fontWeight: 700,
    cursor: 'pointer',
    display: 'flex',
    alignItems: 'center',
    justifyContent: 'center',
    flexShrink: 0,
    padding: 0,
  },
};
