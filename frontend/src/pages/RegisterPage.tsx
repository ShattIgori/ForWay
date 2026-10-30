import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { authApi } from '../api'
import { errorMessage } from '../api/client'
import { useAuth } from '../context/AuthContext'
import { Button, Field, Notice } from '../components/ui'

export function RegisterPage() {
  const navigate = useNavigate()
  const { user } = useAuth()

  const [email, setEmail] = useState('')
  const [displayName, setDisplayName] = useState('')
  const [password, setPassword] = useState('')
  const [password2, setPassword2] = useState('')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  if (user) {
    return <Navigate to="/dashboard" replace />
  }

  const validate = (): boolean => {
    const next: Record<string, string> = {}
    if (!email.trim()) next.email = 'Укажите email'
    else if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())) next.email = 'Некорректный email'
    if (!displayName.trim()) next.displayName = 'Укажите отображаемое имя'
    if (!password) next.password = 'Укажите пароль'
    else if (password.length < 8) next.password = 'Пароль должен быть не короче 8 символов'
    else if (!/[A-Za-zА-Яа-я]/.test(password) || !/\d/.test(password))
      next.password = 'Пароль должен содержать букву и цифру'
    if (password2 !== password) next.password2 = 'Пароли не совпадают'
    setErrors(next)
    return Object.keys(next).length === 0
  }

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    if (!validate()) return
    setBusy(true)
    try {
      await authApi.register({ email: email.trim(), password, display_name: displayName.trim() })
      navigate('/login', { state: { message: 'Регистрация прошла успешно. Теперь войдите.' } })
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="card auth-card">
        <div className="auth-logo">
          <span className="navbar-logo-mark">F</span>
          ForWay
        </div>
        <h1 className="card-title">Регистрация</h1>

        {error && <Notice type="error">{error}</Notice>}

        <form onSubmit={handleSubmit}>
          <Field label="Email" error={errors.email}>
            <input
              className="input"
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="you@example.com"
            />
          </Field>
          <Field label="Отображаемое имя" error={errors.displayName}>
            <input
              className="input"
              type="text"
              autoComplete="name"
              value={displayName}
              onChange={(e) => setDisplayName(e.target.value)}
              placeholder="Иван Иванов"
            />
          </Field>
          <Field label="Пароль" error={errors.password} hint="Минимум 8 символов, буква и цифра">
            <input
              className="input"
              type="password"
              autoComplete="new-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="••••••••"
            />
          </Field>
          <Field label="Повторите пароль" error={errors.password2}>
            <input
              className="input"
              type="password"
              autoComplete="new-password"
              value={password2}
              onChange={(e) => setPassword2(e.target.value)}
              placeholder="••••••••"
            />
          </Field>
          <Button variant="primary" className="btn-block" disabled={busy}>
            {busy ? 'Регистрация…' : 'Зарегистрироваться'}
          </Button>
          <p className="meta-line" style={{ marginTop: 16 }}>
            Уже есть аккаунт?{' '}
            <Link className="link-plain" to="/login">
              Войти
            </Link>
          </p>
        </form>
      </div>
    </div>
  )
}
