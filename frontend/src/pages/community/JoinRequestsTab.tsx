import { useCallback, useEffect, useState } from 'react'
import { communitiesApi } from '../../api'
import { errorMessage } from '../../api/client'
import type { CommunityDetail, JoinRequestDto } from '../../api/types'
import { Button, Empty, Notice, Spinner, formatDateTime } from '../../components/ui'

interface Props {
  detail: CommunityDetail
}

export function JoinRequestsTab({ detail }: Props) {
  const [requests, setRequests] = useState<JoinRequestDto[] | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busyId, setBusyId] = useState<number | null>(null)

  const load = useCallback(() => {
    communitiesApi
      .joinRequests(detail.community_id)
      .then(setRequests)
      .catch((e) => setError(errorMessage(e)))
  }, [detail.community_id])

  useEffect(load, [load])

  const handle = (request: JoinRequestDto, action: 'approve' | 'reject') => {
    setError(null)
    setNotice(null)
    setBusyId(request.request_id)
    const fn = action === 'approve' ? communitiesApi.approveJoinRequest : communitiesApi.rejectJoinRequest
    fn(detail.community_id, request.request_id)
      .then(() => {
        setNotice(action === 'approve' ? 'Заявка одобрена.' : 'Заявка отклонена.')
        load()
      })
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setBusyId(null))
  }

  if (!requests) {
    return error ? (
      <div>
        <Notice type="error">{error}</Notice>
        <Button variant="primary" size="sm" onClick={load}>
          Повторить
        </Button>
      </div>
    ) : (
      <Spinner />
    )
  }

  return (
    <div>
      {error && (
        <div style={{ marginBottom: 12 }}>
          <Notice type="error">{error}</Notice>
          <Button variant="primary" size="sm" onClick={load}>
            Повторить
          </Button>
        </div>
      )}
      {notice && <Notice type="success">{notice}</Notice>}

      {requests.length === 0 ? (
        <Empty>Ожидающих заявок нет.</Empty>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Пользователь</th>
                <th>Сообщение</th>
                <th>Подана</th>
                <th>Действия</th>
              </tr>
            </thead>
            <tbody>
              {requests.map((r) => (
                <tr key={r.request_id}>
                  <td>
                    <strong>{r.display_name}</strong>
                  </td>
                  <td>{r.message || '—'}</td>
                  <td>{formatDateTime(r.created_at)}</td>
                  <td>
                    <div className="actions-row">
                      <Button
                        variant="green"
                        size="sm"
                        disabled={busyId === r.request_id}
                        onClick={() => handle(r, 'approve')}
                      >
                        Одобрить
                      </Button>
                      <Button
                        variant="danger"
                        size="sm"
                        disabled={busyId === r.request_id}
                        onClick={() => handle(r, 'reject')}
                      >
                        Отклонить
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
