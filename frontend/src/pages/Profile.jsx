import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { authApi, disputeApi } from '../api/client.js'

const AI_STATUS = {
  pending: { text: '待分析', cls: 'badge-gray' },
  processing: { text: '分析中', cls: 'badge-blue' },
  success: { text: '已完成', cls: 'badge-green' },
  failed: { text: '失败', cls: 'badge-red' },
}

const STATUS = {
  pending: '待处理',
  processing: '处理中',
  resolved: '已解决',
  closed: '已关闭',
}

// 分类中文映射（兼容历史英文枚举值，如 labor/consume）
const CATEGORY_NAMES = {
  labor: '劳动纠纷',
  consume: '消费维权',
  property: '物业服务',
  marriage: '婚姻家庭',
  traffic: '交通事故',
  social_security: '社保公积金',
  other: '其他',
}

function categoryText(value) {
  if (!value) return '未分类'
  return CATEGORY_NAMES[value] || value
}

export default function Profile() {
  const navigate = useNavigate()
  const [user, setUser] = useState(null)
  const [records, setRecords] = useState([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')

  useEffect(() => {
    Promise.all([authApi.me(), disputeApi.history()])
      .then(([me, history]) => {
        setUser(me.data)
        setRecords(history.data)
      })
      .catch((err) => setError(err.response?.data?.detail || '加载失败'))
      .finally(() => setLoading(false))
  }, [])

  if (loading) return <div className="profile-page"><div className="profile-card">加载中...</div></div>

  return (
    <div className="profile-page">
      <div className="profile-card">
        <h1>个人中心</h1>
        {user && (
          <div className="profile-info">
            <p><strong>用户名：</strong>{user.username}</p>
            <p><strong>昵称：</strong>{user.nickname || '未设置'}</p>
            <p><strong>手机：</strong>{user.phone || '未绑定'}</p>
            <p><strong>邮箱：</strong>{user.email || '未绑定'}</p>
          </div>
        )}

        <div className="profile-section-head">
          <h2>历史咨询列表</h2>
          <button className="btn primary small" onClick={() => navigate('/dispute/submit')}>
            + 提交新纠纷
          </button>
        </div>

        {error && <p className="msg error">{error}</p>}

        {records.length === 0 ? (
          <p className="muted empty-tip">
            暂无咨询记录，点击「提交新纠纷」开始
          </p>
        ) : (
          <ul className="record-list">
            {records.map((r) => {
              const aiBadge = AI_STATUS[r.ai_status] || AI_STATUS.pending
              return (
                <li
                  key={r.id}
                  className="record-item"
                  onClick={() => navigate(`/dispute/detail/${r.id}`)}
                >
                  <div className="record-main">
                    <span className="record-title">{r.title}</span>
                    <span className={`badge ${aiBadge.cls}`}>{aiBadge.text}</span>
                  </div>
                  <div className="record-sub">
                    <span className={r.status === 'resolved' ? 'status-chip done' : 'status-chip'}>
                      {STATUS[r.status] || r.status}
                    </span>
                    <span>{categoryText(r.category)}</span>
                    <span>{r.created_at?.replace('T', ' ').slice(0, 19)}</span>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </div>
    </div>
  )
}
