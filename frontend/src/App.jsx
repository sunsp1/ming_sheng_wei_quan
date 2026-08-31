import { Fragment } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import RequireAuth from './components/RequireAuth.jsx'
import TopNav from './components/TopNav.jsx'
import Login from './pages/Login.jsx'
import Register from './pages/Register.jsx'
import DisputeSubmit from './pages/DisputeSubmit.jsx'
import DisputeDetail from './pages/DisputeDetail.jsx'
import Profile from './pages/Profile.jsx'

// 登录用户的页面外壳：顶部导航 + 登录保护
function AppShell({ children }) {
  return (
    <RequireAuth>
      <Fragment>
        <TopNav />
        {children}
      </Fragment>
    </RequireAuth>
  )
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/register" element={<Register />} />
      <Route path="/dispute/submit" element={<AppShell><DisputeSubmit /></AppShell>} />
      <Route path="/dispute/detail/:id" element={<AppShell><DisputeDetail /></AppShell>} />
      <Route path="/profile" element={<AppShell><Profile /></AppShell>} />
      {/* 默认跳转登录 */}
      <Route path="*" element={<Navigate to="/login" replace />} />
    </Routes>
  )
}
