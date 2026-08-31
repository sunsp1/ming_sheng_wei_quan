import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { disputeApi } from '../api/client.js'

const MAX_FILES = 5
const MAX_SIZE_MB = 10

export default function DisputeSubmit() {
  const navigate = useNavigate()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [files, setFiles] = useState([]) // 已选文件列表
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState(null) // { id, ai_status }

  const onSelectFiles = (e) => {
    const selected = Array.from(e.target.files || [])
    const rest = files.filter(
      (f) => !selected.some((s) => s.name === f.name && s.size === f.size),
    )
    const merged = [...rest, ...selected].slice(0, MAX_FILES)
    if (merged.length < rest.length + selected.length) {
      setError(`最多上传 ${MAX_FILES} 个文件`)
    } else {
      setError('')
    }
    for (const f of merged) {
      if (f.size > MAX_SIZE_MB * 1024 * 1024) {
        setError(`文件 ${f.name} 超过 ${MAX_SIZE_MB}MB 限制`)
        return
      }
    }
    setFiles(merged)
  }

  const removeFile = (name) => {
    setFiles(files.filter((f) => f.name !== name))
  }

  const handleSubmit = async (e) => {
    e.preventDefault()
    setError('')
    setSuccess(null)
    if (!description.trim()) {
      setError('请填写纠纷描述')
      return
    }
    setLoading(true)
    try {
      const formData = new FormData()
      if (title.trim()) formData.append('title', title.trim())
      formData.append('description', description.trim())
      files.forEach((f) => formData.append('files', f))

      const { data } = await disputeApi.submit(formData)
      setSuccess({ id: data.id, ai_status: data.ai_status })
      setTitle('')
      setDescription('')
      setFiles([])
    } catch (err) {
      const detail = err.response?.data || {}
      const first = Object.values(detail).flat()[0]
      setError(first || '提交失败，请稍后重试')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="submit-page">
      <div className="submit-card">
        <div className="submit-header">
          <h1>提交维权纠纷</h1>
          <p>
            请详细描述您的纠纷情况并上传相关凭证，AI 将为您进行维权分析。
          </p>
        </div>

        <form onSubmit={handleSubmit}>
          <div className="form-item">
            <label>标题（选填，留空自动生成）</label>
            <input
              type="text"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              placeholder="如：公司无故辞退不给经济补偿"
              maxLength={200}
            />
          </div>

          <div className="form-item">
            <label>纠纷描述 <span className="required">*</span></label>
            <textarea
              value={description}
              onChange={(e) => setDescription(e.target.value)}
              placeholder="请描述发生了什么、涉及金额、对方是谁、已经采取过什么措施等，描述越详细分析越准确"
              rows={6}
            />
          </div>

          <div className="form-item">
            <label>
              凭证文件（选填，最多 {MAX_FILES} 个，单个不超过 {MAX_SIZE_MB}MB）
            </label>
            <input
              type="file"
              multiple
              accept=".jpg,.jpeg,.png,.pdf,.doc,.docx,.xls,.xlsx,.txt"
              onChange={onSelectFiles}
              className="file-input"
            />
            {files.length > 0 && (
              <ul className="file-list">
                {files.map((f) => (
                  <li key={`${f.name}-${f.size}`}>
                    <span className="file-name">
                      {f.name}（{(f.size / 1024).toFixed(1)}KB）
                    </span>
                    <button
                      type="button"
                      className="file-remove"
                      onClick={() => removeFile(f.name)}
                    >
                      移除
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {error && <p className="msg error">{error}</p>}
          {success && (
            <p className="msg success">
              提交成功！记录编号 {success.id}，AI 分析已进入后台处理
              （状态：{success.ai_status}），可稍后在记录列表中查看分析结果。
            </p>
          )}

          <div className="submit-actions">
            <button type="submit" className="btn primary" disabled={loading}>
              {loading ? '提交中...' : '提交并开始 AI 分析'}
            </button>
            <Link to="/" className="btn secondary">
              返回
            </Link>
          </div>
        </form>
      </div>
    </div>
  )
}
