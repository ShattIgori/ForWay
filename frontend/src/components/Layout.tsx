import { Link, NavLink, Outlet, useNavigate } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'

export function Layout() {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const handleLogout = async () => {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <div>
      <nav className="navbar">
        <Link to="/dashboard" className="navbar-logo">
          <span className="navbar-logo-mark">F</span>
          ForWay
        </Link>
        <NavLink to="/dashboard" className={({ isActive }) => (isActive ? 'nav-link active' : 'nav-link')} end>
          Дашборд
        </NavLink>
        <NavLink to="/communities" className={({ isActive }) => (isActive ? 'nav-link active' : 'nav-link')}>
          Сообщества
        </NavLink>
        <div className="navbar-right">
          <Link className="navbar-user link-plain" to="/profile" title="Мой профиль">
            {user?.display_name}
          </Link>
          <button type="button" className="btn btn-danger btn-sm" onClick={handleLogout}>
            Выйти
          </button>
        </div>
      </nav>
      <main className="container">
        <Outlet />
      </main>
    </div>
  )
}
