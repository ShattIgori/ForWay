import { useCallback, useEffect, useState } from 'react'
import { communitiesApi } from '../../api'
import { errorMessage } from '../../api/client'
import type { ActivityItem, CommunityDetail } from '../../api/types'
import { TASK_STATUS_LABELS } from '../../api/types'
import type { TaskStatus } from '../../api/types'
import { Button, Empty, Notice, Spinner, formatDateTime } from '../../components/ui'

interface Props {
  detail: CommunityDetail
}

const ACTION_LABELS: Record<string, string> = {
  task_created: 'Задача создана',
  task_updated: 'Задача обновлена',
  task_deleted: 'Задача удалена',
  task_status_changed: 'Статус задачи изменён',
  task_comment: 'Комментарий к задаче',
  community_created: 'Сообщество создано',
  community_updated: 'Сообщество обновлено',
  chat_message: 'Сообщение в чате',
  event_created: 'Событие создано',
  event_updated: 'Событие обновлено',
  idea_created: 'Идея предложена',
  idea_vote: 'Голос по идее',
  member_joined: 'Участник вступил',
  member_left: 'Участник вышел',
  member_kicked: 'Участник исключён',
  role_assigned: 'Роль назначена',
  role_removed: 'Роль снята',
  join_request: 'Заявка на вступление',
}

// Безопасное строковое представление любого значения jsonb
function detailValueToString(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'string') return value
  if (typeof value === 'number' || typeof value === 'boolean') return String(value)
  try {
    return JSON.stringify(value)
  } catch {
    return String(value)
  }
}

function statusLabel(code: unknown): string {
  const s = detailValueToString(code)
  return TASK_STATUS_LABELS[s as TaskStatus] ?? s
}

// Человекочитаемый рендер jsonb-details по известным ключам
function renderDetails(item: ActivityItem): string {
  const details = item.details
  if (details === null || details === undefined) return '—'
  if (typeof details !== 'object' || Array.isArray(details)) {
    const raw = detailValueToString(details)
    return raw || '—'
  }

  const knownKeys = ['title', 'name', 'body', 'text', 'message', 'comment', 'from', 'to', 'value', 'role', 'role_code', 'status']
  const entries = Object.entries(details).filter(([, v]) => v !== null && v !== undefined && v !== '')

  if (item.action_type === 'task_created' || item.action_type === 'task_updated') {
    const title = detailValueToString(details.title ?? details.name)
    if (title) return `Задача: ${title}`
  }
  if (item.action_type === 'task_status_changed') {
    const from = statusLabel(details.from)
    const to = statusLabel(details.to)
    if (from || to) return `${from || '—'} → ${to || '—'}`
  }

  const parts = entries
    .filter(([key]) => knownKeys.includes(key) || entries.length <= 4)
    .map(([key, value]) => {
      const rendered =
        key === 'from' || key === 'to' || key === 'status' ? statusLabel(value) : detailValueToString(value)
      return rendered ? `${key}: ${rendered}` : ''
    })
    .filter(Boolean)

  if (parts.length > 0) return parts.join(', ')
  try {
    return JSON.stringify(details)
  } catch {
    return '—'
  }
}

export function ActivityTab({ detail }: Props) {
  const [items, setItems] = useState<ActivityItem[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    setError(null)
    communitiesApi
      .activity(detail.community_id, 50)
      .then(setItems)
      .catch((e) => setError(errorMessage(e)))
  }, [detail.community_id])

  useEffect(load, [load])

  if (error) {
    return (
      <div>
        <Notice type="error">{error}</Notice>
        <Button variant="primary" onClick={load}>
          Повторить
        </Button>
      </div>
    )
  }
  if (!items) return <Spinner />

  if (items.length === 0) {
    return <Empty>Активности пока нет.</Empty>
  }

  return (
    <div className="card">
      <div className="card-title">Последние действия в сообществе</div>
      <div className="table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Время</th>
              <th>Пользователь</th>
              <th>Действие</th>
              <th>Сущность</th>
              <th>Детали</th>
            </tr>
          </thead>
          <tbody>
            {items.map((a) => (
              <tr key={a.activity_id}>
                <td>{formatDateTime(a.created_at)}</td>
                <td>{a.user?.display_name ?? 'Система'}</td>
                <td>
                  <strong>{ACTION_LABELS[a.action_type] ?? a.action_type}</strong>
                </td>
                <td>
                  {a.entity_type ? `${a.entity_type}${a.entity_id !== null ? ` #${a.entity_id}` : ''}` : '—'}
                </td>
                <td>{renderDetails(a)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}
