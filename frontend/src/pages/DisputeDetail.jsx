import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router-dom'
import { disputeApi } from '../api/client.js'

const FRAGMENT_TYPE_NAMES = {
  case_full_text: '案例全文',
  policy_original: '政策原文',
  judgment_reasoning: '裁判说理',
}

const AI_STATUS = {
  pending: { text: '待分析', cls: 'badge-gray' },
  processing: { text: '分析中', cls: 'badge-blue' },
  success: { text: '分析完成', cls: 'badge-green' },
  failed: { text: '分析失败', cls: 'badge-red' },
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

// 文书类型（补充操作：起草文书时选择）
const DOC_TYPES = ['投诉信', '起诉状', '申请书', '律师函', '答辩状']

// 补充工具动作定义
const EXTRA_ACTIONS = [
  { key: 'evidence', label: '📋 整理证据清单', field: 'evidence_result' },
  { key: 'document', label: '📄 起草法律文书', field: 'document', needDocType: true },
  { key: 'procedure', label: '🧭 生成维权流程', field: 'procedure' },
]

// 把 ai_steps（[[工具名, 参数, 返回JSON], ...]）按工具分组，返回 JSON 对象
function parseSteps(steps) {
  const groups = {}
  for (const [name, , obs] of steps || []) {
    try {
      groups[name] = JSON.parse(obs)
    } catch {
      groups[name] = { raw: String(obs) }
    }
  }
  return groups
}

// 通用区块：标题 + 子内容
function Section({ title, children }) {
  if (!children) return null
  return (
    <section className="result-section">
      <h2 className="section-title">{title}</h2>
      {children}
    </section>
  )
}

// 法条检索结果
function LawsBlock({ data }) {
  if (!data || data.found === 0) return null
  return (
    <Section title="📖 法条依据（本地知识库）">
      {data.results?.map((law, i) => (
        <div className="law-card" key={i}>
          <h3>{law.title}</h3>
          <p className="law-article">{law.law_article_no}</p>
          {law.compensation_standard && (
            <p><strong>赔偿标准：</strong>{law.compensation_standard}</p>
          )}
          {law.summary && <p className="muted">{law.summary}</p>}
        </div>
      ))}
    </Section>
  )
}

// RAG 检索出的参考案例/政策片段
function RagBlock({ data }) {
  if (!data || data.found === 0) return null
  return (
    <Section title="🔍 参考案例与政策片段（RAG 检索）">
      {data.results?.map((item, i) => (
        <div className="rag-card" key={i}>
          <div className="rag-meta">
            <span className="rag-title">{item.title}</span>
            <span className="badge badge-gray">
              {FRAGMENT_TYPE_NAMES[item.fragment_type] || item.fragment_type}
            </span>
            <span className="rag-score">相似度 {item.score.toFixed(3)}</span>
          </div>
          <p className="rag-content">{item.content}</p>
        </div>
      ))}
    </Section>
  )
}

// 长文本区块（证据/流程/文书）：优先展示「补充生成」结果，否则展示原 AI 分析结果
function UnifiedLongTextBlock({ title, stepsData, extraItem, field }) {
  const extraText = extraItem?.result?.[field]
  const stepsText = stepsData?.[field] || stepsData?.raw
  const text = extraText || stepsText
  if (!text && !extraItem) return null
  return (
    <Section title={extraText ? `${title}（补充生成）` : title}>
      {extraItem?.error ? (
        <p className="msg error">生成失败：{extraItem.error}</p>
      ) : (
        <div className="md-text">{text}</div>
      )}
    </Section>
  )
}

export default function DisputeDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [error, setError] = useState('')
  // 补充操作表单状态
  const [message, setMessage] = useState('')
  const [docType, setDocType] = useState(DOC_TYPES[0])
  const [running, setRunning] = useState([])
  const [actionError, setActionError] = useState('')

  const loadDetail = () =>
    disputeApi.detail(id).then((res) => setData(res.data))

  useEffect(() => {
    loadDetail().catch((err) => {
      setError(err.response?.data?.detail || '加载失败，请稍后重试')
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [id])

  // 执行补充操作：提交到接口（异步）→ 轮询详情直到该动作结果出现
  const handleRun = async (action) => {
    setActionError('')
    setRunning((prev) => [...prev, action])
    try {
      const payload = {
        action,
        message,
        doc_type: action === 'document' ? docType : '',
      }
      await disputeApi.runTool(data.id, payload)
      // 轮询（每个动作最多约 3 分钟，AI 生成一般需 60~120 秒）
      for (let i = 0; i < 36; i++) {
        await new Promise((r) => setTimeout(r, 5000))
        const res = await disputeApi.detail(data.id)
        setData(res.data)
        const extra = res.data.extra_tool_results || {}
        if (extra[action]?.result) break
      }
      setMessage('')
    } catch (err) {
      setActionError(err.response?.data?.detail || '操作失败，请稍后重试')
    } finally {
      setRunning((prev) => prev.filter((a) => a !== action))
    }
  }

  if (error) {
    return (
      <div className="detail-page">
        <div className="detail-card">
          <p className="msg error">{error}</p>
          <button className="btn primary" onClick={() => navigate(-1)}>
            返回
          </button>
        </div>
      </div>
    )
  }
  if (!data) {
    return <div className="detail-page"><div className="detail-card">加载中...</div></div>
  }

  const groups = parseSteps(data.ai_steps)
  const extra = data.extra_tool_results || {}
  const aiBadge = AI_STATUS[data.ai_status] || AI_STATUS.pending

  return (
    <div className="detail-page">
      <div className="detail-card">
        <div className="detail-head">
          <h1>{data.title}</h1>
          <span className={`badge ${aiBadge.cls}`}>{aiBadge.text}</span>
        </div>
        <p className="muted">
          提交于 {data.created_at?.replace('T', ' ').slice(0, 19)} ·
          类别：{categoryText(data.category)}
        </p>
        {data.credentials?.length > 0 && (
          <p className="muted">已上传凭证 {data.credentials.length} 个</p>
        )}

        {data.ai_status === 'failed' && (
          <p className="msg error">AI 分析失败：{data.ai_error}</p>
        )}
        {data.ai_status === 'processing' && (
          <p className="msg info">AI 正在分析中，请稍后刷新页面查看结果...</p>
        )}

        {data.ai_result && (
          <Section title="💬 AI 维权分析">
            <div className="md-text">{data.ai_result}</div>
          </Section>
        )}

        <LawsBlock data={groups.search_mysql_laws} />
        <RagBlock data={groups.search_rag_documents} />
        <UnifiedLongTextBlock
          title="📋 证据梳理"
          stepsData={groups.organize_evidence}
          extraItem={extra.evidence}
          field="evidence_result"
        />
        <UnifiedLongTextBlock
          title="🗺️ 维权流程"
          stepsData={groups.generate_procedure}
          extraItem={extra.procedure}
          field="procedure"
        />
        <UnifiedLongTextBlock
          title="📄 法律文书"
          stepsData={groups.generate_legal_document}
          extraItem={extra.document}
          field="document"
        />

        {/* 进一步操作区 */}
        {data.ai_status === 'success' && (
          <section className="result-section extra-actions">
            <h2 className="section-title">⚡ 进一步操作</h2>
            <p className="muted">
              基于本次分析结果继续生成（可在下方补充信息，选填）
            </p>
            <textarea
              className="extra-message"
              rows={3}
              placeholder="补充信息（可选）：例如你手头已有的凭证、对方的情况、希望达成的目标等"
              value={message}
              onChange={(e) => setMessage(e.target.value)}
            />
            <div className="tool-btns">
              {EXTRA_ACTIONS.map((act) => (
                <span className="tool-btn-group" key={act.key}>
                  {act.needDocType && (
                    <select
                      className="doc-type-select"
                      value={docType}
                      onChange={(e) => setDocType(e.target.value)}
                    >
                      {DOC_TYPES.map((t) => (
                        <option key={t} value={t}>{t}</option>
                      ))}
                    </select>
                  )}
                  <button
                    className="btn secondary extra-btn"
                    disabled={running.includes(act.key)}
                    onClick={() => handleRun(act.key)}
                  >
                    {running.includes(act.key)
                      ? '⏳ 生成中...'
                      : act.label}
                  </button>
                </span>
              ))}
            </div>
            {actionError && <p className="msg error">{actionError}</p>}
            {running.length > 0 && (
              <p className="msg info">正在后台生成，完成后自动刷新展示，请稍候...</p>
            )}
          </section>
        )}

        <button className="btn primary back-btn" onClick={() => navigate('/profile')}>
          返回个人中心
        </button>
      </div>
    </div>
  )
}
