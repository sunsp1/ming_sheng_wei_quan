import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { authApi } from '../api/client.js'

export default function Register() {
  const navigate = useNavigate()
  const [form, setForm] = useState({
    username: '', password: '', confirmPassword: '',
    nickname: '', phone: '', email: '',
  })
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  const onChange = (e) => setForm({ ...form, [e.target.name]: e.target.value })

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    if (!form.username || !form.password) {
      setError('用户名和密码为必填项')
      return
    }
    if (form.password.length < 6) {
      setError('密码至少 6 位')
      return
    }
    if (form.password !== form.confirmPassword) {
      setError('两次输入的密码不一致')
      return
    }
    setLoading(true)
    try {
      await authApi.register({
        username: form.username,
        password: form.password,
        nickname: form.nickname || undefined,
        phone: form.phone || undefined,
        email: form.email || undefined,
      })
      alert('注册成功，请登录')
      navigate('/login')
    } catch (err) {
      const detail = err.response?.data || {}
      // 后端字段错误：{username: [...], phone: [...]} 或 {detail: ...}
      const first = Object.values(detail).flat()[0]
      setError(first || '注册失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h1 className="auth-title">注册账号</h1>
        <p className="auth-subtitle">创建账号，开启智能维权服务</p>

        <form onSubmit={handleSubmit}>
          <div className="form-item">
            <label>用户名 <span className="required">*</span></label>
            <input type="text" name="username" value={form.username}
              onChange={onChange} placeholder="用于登录，注册后不可修改" />
          </div>
          <div className="form-item">
            <label>密码 <span className="required">*</span></label>
            <input type="password" name="password" value={form.password}
              onChange={onChange} placeholder="至少 6 位" />
          </div>
          <div className="form-item">
            <label>确认密码 <span className="required">*</span></label>
            <input type="password" name="confirmPassword" value={form.confirmPassword}
              onChange={onChange} placeholder="再次输入密码" />
          </div>
          <div className="form-item">
            <label>昵称</label>
            <input type="text" name="nickname" value={form.nickname}
              onChange={onChange} placeholder="选填" />
          </div>
          <div className="form-item">
            <label>手机号</label>
            <input type="text" name="phone" value={form.phone}
              onChange={onChange} placeholder="选填" />
          </div>
          <div className="form-item">
            <label>邮箱</label>
            <input type="email" name="email" value={form.email}
              onChange={onChange} placeholder="选填" />
          </div>

          {error && <p className="msg error">{error}</p>}

          <button type="submit" className="btn primary" disabled={loading}>
            {loading ? '注册中...' : '注 册'}
          </button>
        </form>

        <p className="auth-footer">
          已有账号？<Link to="/login">去登录</Link>
        </p>
      </div>
    </div>
  )
}
