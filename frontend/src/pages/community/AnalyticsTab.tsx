import { useCallback, useEffect, useState } from 'react'
import { ArcElement, BarElement, CategoryScale, Chart as ChartJS, Legend, LinearScale, Tooltip } from 'chart.js'
import { Bar, Doughnut } from 'react-chartjs-2'
import { communitiesApi, projectsApi } from '../../api'
import { errorMessage } from '../../api/client'
import type { CommunityDetail, HealthResponse, ProgressRow, SegmentRow, TaskStatus } from '../../api/types'
import { TASK_STATUS_LABELS } from '../../api/types'
import { Badge, Button, Card, Notice, Spinner, formatDateTime } from '../../components/ui'

ChartJS.register(ArcElement, BarElement, CategoryScale, LinearScale, Legend, Tooltip)

const STATUS_ORDER: TaskStatus[] = ['todo', 'in_progress', 'review', 'done']
const STATUS_COLORS: Record<TaskStatus, string> = {
  todo: '#ffd02f',
  in_progress: '#ff90e8',
  review: '#ffa502',
  done: '#23c552',
}

function sharePercent(value: number): number {
  if (value <= 1) return Math.round(value * 100)
  return Math.round(value)
}

function shareColor(value: number): string {
  const p = sharePercent(value)
  if (p >= 70) return 'var(--green)'
  if (p >= 40) return 'var(--orange)'
  return 'var(--red)'
}

function churnColor(risk: string): 'red' | 'orange' | 'green' {
  const v = risk.toLowerCase()
  if (v.includes('high') || v.includes('высок') || v.includes('критич')) return 'red'
  if (v.includes('med') || v.includes('средн')) return 'orange'
  return 'green'
}

interface Props {
  detail: CommunityDetail
}

