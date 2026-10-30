import { useCallback, useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { communitiesApi } from '../api'
import { errorMessage } from '../api/client'
import type { CommunityDetail } from '../api/types'
import { Badge, Notice, Spinner } from '../components/ui'
import { ActivityTab } from './community/ActivityTab'
import { AnalyticsTab } from './community/AnalyticsTab'
import { ChatTab } from './community/ChatTab'
import { EventsTab } from './community/EventsTab'
import { ExportTab } from './community/ExportTab'
import { IdeasTab } from './community/IdeasTab'
import { JoinRequestsTab } from './community/JoinRequestsTab'
import { MembersTab } from './community/MembersTab'
import { OverviewTab } from './community/OverviewTab'
import { ProjectsTab } from './community/ProjectsTab'

type TabId =
  | 'overview'
  | 'projects'
  | 'members'
  | 'requests'
  | 'chat'
  | 'events'
  | 'ideas'
  | 'analytics'
  | 'export'
  | 'activity'

export function canManage(detail: CommunityDetail, permission: string): boolean {
  return detail.my_permissions.includes(permission)
}

export function CommunityDetailPage() {
  const { slug } = useParams<{ slug: string }>()
  const [detail, setDetail] = useState<CommunityDetail | null>(null)
  const [status, setStatus] = useState<'loading' | 'not-found' | 'error' | 'ready'>('loading')
  const [error, setError] = useState<string | null>(null)
  const [tab, setTab] = useState<TabId>('overview')
  const [retryKey, setRetryKey] = useState(0)

  const loadDetail = useCallback(async (communityId: number) => {
    try {
      const d = await communitiesApi.detail(communityId)
      setDetail(d)
      setStatus('ready')
    } catch (e) {
      setError(errorMessage(e))
      setStatus('error')
    }
  }, [])

  useEffect(() => {
    if (!slug) {
      setStatus('not-found')
      return
    }
    let cancelled = false
    setStatus('loading')
    communitiesApi
      .list()
      .then(async (lists) => {
        if (cancelled) return
        const found =
          lists.mine.find((c) => c.slug === slug) ?? lists.discover.find((c) => c.slug === slug)
        if (!found) {
          setStatus('not-found')
          return
        }
        await loadDetail(found.community_id)
      })
      .catch((e) => {
        if (cancelled) return
        setError(errorMessage(e))
        setStatus('error')
      })
    return () => {
      cancelled = true
    }
  }, [slug, loadDetail, retryKey])

  if (status === 'loading') return <Spinner />
  if (status === 'not-found') {
    return (
      <div className="empty-state">
        <p style={{ marginBottom: 16 }}>Сообщество не найдено.</p>
        <Link className="btn btn-primary" to="/communities">
          К каталогу сообществ
        </Link>
      </div>
    )
  }
  if (status === 'error' || !detail) {
    return (
      <div>
        <Notice type="error">{error ?? 'Не удалось загрузить сообщество'}</Notice>
        <div className="actions-row">
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => {
              setError(null)
              setStatus('loading')
              setRetryKey((k) => k + 1)
            }}
          >
            Повторить
          </button>
          <Link className="btn" to="/communities">
            ← К сообществам
          </Link>
        </div>
      </div>
    )
  }

  const tabs: { id: TabId; label: string }[] = [
    { id: 'overview', label: 'Обзор' },
    { id: 'projects', label: 'Проекты' },
    { id: 'members', label: 'Участники' },
    { id: 'requests', label: 'Заявки' },
    { id: 'chat', label: 'Чат' },
    { id: 'events', label: 'События' },
    { id: 'ideas', label: 'Идеи' },
    { id: 'analytics', label: 'Аналитика' },
    { id: 'export', label: 'Экспорт' },
    { id: 'activity', label: 'Активность' },
  ]

  const visibleTabs = tabs.filter((t) => {
    if (t.id === 'requests') return canManage(detail, 'members.manage')
    if (t.id === 'analytics') return canManage(detail, 'analytics.view')
    if (t.id === 'export') return canManage(detail, 'data.export')
    return true
  })

  const activeTab = visibleTabs.some((t) => t.id === tab) ? tab : 'overview'

  return (
    <div>
      <h1 className="page-title">{detail.name}</h1>
      <p className="page-subtitle">
        <Link className="link-plain" to="/communities">
          ← Сообщества
        </Link>{' '}
        · {detail.slug}
      </p>

      <div className="badge-row mb-16">
        <Badge color={detail.visibility === 'public' ? 'green' : 'pink'}>
          {detail.visibility === 'public' ? 'Публичное' : 'Закрытое'}
        </Badge>
        <Badge color="blue">
          {detail.join_policy === 'open' ? 'Открытое вступление' : detail.join_policy === 'request' ? 'По заявке' : 'По приглашению'}
        </Badge>
        {detail.is_archived && <Badge color="red">В архиве</Badge>}
        {detail.my_roles.map((r) => (
          <Badge key={r} color="yellow">
            {r}
          </Badge>
        ))}
      </div>

      <div className="tabs">
        {visibleTabs.map((t) => (
          <button
            key={t.id}
            type="button"
            className={t.id === activeTab ? 'tab active' : 'tab'}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {activeTab === 'overview' && <OverviewTab detail={detail} onChanged={() => void loadDetail(detail.community_id)} />}
      {activeTab === 'projects' && <ProjectsTab detail={detail} />}
      {activeTab === 'members' && <MembersTab detail={detail} />}
      {activeTab === 'requests' && <JoinRequestsTab detail={detail} />}
      {activeTab === 'chat' && <ChatTab detail={detail} />}
      {activeTab === 'events' && <EventsTab detail={detail} />}
      {activeTab === 'ideas' && <IdeasTab detail={detail} />}
      {activeTab === 'analytics' && <AnalyticsTab detail={detail} />}
      {activeTab === 'export' && <ExportTab detail={detail} />}
      {activeTab === 'activity' && <ActivityTab detail={detail} />}
    </div>
  )
}
