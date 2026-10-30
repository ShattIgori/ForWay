import { Navigate, Outlet } from 'react-router-dom'
import { useAuth } from '../context/AuthContext'
import { getAccessToken } from '../api/client'

export function PrivateRoute() {
  const { user, loading } = useAuth()

  if (!getAccessToken()) {
    return <Navigate to="/login" replace />
  }
  if (loading) {
    return <div className="spinner-box">Загрузка…</div>
  }
  if (!user) {
    return <Navigate to="/login" replace />
  }
  return <Outlet />
}
