import { useState } from 'react'
import type { FormEvent } from 'react'
import { communitiesApi } from '../../api'
import { apiDownload } from '../../api/client'
import type { CommunityDetail, ExportFormat, ExportType } from '../../api/types'
import { Button, Field, Notice } from '../../components/ui'

const TYPE_OPTIONS: { value: ExportType; label: string }[] = [
  { value: 'tasks', label: 'Задачи' },
  { value: 'activity', label: 'Активность' },
  { value: 'members', label: 'Участники' },
  { value: 'health', label: 'Здоровье' },
]

const FORMAT_OPTIONS: { value: ExportFormat; label: string }[] = [
  { value: 'csv', label: 'CSV' },
  { value: 'xlsx', label: 'XLSX' },
]

interface Props {
  detail: CommunityDetail
}

export function ExportTab({ detail }: Props) {
  const [type, setType] = useState<ExportType>('tasks')
  const [format, setFormat] = useState<ExportFormat>('csv')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setNotice(null)
    setBusy(true)
    try {
      const path = communitiesApi.exportPath(detail.community_id, type, format)
      const { blob, filename } = await apiDownload(path, `export-${type}.${format}`)
      const url = URL.createObjectURL(blob)
      const a = document.createElement('a')
      a.href = url
      a.download = filename
      document.body.appendChild(a)
      a.click()
      a.remove()
      URL.revokeObjectURL(url)
      setNotice('Файл скачан.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Не удалось скачать файл')
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="card" style={{ maxWidth: 520 }}>
      <div className="card-title">Экспорт данных сообщества</div>
      {error && <Notice type="error">{error}</Notice>}
      {notice && <Notice type="success">{notice}</Notice>}
      <form onSubmit={handleSubmit}>
        <Field label="Что экспортировать">
          <select className="select" value={type} onChange={(e) => setType(e.target.value as ExportType)}>
            {TYPE_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Формат файла">
          <select className="select" value={format} onChange={(e) => setFormat(e.target.value as ExportFormat)}>
            {FORMAT_OPTIONS.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </Field>
        <Button variant="primary" type="submit" disabled={busy}>
          {busy ? 'Подготовка файла…' : 'Скачать файл'}
        </Button>
      </form>
      <p className="meta-line mt-16">
        Файл формируется на сервере и скачивается через браузер (fetch → blob). Токен передаётся в заголовке Authorization, в URL он не попадает.
      </p>
    </div>
  )
}
