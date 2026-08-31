import { Navigate, useLocation } from 'react-router-dom'

// 登录保护：无 access_token 时跳转登录页
export default function RequireAuth({ children }) {
  const token = localStorage.getItem('access_token')
  const location = useLocation()
  if (!token) {
    return <Navigate to="/login" state={{ from: location }} replace />
  }
  return children
}
