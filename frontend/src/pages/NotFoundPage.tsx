import { Link } from 'react-router-dom'

export function NotFoundPage() {
  return (
    <div className="auth-page">
      <div className="card auth-card" style={{ textAlign: 'center' }}>
        <div className="stat-number" style={{ fontSize: '4rem' }}>
          404
        </div>
        <h1 className="card-title">Страница не найдена</h1>
        <p className="meta-line mb-16">Такой страницы не существует, или у вас нет к ней доступа.</p>
        <Link className="btn btn-primary" to="/dashboard">
          На главную
        </Link>
      </div>
    </div>
  )
}
