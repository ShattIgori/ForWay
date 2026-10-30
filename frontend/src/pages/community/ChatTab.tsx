import { useCallback, useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { communitiesApi } from '../../api'
import { errorMessage } from '../../api/client'
import type { ChatMessageDto, CommunityDetail } from '../../api/types'
import { canManage } from '../CommunityDetailPage'
import { useAuth } from '../../context/AuthContext'
import { Button, Notice } from '../../components/ui'

interface Props {
  detail: CommunityDetail
}

function mergeMessages(current: ChatMessageDto[], incoming: ChatMessageDto[]): ChatMessageDto[] {
  const map = new Map<number, ChatMessageDto>()
  for (const m of current) map.set(m.message_id, m)
  for (const m of incoming) map.set(m.message_id, m)
  return Array.from(map.values()).sort((a, b) => a.message_id - b.message_id)
}

export function ChatTab({ detail }: Props) {
  const { user } = useAuth()
  const [messages, setMessages] = useState<ChatMessageDto[]>([])
  const [loaded, setLoaded] = useState(false)
  const [text, setText] = useState('')
  const [replyTo, setReplyTo] = useState<ChatMessageDto | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [pollWarning, setPollWarning] = useState(false)
  const [busy, setBusy] = useState(false)
  const listRef = useRef<HTMLDivElement>(null)
  const messagesRef = useRef<ChatMessageDto[]>([])
  messagesRef.current = messages
  const pollFailuresRef = useRef(0)

  const moderate = canManage(detail, 'chat.moderate')

  const loadInitial = useCallback(() => {
    setError(null)
    communitiesApi
      .chatMessages(detail.community_id, 0)
      .then((list) => {
        setMessages(mergeMessages([], list))
        setLoaded(true)
      })
      .catch((e) => setError(errorMessage(e)))
  }, [detail.community_id])

  useEffect(loadInitial, [loadInitial])

  // Polling каждые 3 секунды: after_id = id последнего известного сообщения.
  // Одиночные сбои не показываем (прерывистая сеть), при серии сбоев — предупреждение.
  useEffect(() => {
    const timer = window.setInterval(() => {
      const last = messagesRef.current[messagesRef.current.length - 1]
      communitiesApi
        .chatMessages(detail.community_id, last ? last.message_id : 0)
        .then((incoming) => {
          pollFailuresRef.current = 0
          setPollWarning(false)
          if (incoming.length > 0) setMessages((prev) => mergeMessages(prev, incoming))
        })
        .catch(() => {
          pollFailuresRef.current += 1
          if (pollFailuresRef.current >= 3) setPollWarning(true)
        })
    }, 3000)
    return () => window.clearInterval(timer)
  }, [detail.community_id])

  // Автопрокрутка вниз при новых сообщениях
  useEffect(() => {
    const el = listRef.current
    if (el) el.scrollTop = el.scrollHeight
  }, [messages])

  const handleSend = async (e: FormEvent) => {
    e.preventDefault()
    const body = text.trim()
    if (!body) return
    setError(null)
    setBusy(true)
    try {
      const created = await communitiesApi.sendChatMessage(detail.community_id, {
        body,
        reply_to_id: replyTo ? replyTo.message_id : undefined,
      })
      setText('')
      setReplyTo(null)
      if (created && created.message_id) {
        setMessages((prev) => mergeMessages(prev, [created]))
      }
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const handleDelete = async (m: ChatMessageDto) => {
    if (!window.confirm('Удалить сообщение?')) return
    setError(null)
    try {
      await communitiesApi.deleteChatMessage(detail.community_id, m.message_id)
      setMessages((prev) =>
        prev.map((item) =>
          item.message_id === m.message_id ? { ...item, is_deleted: true, body: null } : item,
        ),
      )
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const findMessage = (id: number | null): ChatMessageDto | undefined =>
    id === null ? undefined : messages.find((m) => m.message_id === id)

  return (
    <div>
      {error && (
        <div style={{ marginBottom: 12 }}>
          <Notice type="error">{error}</Notice>
          <Button variant="primary" size="sm" onClick={loadInitial}>
            Повторить
          </Button>
        </div>
      )}
      {pollWarning && (
        <Notice type="plain">Не удаётся обновлять сообщения. Проверьте соединение — лента обновится автоматически.</Notice>
      )}

      <div className="chat-box">
        <div className="chat-messages" ref={listRef}>
          {!loaded && !error && <div className="spinner-box">Загрузка сообщений…</div>}
          {loaded && messages.length === 0 && <div className="empty-state">В чате пока нет сообщений. Напишите первое!</div>}
          {messages.map((m) => {
            if (m.is_deleted) {
              return (
                <div key={m.message_id} className="chat-message deleted">
                  Сообщение удалено
                </div>
              )
            }
            const mine = m.author?.user_id === user?.user_id
            const replySource = findMessage(m.reply_to_id)
            return (
              <div key={m.message_id} className={mine ? 'chat-message mine' : 'chat-message'}>
                {m.reply_to_id && (
                  <div className="chat-reply-quote">
                    ↪ {replySource
                      ? `${replySource.author?.display_name ?? 'Неизвестный'}: ${(replySource.body ?? '').slice(0, 60)}`
                      : `Ответ на сообщение #${m.reply_to_id}`}
                  </div>
                )}
                <div className="chat-message-head">
                  <span className="chat-message-author">{m.author?.display_name ?? 'Неизвестный пользователь'}</span>
                  <span className="chat-message-time">{new Date(m.created_at).toLocaleString('ru-RU')}</span>
                </div>
                <div className="chat-message-body">{m.body}</div>
                <div className="chat-message-actions">
                  <Button variant="ghost" size="sm" onClick={() => setReplyTo(m)}>
                    Ответить
                  </Button>
                  {(mine || moderate) && (
                    <Button variant="danger" size="sm" onClick={() => void handleDelete(m)}>
                      Удалить
                    </Button>
                  )}
                </div>
              </div>
            )
          })}
        </div>

        {replyTo && (
          <div className="chat-reply-bar">
            <span>
              Ответ на: {(replyTo.body ?? '').slice(0, 80) || `сообщение #${replyTo.message_id}`}
            </span>
            <button type="button" className="link-plain" style={{ background: 'none', border: 'none', cursor: 'pointer' }} onClick={() => setReplyTo(null)}>
              Отмена
            </button>
          </div>
        )}

        <form className="chat-input-row" onSubmit={handleSend}>
          <input
            className="input"
            type="text"
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder="Сообщение…"
          />
          <Button variant="primary" type="submit" disabled={busy || !text.trim()}>
            {busy ? '…' : 'Отправить'}
          </Button>
        </form>
      </div>
    </div>
  )
}
