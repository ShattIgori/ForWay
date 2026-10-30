import { Link, Navigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getAccessToken } from '../api/client'
import { HeroSection } from './landing/HeroSection'
import { FeaturesSection } from './landing/FeaturesSection'

// Публичный лендинг: гость видит страницу «о продукте»,
// авторизованный пользователь перенаправляется на дашборд.
export function LandingPage() {
  const { user, loading } = useAuth()

  if (getAccessToken() && loading) {
    return <div className="spinner-box">Загрузка…</div>
  }

  if (user) {
    return <Navigate to="/dashboard" replace />
  }

  return (
    <div className="landing">
      <nav className="navbar">
        <Link to="/" className="navbar-logo">
          <span className="navbar-logo-mark">F</span>
          ForWay
        </Link>
        <div className="navbar-right">
          <Link className="btn btn-sm" to="/login">
            Войти
          </Link>
          <Link className="btn btn-sm btn-primary" to="/register">
            Регистрация
          </Link>
        </div>
      </nav>
      <main className="container">
        <HeroSection />
        <FeaturesSection />
        <section className="landing-section landing-cta">
          <h2 className="landing-section-title">Начните организовывать свою команду уже сегодня</h2>
          <div className="landing-hero-actions" style={{ justifyContent: 'center' }}>
            <Link className="btn btn-primary" to="/register">
              Зарегистрироваться
            </Link>
            <Link className="btn" to="/login">
              Войти
            </Link>
          </div>
        </section>
        <footer className="landing-footer">ForWay — платформа управления сообществами, проектами и задачами.</footer>
      </main>
    </div>
  )
}
