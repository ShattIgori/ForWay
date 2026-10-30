import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { communitiesApi } from '../api'
import { errorMessage } from '../api/client'
import type { CommunitiesResponse } from '../api/types'
import { Badge, Button, Card, Empty, Notice, Spinner } from '../components/ui'

export function CommunitiesPage() {
  const [data, setData] = useState<CommunitiesResponse | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)

  const load = useCallback(() => {
    communitiesApi
      .list()
      .then(setData)
      .catch((e) => setError(errorMessage(e)))
  }, [])

  useEffect(load, [load])

  const handleJoin = async (communityId: number, joinPolicy: string) => {
    setError(null)
    setNotice(null)
    setBusyId(communityId)
    try {
      await communitiesApi.join(communityId)
      setNotice(
        joinPolicy === 'open'
          ? 'Вы вступили в сообщество!'
          : 'Заявка на вступление подана. Ожидайте одобрения.',
      )
      load()
    } catch (e) {
      setError(errorMessage(e))
    } finally {
      setBusyId(null)
    }
  }

  if (error && !data) {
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
      <h1 className="page-title">Сообщества</h1>
      <p className="page-subtitle">Мои сообщества и публичный каталог.</p>

      {error && <Notice type="error">{error}</Notice>}
      {notice && <Notice type="success">{notice}</Notice>}

      <div className="actions-row mb-16">
        <Link className="btn btn-primary" to="/communities/new">
          + Создать сообщество
        </Link>
      </div>

      <h2 className="section-title">Мои сообщества</h2>
      {data.mine.length === 0 ? (
        <Empty>Вы пока не состоите ни в одном сообществе.</Empty>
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

      <h2 className="section-title">Каталог — публичные сообщества</h2>
      {data.discover.length === 0 ? (
        <Empty>В каталоге пока нет доступных сообществ.</Empty>
      ) : (
        <div className="grid">
          {data.discover.map((c) => (
            <Card
              key={c.community_id}
              title={c.name}
              actions={
                c.is_member ? (
                  <>
                    <Badge color="green">Вы участник</Badge>
                    <Link className="btn btn-sm" to={`/communities/${c.slug}`}>
                      Открыть
                    </Link>
                  </>
                ) : (
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={busyId === c.community_id}
                    onClick={() => void handleJoin(c.community_id, c.join_policy)}
                  >
                    {busyId === c.community_id ? 'Отправка…' : c.join_policy === 'open' ? 'Вступить' : 'Подать заявку'}
                  </Button>
                )
              }
            >
              <p className="meta-line">{c.description || 'Без описания'}</p>
              <div className="badge-row mt-16">
                <Badge color="blue">Участников: {c.members_count}</Badge>
                {c.join_policy === 'open' ? (
                  <Badge color="green">Открытое</Badge>
                ) : c.join_policy === 'request' ? (
                  <Badge color="orange">По заявке</Badge>
                ) : (
                  <Badge color="pink">По приглашению</Badge>
                )}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  )
}
