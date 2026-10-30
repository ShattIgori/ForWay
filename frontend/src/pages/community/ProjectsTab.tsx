import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { communitiesApi } from '../../api'
import { errorMessage } from '../../api/client'
import type { CommunityDetail, ProjectListItem } from '../../api/types'
import { Badge, Button, Card, Empty, Field, Notice, Spinner, capitalize, formatDate } from '../../components/ui'

interface Props {
  detail: CommunityDetail
}

export function ProjectsTab({ detail }: Props) {
  const [projects, setProjects] = useState<ProjectListItem[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [name, setName] = useState('')
  const [description, setDescription] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    communitiesApi
      .projects(detail.community_id)
      .then(setProjects)
      .catch((e) => setError(errorMessage(e)))
  }, [detail.community_id])

  useEffect(load, [load])

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) {
      setError('Укажите название проекта.')
      return
    }
    setError(null)
    setNotice(null)
    setBusy(true)
    try {
      await communitiesApi.createProject(detail.community_id, {
        name: name.trim(),
        description: description.trim() || undefined,
      })
      setNotice('Проект создан.')
      setName('')
      setDescription('')
      setShowForm(false)
      load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  if (!projects) {
    return error ? (
      <div>
        <Notice type="error">{error}</Notice>
        <Button variant="primary" onClick={load}>
          Повторить
        </Button>
      </div>
    ) : (
      <Spinner />
    )
  }

  return (
    <div>
      {error && <Notice type="error">{error}</Notice>}
      {notice && <Notice type="success">{notice}</Notice>}

      <div className="actions-row mb-16">
        <Button variant="primary" onClick={() => setShowForm((v) => !v)}>
          {showForm ? 'Скрыть форму' : '+ Новый проект'}
        </Button>
      </div>

      {showForm && (
        <Card title="Новый проект">
          <form onSubmit={handleCreate}>
            <Field label="Название">
              <input className="input" type="text" value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
            <Field label="Описание">
              <textarea className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} />
            </Field>
            <Button variant="primary" type="submit" disabled={busy}>
              {busy ? 'Создание…' : 'Создать проект'}
            </Button>
          </form>
        </Card>
      )}

      {projects.length === 0 ? (
        <Empty>В сообществе пока нет проектов.</Empty>
      ) : (
        <div className="grid">
          {projects.map((p) => {
            const percent = p.tasks_total > 0 ? Math.round((p.tasks_done / p.tasks_total) * 100) : 0
            return (
              <Card
                key={p.project_id}
                title={p.name}
                actions={
                  <Link className="btn btn-sm btn-primary" to={`/projects/${p.project_id}`}>
                    Канбан-доска
                  </Link>
                }
              >
                {p.description && <p className="meta-line">{p.description}</p>}
                <div className="badge-row mt-16">
                  <Badge color="pink">{capitalize(p.status)}</Badge>
                  <Badge color="blue">
                    Задач: {p.tasks_done}/{p.tasks_total}
                  </Badge>
                  {p.due_date && <Badge color="yellow">До {formatDate(p.due_date)}</Badge>}
                </div>
                <div className="progress-track mt-16">
                  <div className="progress-fill" style={{ width: `${percent}%` }} />
                </div>
                <div className="meta-line mt-16">Выполнено: {percent}%</div>
              </Card>
            )
          })}
        </div>
      )}
    </div>
  )
}
