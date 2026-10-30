import { useCallback, useEffect, useState } from 'react'
import type { DragEvent, FormEvent } from 'react'
import { Link, useParams } from 'react-router-dom'
import { communitiesApi, projectsApi, tasksApi } from '../api'
import { errorMessage } from '../api/client'
import type { MemberDto, ProjectDetail, TaskCreateInput, TaskDto, TaskPriority, TaskStatus } from '../api/types'
import { TASK_PRIORITY_LABELS, TASK_STATUS_LABELS } from '../api/types'
import { Badge, Button, Field, Modal, Notice, Spinner } from '../components/ui'
import { TaskModal } from '../components/TaskModal'
import { formatDate, isOverdue } from '../components/ui'

const COLUMNS: TaskStatus[] = ['todo', 'in_progress', 'review', 'done']

const PRIORITY_COLORS: Record<TaskPriority, 'red' | 'orange' | 'green'> = {
  high: 'red',
  medium: 'orange',
  low: 'green',
}

export function ProjectBoardPage() {
  const { id } = useParams<{ id: string }>()
  const projectId = Number(id)

  const [project, setProject] = useState<ProjectDetail | null>(null)
  const [tasks, setTasks] = useState<TaskDto[] | null>(null)
  const [members, setMembers] = useState<MemberDto[]>([])
  const [permissions, setPermissions] = useState<string[]>([])
  const [communitySlug, setCommunitySlug] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [auxError, setAuxError] = useState<string | null>(null)
  const [dragOver, setDragOver] = useState<TaskStatus | null>(null)
  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(null)

  // форма создания задачи
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [priority, setPriority] = useState<TaskPriority>('medium')
  const [assigneeId, setAssigneeId] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [showCreate, setShowCreate] = useState<TaskStatus | null>(null)
  const [busy, setBusy] = useState(false)

  const loadTasks = useCallback(() => {
    if (!Number.isFinite(projectId)) return
    projectsApi
      .tasks(projectId)
      .then(setTasks)
      .catch((e) => setError(errorMessage(e)))
  }, [projectId])

  const loadAll = useCallback(() => {
    if (!Number.isFinite(projectId)) return
    setError(null)
    setAuxError(null)
    projectsApi
      .detail(projectId)
      .then(async (p) => {
        setProject(p)
        const [memberList, community] = await Promise.all([
          communitiesApi.members(p.community_id).catch((e: unknown) => {
            setAuxError(`Не удалось загрузить участников: ${errorMessage(e)}`)
            return [] as MemberDto[]
          }),
          communitiesApi.detail(p.community_id).catch((e: unknown) => {
            setAuxError(`Не удалось загрузить данные сообщества: ${errorMessage(e)}`)
            return null
          }),
        ])
        setMembers(memberList)
        setPermissions(community?.my_permissions ?? [])
        setCommunitySlug(community?.slug ?? null)
      })
      .catch((e) => setError(errorMessage(e)))
    loadTasks()
  }, [projectId, loadTasks])

  useEffect(loadAll, [loadAll])

  const handleDrop = (e: DragEvent, status: TaskStatus) => {
    e.preventDefault()
    setDragOver(null)
    const taskId = Number(e.dataTransfer.getData('text/plain'))
    if (!taskId || !tasks) return
    const task = tasks.find((t) => t.task_id === taskId)
    if (!task || task.status === status) return
    const position = tasks.filter((t) => t.status === status).length
    // Оптимистичное обновление + PATCH
    setTasks((prev) =>
      prev ? prev.map((t) => (t.task_id === taskId ? { ...t, status, position } : t)) : prev,
    )
    tasksApi.update(taskId, { status, position }).catch((err) => {
      setError(errorMessage(err))
      loadTasks()
    })
  }

  const openCreate = (status: TaskStatus) => {
    setTitle('')
    setDescription('')
    setPriority('medium')
    setAssigneeId('')
    setDueDate('')
    setShowCreate(status)
  }

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault()
    if (!title.trim() || !showCreate) return
    setError(null)
    setBusy(true)
    try {
      const payload: TaskCreateInput = {
        title: title.trim(),
        description: description.trim() || undefined,
        priority,
        status: showCreate,
        assignee_id: assigneeId ? Number(assigneeId) : undefined,
        due_date: dueDate || undefined,
      }
      await projectsApi.createTask(projectId, payload)
      setShowCreate(null)
      loadTasks()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  if (error && !project) {
    return (
      <div>
        <Notice type="error">{error}</Notice>
        <Button variant="primary" onClick={loadAll}>
          Повторить
        </Button>
      </div>
    )
  }
  if (!project || !tasks) return <Spinner />

  return (
    <div>
      <h1 className="page-title">{project.name}</h1>
      <p className="page-subtitle">
        {communitySlug && (
          <Link className="link-plain" to={`/communities/${communitySlug}`}>
            ← К сообществу
          </Link>
        )}
        {project.description && <> · {project.description}</>}
      </p>

      {error && <Notice type="error">{error}</Notice>}
      {auxError && <Notice type="plain">{auxError}</Notice>}

      <div className="kanban">
        {COLUMNS.map((status) => {
          const columnTasks = tasks
            .filter((t) => t.status === status)
            .sort((a, b) => a.position - b.position || a.task_id - b.task_id)
          return (
            <div
              key={status}
              className={dragOver === status ? 'kanban-column drag-over' : 'kanban-column'}
              onDragOver={(e) => {
                e.preventDefault()
                setDragOver(status)
              }}
              onDragLeave={() => setDragOver((prev) => (prev === status ? null : prev))}
              onDrop={(e) => handleDrop(e, status)}
            >
              <div className="kanban-column-header">
                <span>{TASK_STATUS_LABELS[status]}</span>
                <Badge color="blue">{columnTasks.length}</Badge>
              </div>
              <div className="kanban-column-body">
                {columnTasks.map((t) => {
                  const overdue = isOverdue(t.due_date, t.status)
                  return (
                    <div
                      key={t.task_id}
                      className="kanban-card"
                      draggable
                      onDragStart={(e) => e.dataTransfer.setData('text/plain', String(t.task_id))}
                      onClick={() => setSelectedTaskId(t.task_id)}
                      title="Открыть задачу"
                    >
                      <div className="kanban-card-title">{t.title}</div>
                      <div className="kanban-card-meta">
                        <Badge color={PRIORITY_COLORS[t.priority]}>{TASK_PRIORITY_LABELS[t.priority]}</Badge>
                        {t.assignee && <span>👤 {t.assignee.display_name}</span>}
                      </div>
                      {t.due_date && (
                        <div className={overdue ? 'due-overdue meta-line' : 'meta-line'}>
                          ⏱ {formatDate(t.due_date)}
                          {overdue && ' · просрочена'}
                        </div>
                      )}
                    </div>
                  )
                })}
              </div>
              <div className="kanban-add">
                <Button variant="ghost" size="sm" className="btn-block" onClick={() => openCreate(status)}>
                  + Задача
                </Button>
              </div>
            </div>
          )
        })}
      </div>

      {showCreate && (
        <Modal title={`Новая задача — ${TASK_STATUS_LABELS[showCreate]}`} onClose={() => setShowCreate(null)}>
          <form onSubmit={handleCreate}>
            <Field label="Название">
              <input className="input" type="text" value={title} onChange={(e) => setTitle(e.target.value)} autoFocus />
            </Field>
            <Field label="Описание">
              <textarea className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} />
            </Field>
            <div className="form-row">
              <Field label="Приоритет">
                <select className="select" value={priority} onChange={(e) => setPriority(e.target.value as TaskPriority)}>
                  <option value="high">Высокий</option>
                  <option value="medium">Средний</option>
                  <option value="low">Низкий</option>
                </select>
              </Field>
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
            </div>
            <Field label="Срок">
              <input className="input" type="date" value={dueDate} onChange={(e) => setDueDate(e.target.value)} />
            </Field>
            <div className="actions-row">
              <Button variant="primary" type="submit" disabled={busy || !title.trim()}>
                {busy ? 'Создание…' : 'Создать'}
              </Button>
              <Button type="button" onClick={() => setShowCreate(null)}>
                Отмена
              </Button>
            </div>
          </form>
        </Modal>
      )}

      {selectedTaskId !== null && (
        <TaskModal
          taskId={selectedTaskId}
          members={members}
          canDelete={permissions.includes('task.delete')}
          onClose={() => setSelectedTaskId(null)}
          onChanged={loadTasks}
          onDeleted={() => {
            setSelectedTaskId(null)
            loadTasks()
          }}
        />
      )}
    </div>
  )
}
