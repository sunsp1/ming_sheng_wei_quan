import { useEffect, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router-dom'
import { authApi } from '../api/client.js'

export default function Login() {
  const navigate = useNavigate()
  const location = useLocation()
  // 登录成功后跳转：优先 URL 的 ?next=（token 过期自动跳转场景），其次被拦截前页面
  const nextParam = new URLSearchParams(location.search).get('next')
  const from = nextParam || location.state?.from?.pathname || '/dispute/submit'
  const [form, setForm] = useState({ username: '', password: '' })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  // 已登录用户直接访问登录页时，自动跳走
  useEffect(() => {
    if (localStorage.getItem('access_token')) {
      navigate('/dispute/submit', { replace: true })
    }
  }, [navigate])

  const onChange = (e) => setForm({ ...form, [e.target.name]: e.target.value })

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (!form.username || !form.password) {
      setError('请输入用户名和密码')
      return
    }
    setLoading(true)
    try {
      const { data } = await authApi.login(form)
      // 保存 token（后续接口自动附带 Authorization）
      localStorage.setItem('access_token', data.tokens.access)
      localStorage.setItem('refresh_token', data.tokens.refresh)
      // 登录成功，跳转到目标页面
      navigate(from, { replace: true })
    } catch (err) {
      const detail = err.response?.data
      setError(
        detail?.username || detail?.detail || '登录失败，请检查用户名和密码',
      )
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h1 className="auth-title">AI 民生维权智能辅助</h1>
        <p className="auth-subtitle">登录后为您提供法律维权分析</p>

        <form onSubmit={handleSubmit}>
          <div className="form-item">
            <label>用户名</label>
            <input
              type="text"
              name="username"
              value={form.username}
              onChange={onChange}
              placeholder="请输入用户名"
              autoComplete="username"
            />
          </div>
          <div className="form-item">
            <label>密码</label>
            <input
              type="password"
              name="password"
              value={form.password}
              onChange={onChange}
              placeholder="请输入密码"
              autoComplete="current-password"
            />
          </div>

          {error && <p className="msg error">{error}</p>}

          <button type="submit" className="btn primary" disabled={loading}>
            {loading ? '登录中...' : '登 录'}
          </button>
        </form>

        <p className="auth-footer">
          还没有账号？<Link to="/register">立即注册</Link>
        </p>
      </div>
    </div>
  )
}
