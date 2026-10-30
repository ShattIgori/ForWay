import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { communitiesApi } from '../api'
import { errorMessage } from '../api/client'
import type { JoinPolicy, Visibility } from '../api/types'
import { Button, Field, Notice } from '../components/ui'

// Простая транслитерация названия в slug
function slugify(name: string): string {
  const map: Record<string, string> = {
    а: 'a', б: 'b', в: 'v', г: 'g', д: 'd', е: 'e', ё: 'e', ж: 'zh', з: 'z', и: 'i', й: 'y',
    к: 'k', л: 'l', м: 'm', н: 'n', о: 'o', п: 'p', р: 'r', с: 's', т: 't', у: 'u', ф: 'f',
    х: 'h', ц: 'c', ч: 'ch', ш: 'sh', щ: 'sch', ъ: '', ы: 'y', ь: '', э: 'e', ю: 'yu', я: 'ya',
  }
  return name
    .toLowerCase()
    .split('')
    .map((ch) => (map[ch] !== undefined ? map[ch] : ch))
    .join('')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 48)
}

export function CommunityNewPage() {
  const navigate = useNavigate()
  const [name, setName] = useState('')
  const [slug, setSlug] = useState('')
  const [slugTouched, setSlugTouched] = useState(false)
  const [description, setDescription] = useState('')
  const [visibility, setVisibility] = useState<Visibility>('public')
  const [joinPolicy, setJoinPolicy] = useState<JoinPolicy>('open')
  const [error, setError] = useState<string | null>(null)
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)

  const handleNameChange = (value: string) => {
    setName(value)
    if (!slugTouched) setSlug(slugify(value))
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    const next: Record<string, string> = {}
    if (!name.trim()) next.name = 'Укажите название'
    if (!slug.trim()) next.slug = 'Укажите slug'
    else if (!/^[a-z0-9-]+$/.test(slug)) next.slug = 'Только латиница, цифры и дефис'
    setFieldErrors(next)
    if (Object.keys(next).length > 0) return

    setBusy(true)
    try {
      const created = await communitiesApi.create({
        name: name.trim(),
        slug,
        description: description.trim() || undefined,
        visibility,
        join_policy: joinPolicy,
      })
      navigate(`/communities/${created.slug}`)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div>
      <h1 className="page-title">Новое сообщество</h1>
      <p className="page-subtitle">
        <Link className="link-plain" to="/communities">
          ← Назад к сообществам
        </Link>
      </p>

      {error && <Notice type="error">{error}</Notice>}

      <div className="card" style={{ maxWidth: 640 }}>
        <form onSubmit={handleSubmit}>
          <Field label="Название" error={fieldErrors.name}>
            <input
              className="input"
              type="text"
              value={name}
              onChange={(e) => handleNameChange(e.target.value)}
              placeholder="Название сообщества"
            />
          </Field>
          <Field label="Slug" error={fieldErrors.slug} hint="Латиница, цифры и дефис — используется в адресе">
            <input
              className="input"
              type="text"
              value={slug}
              onChange={(e) => {
                setSlugTouched(true)
                setSlug(e.target.value)
              }}
              placeholder="moya-komanda"
            />
          </Field>
          <Field label="Описание">
            <textarea
              className="textarea"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="О чём это сообщество?"
            />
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
          <Button variant="primary" disabled={busy}>
            {busy ? 'Создание…' : 'Создать сообщество'}
          </Button>
        </form>
      </div>
    </div>
  )
}
