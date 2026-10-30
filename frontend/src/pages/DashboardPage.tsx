import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { communitiesApi } from '../api'
import { errorMessage } from '../api/client'
import type { CommunitiesResponse } from '../api/types'
import { Badge, Button, Card, Empty, Notice, Spinner } from '../components/ui'

export function DashboardPage() {
  const [data, setData] = useState<CommunitiesResponse | null>(null)
  const [error, setError] = useState<string | null>(null)

  const load = useCallback(() => {
    setError(null)
    communitiesApi
      .list()
      .then(setData)
      .catch((e) => setError(errorMessage(e)))
  }, [])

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
  if (!data) return <Spinner />

  return (
    <div>
      <h1 className="page-title">Дашборд</h1>
      <p className="page-subtitle">Обзор ваших сообществ и активности.</p>

      <div className="stat-grid">
        <div className="card">
          <div className="stat-number">{data.mine.length}</div>
          <div className="stat-label">Моих сообществ</div>
        </div>
        <div className="card">
          <div className="stat-number">{data.mine.reduce((sum, c) => sum + (c.members_count || 0), 0)}</div>
          <div className="stat-label">Всего участников в них</div>
        </div>
        <div className="card">
          <div className="stat-number">{data.discover.length}</div>
          <div className="stat-label">Доступно в каталоге</div>
        </div>
      </div>

      <div className="actions-row mb-16">
        <Link className="btn btn-primary" to="/communities/new">
          + Создать сообщество
        </Link>
        <Link className="btn" to="/communities">
          Каталог сообществ
        </Link>
      </div>

      <h2 className="section-title">Мои сообщества</h2>
      {data.mine.length === 0 ? (
        <Empty>Вы пока не состоите ни в одном сообществе. Создайте своё или найдите в каталоге.</Empty>
      ) : (
        <div className="grid">
          {data.mine.map((c) => (
            <Card
              key={c.community_id}
              title={c.name}
              actions={
                <Link className="btn btn-sm btn-primary" to={`/communities/${c.slug}`}>
                  Открыть
                </Link>
              }
            >
              <p className="meta-line">{c.description || 'Без описания'}</p>
              <div className="badge-row mt-16">
                <Badge color="blue">Участников: {c.members_count}</Badge>
                {c.is_archived && <Badge color="red">В архиве</Badge>}
                {c.my_roles.map((r) => (
                  <Badge key={r} color="yellow">
                    {r}
                  </Badge>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
