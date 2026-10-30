import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { communitiesApi, ideasApi } from '../../api'
import { ApiError, errorMessage } from '../../api/client'
import type { CommunityDetail, IdeaDto, IdeaStatus } from '../../api/types'
import { IDEA_STATUS_LABELS } from '../../api/types'
import { Badge, Button, Card, Empty, Field, Notice, Spinner, formatDateTime } from '../../components/ui'

const MODERATOR_ROLES = ['owner', 'admin', 'moderator']

const STATUS_COLORS: Record<IdeaStatus, 'yellow' | 'pink' | 'green' | 'red'> = {
  open: 'yellow',
  voting: 'pink',
  accepted: 'green',
  rejected: 'red',
}

interface Props {
  detail: CommunityDetail
}

export function IdeasTab({ detail }: Props) {
  const [ideas, setIdeas] = useState<IdeaDto[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [deadline, setDeadline] = useState('')
  const [showForm, setShowForm] = useState(false)
  const [busy, setBusy] = useState(false)

  const isModerator = MODERATOR_ROLES.some((r) => detail.my_roles.includes(r))

  const load = useCallback(() => {
    communitiesApi
      .ideas(detail.community_id)
      .then(setIdeas)
      .catch((e) => setError(errorMessage(e)))
  }, [detail.community_id])

  useEffect(load, [load])

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault()
    if (!title.trim()) {
      setError('Укажите название идеи.')
      return
    }
    setError(null)
    setNotice(null)
    setBusy(true)
    try {
      await communitiesApi.createIdea(detail.community_id, {
        title: title.trim(),
        description: description.trim() || undefined,
        voting_deadline: deadline || undefined,
      })
      setNotice('Идея добавлена.')
      setTitle('')
      setDescription('')
      setDeadline('')
      setShowForm(false)
      load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const handleVote = (idea: IdeaDto, value: 1 | -1) => {
    setError(null)
    setNotice(null)
    ideasApi
      .vote(idea.idea_id, value)
      .then((res) => {
        setIdeas((prev) =>
          prev ? prev.map((i) => (i.idea_id === idea.idea_id ? { ...i, ...res } : i)) : prev,
        )
      })
      .catch((e) => {
        if (e instanceof ApiError && e.status === 409) {
          setError(e.message)
        } else {
          setError(errorMessage(e))
        }
      })
  }

  const handleStatusChange = (idea: IdeaDto, status: IdeaStatus) => {
    setError(null)
    ideasApi
      .updateStatus(idea.idea_id, status)
      .then(() => {
        setNotice(`Статус идеи «${idea.title}» изменён на «${IDEA_STATUS_LABELS[status]}».`)
        load()
      })
      .catch((e) => setError(errorMessage(e)))
  }

  if (!ideas) {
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
          {showForm ? 'Скрыть форму' : '+ Новая идея'}
        </Button>
      </div>

      {showForm && (
        <Card title="Новая идея">
          <form onSubmit={handleCreate}>
            <Field label="Название">
              <input className="input" type="text" value={title} onChange={(e) => setTitle(e.target.value)} />
            </Field>
            <Field label="Описание">
              <textarea className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} />
            </Field>
            <Field label="Срок голосования" hint="Необязательно">
              <input className="input" type="datetime-local" value={deadline} onChange={(e) => setDeadline(e.target.value)} />
            </Field>
            <Button variant="primary" type="submit" disabled={busy}>
              {busy ? 'Сохранение…' : 'Добавить идею'}
            </Button>
          </form>
        </Card>
      )}

      {ideas.length === 0 ? (
        <Empty>Идей пока нет — предложите первую!</Empty>
      ) : (
        <div className="grid">
          {ideas.map((idea) => (
            <Card key={idea.idea_id} title={idea.title}>
              <div className="idea-card-head">
                <Badge color={STATUS_COLORS[idea.status] ?? 'none'}>{IDEA_STATUS_LABELS[idea.status] ?? idea.status}</Badge>
                {isModerator && (
                  <select
                    className="select"
                    style={{ width: 'auto', padding: '5px 10px' }}
                    value={idea.status}
                    onChange={(e) => handleStatusChange(idea, e.target.value as IdeaStatus)}
                    title="Сменить статус"
                  >
                    {(Object.keys(IDEA_STATUS_LABELS) as IdeaStatus[]).map((s) => (
                      <option key={s} value={s}>
                        {IDEA_STATUS_LABELS[s]}
                      </option>
                    ))}
                  </select>
                )}
              </div>
              {idea.description && <p className="mt-16">{idea.description}</p>}
              <div className="meta-line mt-16">
                Автор: {idea.author?.display_name ?? '—'} · Создана: {formatDateTime(idea.created_at)}
                {idea.voting_deadline && <> · Голосование до: {formatDateTime(idea.voting_deadline)}</>}
              </div>
              <div className="vote-row">
                <Button variant="green" size="sm" onClick={() => handleVote(idea, 1)}>
                  ▲ За {idea.my_vote === 1 && '✓'}
                </Button>
                <Button variant="danger" size="sm" onClick={() => handleVote(idea, -1)}>
                  ▼ Против {idea.my_vote === -1 && '✓'}
                </Button>
                <span className="vote-count">За: {idea.votes_up}</span>
                <span className="vote-count">Против: {idea.votes_down}</span>
                <span className="vote-count">Рейтинг: {idea.rating}</span>
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
