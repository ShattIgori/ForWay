import { useCallback, useEffect, useState } from 'react'
import type { FormEvent } from 'react'
import { communitiesApi, eventsApi } from '../../api'
import { errorMessage } from '../../api/client'
import type { CommunityDetail, EventDto } from '../../api/types'
import { canManage } from '../CommunityDetailPage'
import { Badge, Button, Empty, Field, Notice, Spinner, formatDateTime, toLocalInputValue } from '../../components/ui'

interface Props {
  detail: CommunityDetail
}

export function EventsTab({ detail }: Props) {
  const manage = canManage(detail, 'event.manage')
  const [events, setEvents] = useState<EventDto[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [showForm, setShowForm] = useState(false)
  const [editing, setEditing] = useState<EventDto | null>(null)
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [location, setLocation] = useState('')
  const [startsAt, setStartsAt] = useState('')
  const [endsAt, setEndsAt] = useState('')
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    communitiesApi
      .events(detail.community_id)
      .then((list) =>
        setEvents([...list].sort((a, b) => new Date(a.starts_at).getTime() - new Date(b.starts_at).getTime())),
      )
      .catch((e) => setError(errorMessage(e)))
  }, [detail.community_id])

  useEffect(load, [load])

  const resetForm = () => {
    setTitle('')
    setDescription('')
    setLocation('')
    setStartsAt('')
    setEndsAt('')
    setEditing(null)
  }

  const openCreate = () => {
    resetForm()
    setShowForm(true)
  }

  const openEdit = (ev: EventDto) => {
    setEditing(ev)
    setTitle(ev.title)
    setDescription(ev.description ?? '')
    setLocation(ev.location ?? '')
    setStartsAt(toLocalInputValue(ev.starts_at))
    setEndsAt(toLocalInputValue(ev.ends_at))
    setShowForm(true)
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    if (!title.trim() || !startsAt) {
      setError('Укажите название и время начала события.')
      return
    }
    setError(null)
    setNotice(null)
    setBusy(true)
    try {
      const payload = {
        title: title.trim(),
        description: description.trim() || undefined,
        location: location.trim() || undefined,
        starts_at: startsAt,
        ends_at: endsAt || undefined,
      }
      if (editing) {
        await eventsApi.update(editing.event_id, payload)
        setNotice('Событие обновлено.')
      } else {
        await communitiesApi.createEvent(detail.community_id, { ...payload, title: payload.title, starts_at: payload.starts_at })
        setNotice('Событие создано.')
      }
      setShowForm(false)
      resetForm()
      load()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const handleDelete = (ev: EventDto) => {
    if (!window.confirm(`Удалить событие «${ev.title}»?`)) return
    setError(null)
    eventsApi
      .remove(ev.event_id)
      .then(() => {
        setNotice('Событие удалено.')
        load()
      })
      .catch((e) => setError(errorMessage(e)))
  }

  if (!events) {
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

      {manage && (
        <div className="actions-row mb-16">
          <Button variant="primary" onClick={openCreate}>
            + Новое событие
          </Button>
        </div>
      )}

      {showForm && (
        <div className="modal-overlay" onMouseDown={(e) => e.target === e.currentTarget && setShowForm(false)}>
          <div className="modal">
            <div className="modal-title">
              <span>{editing ? 'Изменить событие' : 'Новое событие'}</span>
              <button type="button" className="modal-close" onClick={() => setShowForm(false)}>
                ×
              </button>
            </div>
            <form onSubmit={handleSubmit}>
              <Field label="Название">
                <input className="input" type="text" value={title} onChange={(e) => setTitle(e.target.value)} />
              </Field>
              <Field label="Описание">
                <textarea className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} />
              </Field>
              <Field label="Место">
                <input className="input" type="text" value={location} onChange={(e) => setLocation(e.target.value)} />
              </Field>
              <div className="form-row">
                <Field label="Начало">
                  <input className="input" type="datetime-local" value={startsAt} onChange={(e) => setStartsAt(e.target.value)} />
                </Field>
                <Field label="Конец">
                  <input className="input" type="datetime-local" value={endsAt} onChange={(e) => setEndsAt(e.target.value)} />
                </Field>
              </div>
              <div className="actions-row">
                <Button variant="primary" type="submit" disabled={busy}>
                  {busy ? 'Сохранение…' : editing ? 'Сохранить' : 'Создать'}
                </Button>
                <Button type="button" onClick={() => setShowForm(false)}>
                  Отмена
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {events.length === 0 ? (
        <Empty>Событий пока нет.</Empty>
      ) : (
        <div className="grid">
          {events.map((ev) => (
            <div key={ev.event_id} className="card">
              <div className="event-card-head">
                <div className="card-title" style={{ marginBottom: 4 }}>
                  {ev.title}
                </div>
                <Badge color="yellow">{formatDateTime(ev.starts_at)}</Badge>
              </div>
              {ev.description && <p>{ev.description}</p>}
              <div className="meta-line">
                {ev.location && <>Место: {ev.location} · </>}
                {ev.ends_at && <>до {formatDateTime(ev.ends_at)} · </>}
                Создал(а): {ev.creator?.display_name ?? '—'}
              </div>
              {manage && (
                <div className="card-actions">
                  <Button variant="primary" size="sm" onClick={() => openEdit(ev)}>
                    Изменить
                  </Button>
                  <Button variant="danger" size="sm" onClick={() => handleDelete(ev)}>
                    Удалить
                  </Button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
