import { useState } from 'react'
import type { FormEvent } from 'react'
import { communitiesApi } from '../../api'
import { errorMessage } from '../../api/client'
import type { CommunityDetail, JoinPolicy, Visibility } from '../../api/types'
import { PERMISSION_LABELS, ROLE_LABELS } from '../../api/types'
import { canManage } from '../CommunityDetailPage'
import { Badge, Button, Card, Field, Notice, capitalize } from '../../components/ui'

interface Props {
  detail: CommunityDetail
  onChanged: () => void
}

export function OverviewTab({ detail, onChanged }: Props) {
  const [name, setName] = useState(detail.name)
  const [slug, setSlug] = useState(detail.slug)
  const [description, setDescription] = useState(detail.description ?? '')
  const [visibility, setVisibility] = useState<Visibility>(detail.visibility)
  const [joinPolicy, setJoinPolicy] = useState<JoinPolicy>(detail.join_policy)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const manage = canManage(detail, 'community.manage')

  const handleSave = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setNotice(null)
    setBusy(true)
    try {
      await communitiesApi.update(detail.community_id, {
        name: name.trim(),
        slug: slug.trim(),
        description: description.trim(),
        visibility,
        join_policy: joinPolicy,
      })
      setNotice('Настройки сохранены.')
      onChanged()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const handleArchive = async (archive: boolean) => {
    if (!window.confirm(archive ? 'Архивировать сообщество?' : 'Разархивировать сообщество?')) return
    setError(null)
    setNotice(null)
    setBusy(true)
    try {
      if (archive) await communitiesApi.archive(detail.community_id)
      else await communitiesApi.unarchive(detail.community_id)
      setNotice(archive ? 'Сообщество архивировано.' : 'Сообщество разархивировано.')
      onChanged()
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="grid">
      <Card title="Описание">
        <p>{detail.description || 'Описание не задано.'}</p>
        <div className="mt-16">
          <span className="meta-line">Создано: {new Date(detail.created_at).toLocaleDateString('ru-RU')}</span>
        </div>
      </Card>

      <Card title="Мои роли и права">
        <div className="badge-row" style={{ marginBottom: 12 }}>
          {detail.my_roles.length === 0 && <Badge>Нет ролей</Badge>}
          {detail.my_roles.map((r) => (
            <Badge key={r} color="yellow" title={ROLE_LABELS[r]}>
              {ROLE_LABELS[r] ?? capitalize(r)}
            </Badge>
          ))}
        </div>
        <div className="badge-row">
          {detail.my_permissions.length === 0 && <span className="meta-line">Нет особых прав</span>}
          {detail.my_permissions.map((p) => (
            <Badge key={p} color="green" title={p}>
              {PERMISSION_LABELS[p] ?? p}
            </Badge>
          ))}
        </div>
      </Card>

      {manage && (
        <Card title="Настройки">
          {error && <Notice type="error">{error}</Notice>}
          {notice && <Notice type="success">{notice}</Notice>}
          <form onSubmit={handleSave}>
            <Field label="Название">
              <input className="input" type="text" value={name} onChange={(e) => setName(e.target.value)} />
            </Field>
            <Field label="Slug">
              <input className="input" type="text" value={slug} onChange={(e) => setSlug(e.target.value)} />
            </Field>
            <Field label="Описание">
              <textarea className="textarea" value={description} onChange={(e) => setDescription(e.target.value)} />
            </Field>
            <div className="form-row">
              <Field label="Видимость">
                <select className="select" value={visibility} onChange={(e) => setVisibility(e.target.value as Visibility)}>
                  <option value="public">Публичное</option>
                  <option value="private">Закрытое</option>
                </select>
              </Field>
              <Field label="Политика вступления">
                <select className="select" value={joinPolicy} onChange={(e) => setJoinPolicy(e.target.value as JoinPolicy)}>
                  <option value="open">Открытое</option>
                  <option value="request">По заявке</option>
                  <option value="invite">По приглашению</option>
                </select>
              </Field>
            </div>
            <div className="actions-row">
              <Button variant="primary" type="submit" disabled={busy}>
                {busy ? 'Сохранение…' : 'Сохранить'}
              </Button>
              <Button type="button" variant={detail.is_archived ? 'green' : 'danger'} disabled={busy} onClick={() => void handleArchive(!detail.is_archived)}>
                {detail.is_archived ? 'Разархивировать' : 'Архивировать'}
              </Button>
            </div>
          </form>
        </Card>
      )}
    </div>
  )
}
