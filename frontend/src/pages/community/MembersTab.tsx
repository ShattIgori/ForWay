import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { communitiesApi } from '../../api'
import { errorMessage } from '../../api/client'
import type { CommunityDetail, MemberDto } from '../../api/types'
import { ROLE_LABELS } from '../../api/types'
import { canManage } from '../CommunityDetailPage'
import { useAuth } from '../../context/AuthContext'
import { Badge, Button, Card, Empty, Notice, Spinner, capitalize, formatDateTime } from '../../components/ui'

const ASSIGNABLE_ROLES = ['owner', 'admin', 'moderator', 'member', 'analyst']

interface Props {
  detail: CommunityDetail
}

export function MembersTab({ detail }: Props) {
  const navigate = useNavigate()
  const { user } = useAuth()
  const [members, setMembers] = useState<MemberDto[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [roleDrafts, setRoleDrafts] = useState<Record<number, string>>({})
  const [busy, setBusy] = useState(false)

  const canAssignRoles = canManage(detail, 'roles.assign')
  const canKick = canManage(detail, 'members.manage')

  const load = useCallback(() => {
    communitiesApi
      .members(detail.community_id)
      .then(setMembers)
      .catch((e) => setError(errorMessage(e)))
  }, [detail.community_id])

  useEffect(load, [load])

  const run = async (fn: () => Promise<unknown>, success: string) => {
    setError(null)
    setNotice(null)
    setBusy(true)
    try {
      await fn()
      setNotice(success)
      load()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusy(false)
    }
  }

  const handleAssign = (m: MemberDto) => {
    const role = roleDrafts[m.user_id]
    if (!role) {
      setError('Выберите роль в списке.')
      return
    }
    void run(() => communitiesApi.assignRole(detail.community_id, m.user_id, role), `Роль «${ROLE_LABELS[role] ?? role}» назначена.`)
  }

  const handleRemoveRole = (m: MemberDto, role: string) => {
    void run(() => communitiesApi.removeRole(detail.community_id, m.user_id, role), 'Роль снята.')
  }

  const handleKick = (m: MemberDto) => {
    if (!window.confirm(`Исключить ${m.display_name} из сообщества?`)) return
    void run(() => communitiesApi.removeMember(detail.community_id, m.user_id), 'Участник исключён.')
  }

  const handleLeave = () => {
    if (!window.confirm('Выйти из сообщества?')) return
    setError(null)
    setBusy(true)
    communitiesApi
      .leave(detail.community_id)
      .then(() => navigate('/communities'))
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setBusy(false))
  }

  if (!members) {
    return error ? (
      <div>
        <Notice type="error">{error}</Notice>
        <Button variant="primary" size="sm" onClick={load}>
          Повторить
        </Button>
      </div>
    ) : (
      <Spinner />
    )
  }
  const myId = user?.user_id

  return (
    <div>
      {error && (
        <div style={{ marginBottom: 12 }}>
          <Notice type="error">{error}</Notice>
          <Button variant="primary" size="sm" onClick={load}>
            Повторить
          </Button>
        </div>
      )}
      {notice && <Notice type="success">{notice}</Notice>}

      <div className="actions-row mb-16">
        <Button variant="danger" size="sm" disabled={busy} onClick={handleLeave}>
          Выйти из сообщества
        </Button>
      </div>

      {members.length === 0 ? (
        <Empty>В сообществе пока нет участников.</Empty>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Участник</th>
                <th>Роли</th>
                <th>Статус</th>
                <th>Вступил</th>
                {(canAssignRoles || canKick) && <th>Действия</th>}
              </tr>
            </thead>
            <tbody>
              {members.map((m) => (
                <tr key={m.user_id}>
                  <td>
                    <div className="badge-row" style={{ alignItems: 'center' }}>
                      <strong>{m.display_name}</strong>
                      {m.user_id === myId && <Badge color="pink">это вы</Badge>}
                    </div>
                  </td>
                  <td>
                    <div className="badge-row">
                      {m.roles.length === 0 && <span className="meta-line">—</span>}
                      {m.roles.map((r) => (
                        <Badge key={r} color="yellow" onRemove={canAssignRoles ? () => handleRemoveRole(m, r) : undefined} title={ROLE_LABELS[r] ?? r}>
                          {ROLE_LABELS[r] ?? capitalize(r)}
                        </Badge>
                      ))}
                    </div>
                  </td>
                  <td>{capitalize(m.status)}</td>
                  <td>{formatDateTime(m.joined_at)}</td>
                  {(canAssignRoles || canKick) && (
                    <td>
                      <div className="actions-row">
                        {canAssignRoles && (
                          <>
                            <select
                              className="select"
                              style={{ width: 'auto', padding: '6px 10px' }}
                              value={roleDrafts[m.user_id] ?? ''}
                              onChange={(e) => setRoleDrafts((prev) => ({ ...prev, [m.user_id]: e.target.value }))}
                            >
                              <option value="">Роль…</option>
                              {ASSIGNABLE_ROLES.filter((r) => !m.roles.includes(r)).map((r) => (
                                <option key={r} value={r}>
                                  {ROLE_LABELS[r] ?? capitalize(r)}
                                </option>
                              ))}
                            </select>
                            <Button variant="primary" size="sm" disabled={busy} onClick={() => handleAssign(m)}>
                              Назначить
                            </Button>
                          </>
                        )}
                        {canKick && m.user_id !== myId && (
                          <Button variant="danger" size="sm" disabled={busy} onClick={() => handleKick(m)}>
                            Исключить
                          </Button>
                        )}
                      </div>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <Card title="Подсказка" >
        <p className="meta-line" style={{ marginTop: 0 }}>
          Назначение и снятие ролей — право «roles.assign», исключение участников — «members.manage».
          Крестик на бейдже роли снимает эту роль.
        </p>
      </Card>
    </div>
  )
}
