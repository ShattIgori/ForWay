import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { tasksApi } from '../api'
import { errorMessage } from '../api/client'
import type { CommentDto, MemberDto, TaskDetail, TaskHistoryItem, TaskInput, TaskPriority, TaskStatus } from '../api/types'
import { TASK_PRIORITY_LABELS, TASK_STATUS_LABELS } from '../api/types'
import { Badge, Button, Field, Modal, Notice, Spinner } from './ui'
import { formatDateTime } from './ui'

interface Props {
  taskId: number
  members: MemberDto[]
  canDelete: boolean
  onClose: () => void
  onChanged: () => void
  onDeleted: () => void
}

export function TaskModal({ taskId, members, canDelete, onClose, onChanged, onDeleted }: Props) {
  const [task, setTask] = useState<TaskDetail | null>(null)
  const [comments, setComments] = useState<CommentDto[]>([])
  const [history, setHistory] = useState<TaskHistoryItem[]>([])
  const [error, setError] = useState<string | null>(null)
  const [metaError, setMetaError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)

  // поля редактирования
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [priority, setPriority] = useState<TaskPriority>('medium')
  const [status, setStatus] = useState<TaskStatus>('todo')
  const [assigneeId, setAssigneeId] = useState('')
  const [dueDate, setDueDate] = useState('')

  // комментарий
  const [commentText, setCommentText] = useState('')

  const load = useCallback(() => {
    tasksApi
      .detail(taskId)
      .then((t) => {
        setTask(t)
        setTitle(t.title)
        setDescription(t.description ?? '')
        setPriority(t.priority)
        setStatus(t.status)
        setAssigneeId(t.assignee ? String(t.assignee.user_id) : '')
        setDueDate(t.due_date ? t.due_date.slice(0, 10) : '')
      })
      .catch((e) => setError(errorMessage(e)))
    tasksApi
      .comments(taskId)
      .then(setComments)
      .catch((e) => {
        setComments([])
        setMetaError(`Не удалось загрузить комментарии: ${errorMessage(e)}`)
      })
    tasksApi
      .history(taskId)
      .then(setHistory)
      .catch((e) => {
        setHistory([])
        setMetaError(`Не удалось загрузить историю статусов: ${errorMessage(e)}`)
      })
  }, [taskId])

  useEffect(load, [load])

  const handleSave = async (e: FormEvent) => {
    e.preventDefault()
    if (!title.trim()) {
      setError('Название задачи не может быть пустым.')
      return
    }
    setError(null)
    setNotice(null)
    setBusy(true)
    const payload: TaskInput = {
      title: title.trim(),
      description: description.trim(),
      priority,
      status,
      assignee_id: assigneeId ? Number(assigneeId) : null,
      due_date: dueDate || null,
    }
    try {
      await tasksApi.update(taskId, payload)
      setNotice('Задача обновлена.')
      setEditing(false)
      load()
      onChanged()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const handleDelete = async () => {
    if (!window.confirm('Удалить задачу? Действие необратимо.')) return
    setError(null)
    setBusy(true)
    try {
      await tasksApi.remove(taskId)
      onDeleted()
    } catch (err) {
      setError(errorMessage(err))
      setBusy(false)
    }
  }

  const handleComment = async (e: FormEvent) => {
    e.preventDefault()
    const body = commentText.trim()
    if (!body) return
    setBusy(true)
    try {
      await tasksApi.addComment(taskId, body)
      setCommentText('')
      tasksApi
        .comments(taskId)
        .then(setComments)
        .catch((e) => setMetaError(`Комментарий отправлен, но не удалось обновить список: ${errorMessage(e)}`))
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal title={task ? task.title : 'Задача'} onClose={onClose} wide>
      {error && <Notice type="error">{error}</Notice>}
      {notice && <Notice type="success">{notice}</Notice>}
      {metaError && <Notice type="plain">{metaError}</Notice>}
      {!task ? (
        <Spinner />
      ) : (
        <div>
          <div className="badge-row mb-16">
            <Badge color="blue">{TASK_STATUS_LABELS[task.status] ?? task.status}</Badge>
            <Badge color={task.priority === 'high' ? 'red' : task.priority === 'medium' ? 'orange' : 'green'}>
              {TASK_PRIORITY_LABELS[task.priority] ?? task.priority}
            </Badge>
            {task.assignee && <Badge color="pink">Исполнитель: {task.assignee.display_name}</Badge>}
            {task.reporter && <Badge>Постановщик: {task.reporter.display_name}</Badge>}
            {task.due_date && <Badge color="yellow">Срок: {formatDateTime(task.due_date)}</Badge>}
          </div>

          {!editing ? (
            <>
              <p style={{ whiteSpace: 'pre-wrap' }}>{task.description || 'Описание не задано.'}</p>
              <div className="actions-row mt-16">
                <Button variant="primary" size="sm" onClick={() => setEditing(true)}>
                  Редактировать
                </Button>
                {canDelete && (
                  <Button variant="danger" size="sm" disabled={busy} onClick={() => void handleDelete()}>
                    Удалить
                  </Button>
                )}
              </div>
            </>
          ) : (
            <form onSubmit={handleSave}>
              <Field label="Название">
                <input className="input" type="text" value={title} onChange={(e) => setTitle(e.target.value)} />
              </Field>
              <Field label="Описание">
                <textarea className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} />
              </Field>
              <div className="form-row">
                <Field label="Статус">
                  <select className="select" value={status} onChange={(e) => setStatus(e.target.value as TaskStatus)}>
                    {Object.entries(TASK_STATUS_LABELS).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Приоритет">
                  <select className="select" value={priority} onChange={(e) => setPriority(e.target.value as TaskPriority)}>
                    {Object.entries(TASK_PRIORITY_LABELS).map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                </Field>
              </div>
              <div className="form-row">
                <Field label="Исполнитель">
                  <select className="select" value={assigneeId} onChange={(e) => setAssigneeId(e.target.value)}>
                    <option value="">Не назначен</option>
                    {members.map((m) => (
                      <option key={m.user_id} value={m.user_id}>
                        {m.display_name}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field label="Срок">
                  <input className="input" type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
                </Field>
              </div>
              <div className="actions-row">
                <Button variant="primary" type="submit" disabled={busy}>
                  {busy ? 'Сохранение…' : 'Сохранить'}
                </Button>
                <Button type="button" onClick={() => setEditing(false)}>
                  Отмена
                </Button>
              </div>
            </form>
          )}

          <h3 className="section-title">Комментарии</h3>
          {comments.length === 0 ? (
            <p className="meta-line mb-16">Комментариев пока нет.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 10, marginBottom: 16 }}>
              {comments.map((c) => (
                <div key={c.comment_id} className="card" style={{ padding: '10px 14px', boxShadow: '3px 3px 0 #000' }}>
                  <div className="chat-message-head">
                    <span className="chat-message-author">{c.author?.display_name ?? 'Неизвестный'}</span>
                    <span className="chat-message-time">{formatDateTime(c.created_at)}</span>
                  </div>
                  <div style={{ whiteSpace: 'pre-wrap' }}>{c.body}</div>
                </div>
              ))}
            </div>
          )}
          <form onSubmit={handleComment}>
            <Field label="Новый комментарий">
              <textarea
                className="textarea"
                value={commentText}
                onChange={(e) => setCommentText(e.target.value)}
                placeholder="Напишите комментарий…"
                style={{ minHeight: 60 }}
              />
            </Field>
            <Button variant="primary" size="sm" type="submit" disabled={busy || !commentText.trim()}>
              Отправить
            </Button>
          </form>

          <h3 className="section-title">История статусов</h3>
          {history.length === 0 ? (
            <p className="meta-line">Истории пока нет.</p>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead>
                  <tr>
                    <th>Было</th>
                    <th>Стало</th>
                    <th>Кем изменено</th>
                    <th>Когда</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((h) => (
                    <tr key={h.history_id}>
                      <td>{h.old_status ? (TASK_STATUS_LABELS[h.old_status as TaskStatus] ?? h.old_status) : '—'}</td>
                      <td>
                        <strong>{TASK_STATUS_LABELS[h.new_status as TaskStatus] ?? h.new_status}</strong>
                      </td>
                      <td>{h.changed_by?.display_name ?? 'Система'}</td>
                      <td>{formatDateTime(h.changed_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}
    </Modal>
  )
}
