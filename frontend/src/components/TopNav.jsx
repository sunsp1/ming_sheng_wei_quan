import { Link, useNavigate } from 'react-router-dom'
import { authApi } from '../api/client.js'

// 顶部导航（登录用户页面）：提交纠纷 / 个人中心 / 退出
export default function TopNav() {
  const navigate = useNavigate()

  const handleLogout = async () => {
    try {
      const refresh = localStorage.getItem('refresh_token')
      if (refresh) await authApi.logout(refresh)
    } catch {
      // 退出失败也继续清理本地 token
    }
    localStorage.removeItem('access_token')
    localStorage.removeItem('refresh_token')
    navigate('/login')
  }

  return (
    <nav className="topnav">
      <Link to="/dispute/submit" className="brand">
        AI 民生维权智能辅助
      </Link>
      <div className="topnav-links">
        <Link to="/dispute/submit">提交纠纷</Link>
        <Link to="/profile">个人中心</Link>
        <button className="logout-btn" onClick={handleLogout}>
          退出
        </button>
      </div>
    </nav>
  )
}
