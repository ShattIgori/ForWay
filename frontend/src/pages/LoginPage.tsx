import { useState } from 'react'
import type { FormEvent } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import { authApi } from '../api'
import { ApiError, errorMessage, setTokens } from '../api/client'
import type { TwoFactorRequired } from '../api/types'
import { useAuth } from '../context/AuthContext'
import { Button, Field, Notice } from '../components/ui'

export function LoginPage() {
  const navigate = useNavigate()
  const location = useLocation()
  const { user, refreshUser } = useAuth()

  const [step, setStep] = useState<'credentials' | 'code'>('credentials')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [code, setCode] = useState('')
  const [pendingToken, setPendingToken] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(
    (location.state as { message?: string } | null)?.message ?? null,
  )
  const [busy, setBusy] = useState(false)

  if (user) {
    return <Navigate to="/dashboard" replace />
  }

  const handleCredentials = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setNotice(null)
    setBusy(true)
    try {
      const res = await authApi.login({ email, password })
      if ('two_factor_required' in res) {
        setPendingToken((res as TwoFactorRequired).pending_token)
        setCode('')
        setStep('code')
        return
      }
      setTokens(res.access_token, res.refresh_token)
      await refreshUser()
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setBusy(false)
    }
  }

  const handleCode = async (e: FormEvent) => {
    e.preventDefault()
    setError(null)
    setBusy(true)
    try {
      const res = await authApi.login2fa({ pending_token: pendingToken, code })
      setTokens(res.access_token, res.refresh_token)
      await refreshUser()
      navigate('/dashboard', { replace: true })
    } catch (err) {
      setError(err instanceof ApiError ? err.message : errorMessage(err))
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
        <h1 className="card-title">{step === 'credentials' ? 'Вход' : 'Двухфакторная аутентификация'}</h1>

        {notice && <Notice type="success">{notice}</Notice>}
        {error && <Notice type="error">{error}</Notice>}

        {step === 'credentials' ? (
          <form onSubmit={handleCredentials}>
            <Field label="Email">
              <input
                className="input"
                type="email"
                required
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
              />
            </Field>
            <Field label="Пароль">
              <input
                className="input"
                type="password"
                required
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
              />
            </Field>
            <Button variant="primary" className="btn-block" disabled={busy}>
              {busy ? 'Вход…' : 'Войти'}
            </Button>
            <p className="meta-line" style={{ marginTop: 16 }}>
              Нет аккаунта?{' '}
              <Link className="link-plain" to="/register">
                Зарегистрироваться
              </Link>
            </p>
          </form>
        ) : (
          <form onSubmit={handleCode}>
            <Notice type="plain">Введите код из приложения аутентификации или резервный код.</Notice>
            <Field label="Код">
              <input
                className="input"
                type="text"
                required
                autoComplete="one-time-code"
                value={code}
                onChange={(e) => setCode(e.target.value)}
                placeholder="123456"
              />
            </Field>
            <Button variant="primary" className="btn-block" disabled={busy}>
              {busy ? 'Проверка…' : 'Подтвердить'}
            </Button>
            <p className="meta-line" style={{ marginTop: 16 }}>
              <button type="button" className="link-plain" style={{ background: 'none', border: 'none', cursor: 'pointer', padding: 0 }} onClick={() => { setStep('credentials'); setCode('') }}>
                ← Назад к входу
              </button>
            </p>
          </form>
        )}
      </div>
    </div>
  )
}