export function AnalyticsTab({ detail }: Props) {
  const [health, setHealth] = useState<HealthResponse | null>(null)
  const [progress, setProgress] = useState<ProgressRow[] | null>(null)
  const [segments, setSegments] = useState<SegmentRow[] | null>(null)
  const [tasksByStatus, setTasksByStatus] = useState<Record<string, number> | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [warning, setWarning] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  const load = useCallback(() => {
    setError(null)
    setWarning(null)
    Promise.all([
      communitiesApi.health(detail.community_id),
      communitiesApi.progress(detail.community_id),
      communitiesApi.segments(detail.community_id),
      communitiesApi.projects(detail.community_id),
    ])
      .then(async ([h, p, s, projects]) => {
        setHealth(h)
        setProgress(p)
        setSegments(s)
        const counts: Record<string, number> = {}
        let failedProjects = 0
        const taskLists = await Promise.all(
          projects.map((proj) =>
            projectsApi.tasks(proj.project_id).catch(() => {
              failedProjects += 1
              return []
            }),
          ),
        )
        for (const list of taskLists) {
          for (const t of list) counts[t.status] = (counts[t.status] ?? 0) + 1
        }
        setTasksByStatus(counts)
        if (failedProjects > 0) {
          setWarning(
            `Задачи ${failedProjects} ${failedProjects === 1 ? 'проекта не' : 'проектов не'} удалось загрузить — график «Задачи по статусам» неполный.`,
          )
        }
      })
      .catch((e) => setError(errorMessage(e)))
  }, [detail.community_id])

  useEffect(load, [load])

  const handleRecalc = () => {
    setError(null)
    setNotice(null)
    setBusy(true)
    communitiesApi
      .recalcHealth(detail.community_id)
      .then(() => {
        setNotice('Индекс здоровья пересчитан.')
        load()
      })
      .catch((e) => setError(errorMessage(e)))
      .finally(() => setBusy(false))
  }

  if (!health || !progress || !segments || !tasksByStatus) {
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

  const latest = health.latest
  const shares: { key: string; label: string; value: number }[] = latest
    ? [
        { key: 'active', label: 'A — Доля активных', value: latest.active_share },
        { key: 'ontime', label: 'T — Своевременность', value: latest.ontime_share },
        { key: 'engagement', label: 'E — Вовлечённость', value: latest.engagement_share },
        { key: 'retention', label: 'R — Удержание', value: latest.retention_share },
      ]
    : []

  const doughnutData = {
    labels: STATUS_ORDER.map((s) => TASK_STATUS_LABELS[s]),
    datasets: [
      {
        data: STATUS_ORDER.map((s) => tasksByStatus[s] ?? 0),
        backgroundColor: STATUS_ORDER.map((s) => STATUS_COLORS[s]),
        borderColor: '#000000',
        borderWidth: 2,
      },
    ],
  }

  const barData = {
    labels: progress.map((p) => p.project),
    datasets: [
      {
        label: 'Выполнено, %',
        data: progress.map((p) => p.done_percent),
        backgroundColor: '#ff90e8',
        borderColor: '#000000',
        borderWidth: 2,
      },
    ],
  }

  return (
    <div>
      {error && <Notice type="error">{error}</Notice>}
      {warning && <Notice type="plain">{warning}</Notice>}
      {notice && <Notice type="success">{notice}</Notice>}

      <div className="actions-row mb-16">
        <Button variant="primary" onClick={handleRecalc} disabled={busy}>
          {busy ? 'Пересчёт…' : 'Пересчитать индекс здоровья'}
        </Button>
      </div>

      <div className="stat-grid">
        <div className="card" style={{ textAlign: 'center' }}>
          <div className="stat-label">Индекс здоровья</div>
          <div className="stat-number">{latest ? sharePercent(latest.health_index) : '—'}</div>
          {latest && <Badge color="green">рассчитан {formatDateTime(latest.calculated_at)}</Badge>}
        </div>
        {shares.map((s) => (
          <div className="card" key={s.key}>
            <div className="stat-label">{s.label}</div>
            <div className="stat-number" style={{ fontSize: '1.8rem' }}>
              {sharePercent(s.value)}%
            </div>
            <div className="progress-track mt-16">
              <div
                className="progress-fill"
                style={{ width: `${Math.min(100, sharePercent(s.value))}%`, background: shareColor(s.value) }}
              />
            </div>
          </div>
        ))}
      </div>

      {!latest && <Notice type="plain">Индекс здоровья ещё не рассчитывался. Нажмите «Пересчитать индекс здоровья».</Notice>}

      <div className="grid">
        <Card title="Задачи по статусам">
          <div className="chart-box">
            <Doughnut data={doughnutData} />
          </div>
        </Card>

        <Card title="Прогресс проектов">
          {progress.length === 0 ? (
            <div className="empty-state">Проектов пока нет.</div>
          ) : (
            <div className="chart-box-tall">
              <Bar
                data={barData}
                options={{
                  scales: { y: { beginAtZero: true, max: 100 } },
                  plugins: { legend: { display: false } },
                }}
              />
            </div>
          )}
        </Card>
      </div>

      {health.history.length > 0 && (
        <div className="mt-24">
          <h2 className="section-title">История расчётов</h2>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Рассчитан</th>
                  <th>Период</th>
                  <th>ИЗ</th>
                  <th>Участников</th>
                  <th>A</th>
                  <th>T</th>
                  <th>E</th>
                  <th>R</th>
                </tr>
              </thead>
              <tbody>
                {[...health.history]
                  .sort((a, b) => new Date(b.calculated_at).getTime() - new Date(a.calculated_at).getTime())
                  .map((m) => (
                    <tr key={m.metric_id}>
                      <td>{formatDateTime(m.calculated_at)}</td>
                      <td>
                        {formatDateTime(m.period_start)} — {formatDateTime(m.period_end)}
                      </td>
                      <td>
                        <strong>{sharePercent(m.health_index)}</strong>
                      </td>
                      <td>{m.members_total}</td>
                      <td>{sharePercent(m.active_share)}%</td>
                      <td>{sharePercent(m.ontime_share)}%</td>
                      <td>{sharePercent(m.engagement_share)}%</td>
                      <td>{sharePercent(m.retention_share)}%</td>
                    </tr>
                  ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      <div className="mt-24">
        <h2 className="section-title">Сегментация участников</h2>
        {segments.length === 0 ? (
          <div className="empty-state">Данных по сегментам пока нет.</div>
        ) : (
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Участник</th>
                  <th>Сегмент</th>
                  <th>Активность (тек./пред.)</th>
                  <th>Последняя активность</th>
                  <th>Риск оттока</th>
                </tr>
              </thead>
              <tbody>
                {segments.map((s) => (
                  <tr key={s.user_id}>
                    <td>
                      <strong>{s.display_name}</strong>
                    </td>
                    <td>
                      <Badge color="blue">{s.segment}</Badge>
                    </td>
                    <td>
                      {s.days_cur} / {s.days_prev} дн.
                    </td>
                    <td>{formatDateTime(s.last_activity)}</td>
                    <td>
                      <Badge color={churnColor(s.churn_risk)}>{s.churn_risk}</Badge>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  )
}
