import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { authApi } from '../api'
import { errorMessage } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { Badge, Button, Card, Field, Notice, Spinner, formatDateTime } from '../components/ui'

function validatePassword(password: string): string | null {
  if (!password) return 'Укажите новый пароль'
  if (password.length < 8) return 'Пароль должен быть не короче 8 символов'
  if (!/[A-Za-zА-Яа-я]/.test(password) || !/\d/.test(password)) return 'Пароль должен содержать букву и цифру'
  return null
}

export function ProfilePage() {
  const { user, refreshUser } = useAuth()

  // форма профиля
  const [displayName, setDisplayName] = useState(user?.display_name ?? '')
  const [avatarUrl, setAvatarUrl] = useState(user?.avatar_url ?? '')
  const [avatarError, setAvatarError] = useState(false)
  const [profileError, setProfileError] = useState<string | null>(null)
  const [profileNotice, setProfileNotice] = useState<string | null>(null)
  const [profileBusy, setProfileBusy] = useState(false)
  const [profileErrors, setProfileErrors] = useState<Record<string, string>>({})

  // форма смены пароля
  const [currentPassword, setCurrentPassword] = useState('')
  const [newPassword, setNewPassword] = useState('')
  const [repeatPassword, setRepeatPassword] = useState('')
  const [passwordError, setPasswordError] = useState<string | null>(null)
  const [passwordNotice, setPasswordNotice] = useState<string | null>(null)
  const [passwordBusy, setPasswordBusy] = useState(false)
  const [passwordErrors, setPasswordErrors] = useState<Record<string, string>>({})

  if (!user) return <Spinner />

  const handleProfileSave = async (e: FormEvent) => {
    e.preventDefault()
    setProfileError(null)
    setProfileNotice(null)
    const next: Record<string, string> = {}
    const name = displayName.trim()
    if (name.length < 1 || name.length > 100) next.displayName = 'Имя должно быть от 1 до 100 символов'
    const avatar = avatarUrl.trim()
    if (avatar.length > 500) next.avatarUrl = 'Ссылка на аватар не длиннее 500 символов'
    else if (avatar) {
      try {
        new URL(avatar)
      } catch {
        next.avatarUrl = 'Некорректная ссылка на аватар'
      }
    }
    setProfileErrors(next)
    if (Object.keys(next).length > 0) return

    setProfileBusy(true)
    try {
      // пустой avatar_url не отправляем — сервер мог бы отклонить пустую строку;
      // очистка аватара в этой версии не предусмотрена
      await authApi.updateMe(avatar ? { display_name: name, avatar_url: avatar } : { display_name: name })
      await refreshUser()
      setAvatarError(false)
      setProfileNotice('Профиль сохранён.')
    } catch (err) {
      setProfileError(errorMessage(err))
    } finally {
      setProfileBusy(false)
    }
  }

  const handlePasswordChange = async (e: FormEvent) => {
    e.preventDefault()
    setPasswordError(null)
    setPasswordNotice(null)
    const next: Record<string, string> = {}
    if (!currentPassword) next.currentPassword = 'Введите текущий пароль'
    const invalid = validatePassword(newPassword)
    if (invalid) next.newPassword = invalid
    if (repeatPassword !== newPassword) next.repeatPassword = 'Пароли не совпадают'
    setPasswordErrors(next)
    if (Object.keys(next).length > 0) return

    setPasswordBusy(true)
    try {
      const res = await authApi.changePassword({ current_password: currentPassword, new_password: newPassword })
      setPasswordNotice(res.message || 'Пароль изменён.')
      setCurrentPassword('')
      setNewPassword('')
      setRepeatPassword('')
    } catch (err) {
      setPasswordError(errorMessage(err))
    } finally {
      setPasswordBusy(false)
    }
  }

  return (
    <div>
      <h1 className="page-title">Мой профиль</h1>
      <p className="page-subtitle">
        <Link className="link-plain" to="/dashboard">
          ← На дашборд
        </Link>
      </p>

      <div className="grid">
        <Card title="Личные данные">
          {profileError && <Notice type="error">{profileError}</Notice>}
          {profileNotice && <Notice type="success">{profileNotice}</Notice>}
          <form onSubmit={handleProfileSave}>
            <Field label="Email" hint="Email изменить нельзя">
              <input className="input" type="email" value={user.email} readOnly style={{ background: 'var(--bg-soft)' }} />
            </Field>
            <Field label="Отображаемое имя" error={profileErrors.displayName}>
              <input
                className="input"
                type="text"
                value={displayName}
                maxLength={100}
                onChange={(e) => setDisplayName(e.target.value)}
              />
            </Field>
            <Field label="Ссылка на аватар" error={profileErrors.avatarUrl} hint="Необязательно, не длиннее 500 символов">
              <input
                className="input"
                type="url"
                value={avatarUrl}
                onChange={(e) => {
                  setAvatarUrl(e.target.value)
                  setAvatarError(false)
                }}
                placeholder="https://example.com/avatar.png"
              />
            </Field>
            {avatarUrl.trim() && !avatarError && (
              <div className="mb-16">
                <img
                  src={avatarUrl.trim()}
                  alt="Предпросмотр аватара"
                  style={{ width: 72, height: 72, objectFit: 'cover', border: 'var(--border)', borderRadius: 12, boxShadow: 'var(--shadow)' }}
                  onError={() => setAvatarError(true)}
                />
              </div>
            )}
            {avatarError && <Notice type="error">Не удалось загрузить картинку по этой ссылке.</Notice>}
            <div className="meta-line mb-16">Дата регистрации: {formatDateTime(user.created_at)}</div>
            <Button variant="primary" type="submit" disabled={profileBusy}>
              {profileBusy ? 'Сохранение…' : 'Сохранить'}
            </Button>
          </form>
        </Card>

        <div style={{ display: 'flex', flexDirection: 'column', gap: 20 }}>
          <Card title="Смена пароля">
            {passwordError && <Notice type="error">{passwordError}</Notice>}
            {passwordNotice && <Notice type="success">{passwordNotice}</Notice>}
            <form onSubmit={handlePasswordChange}>
              <Field label="Текущий пароль" error={passwordErrors.currentPassword}>
                <input
                  className="input"
                  type="password"
                  autoComplete="current-password"
                  value={currentPassword}
                  onChange={(e) => setCurrentPassword(e.target.value)}
                />
              </Field>
              <Field label="Новый пароль" error={passwordErrors.newPassword} hint="Минимум 8 символов, буква и цифра">
                <input
                  className="input"
                  type="password"
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                />
              </Field>
              <Field label="Повторите новый пароль" error={passwordErrors.repeatPassword}>
                <input
                  className="input"
                  type="password"
                  autoComplete="new-password"
                  value={repeatPassword}
                  onChange={(e) => setRepeatPassword(e.target.value)}
                />
              </Field>
              <Button variant="primary" type="submit" disabled={passwordBusy}>
                {passwordBusy ? 'Смена…' : 'Сменить пароль'}
              </Button>
            </form>
          </Card>

          <Card title="Двухфакторная аутентификация">
            <div className="badge-row mb-16">
              {user.two_factor_enabled ? <Badge color="green">Включена</Badge> : <Badge color="red">Выключена</Badge>}
            </div>
            <p className="meta-line" style={{ marginTop: 0 }}>
              Настройка 2FA сейчас доступна только через API: POST /api/auth/2fa/setup, POST /api/auth/2fa/enable и
              POST /api/auth/2fa/disable. После включения вход будет требовать код из приложения аутентификации или
              резервный код.
            </p>
          </Card>
        </div>
      </div>
    </div>
  )
}
