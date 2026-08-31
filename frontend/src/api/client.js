import axios from 'axios'

// axios 实例：baseURL 为 /api（开发环境经 vite proxy 转发到 Django 8000）
const client = axios.create({
  baseURL: '/api',
  timeout: 20000,
})

// 请求拦截：自动附带 access token
client.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token) config.headers.Authorization = `Bearer ${token}`
  return config
})

// ================= 401 自动刷新 access token =================
// access token 有效期 30 分钟，过期后所有接口返回 401（身份认证信息未提供）。
// 这里用 refresh token（7 天有效）自动换新并重放原请求；刷新失败则清除登录态跳转登录页。
let isRefreshing = false          // 是否正在刷新
let pendingQueue = []             // 等待刷新完成的请求队列

async function refreshAccessToken() {
  const refresh = localStorage.getItem('refresh_token')
  const { data } = await axios.post('/api/auth/refresh/', { refresh })
  localStorage.setItem('access_token', data.access)
  return data.access
}

client.interceptors.response.use(
  (res) => res,
  async (err) => {
    const { response, config } = err
    const url = config?.url || ''

    // 以下情况直接透传错误：
    // 非 401 / 已重放过 / 无 refresh token / 登录或刷新接口本身
    if (
      !response ||
      response.status !== 401 ||
      config._retry ||
      !localStorage.getItem('refresh_token') ||
      url.includes('/auth/login') ||
      url.includes('/auth/refresh')
    ) {
      return Promise.reject(err)
    }

    config._retry = true
    try {
      if (!isRefreshing) {
        isRefreshing = true
        try {
          const newToken = await refreshAccessToken()
          // 唤醒队列中所有等待的请求
          pendingQueue.forEach((p) => p.resolve())
          pendingQueue = []
          config.headers.Authorization = `Bearer ${newToken}`
        } catch (refreshErr) {
          // 刷新失败：refresh 过期/被拉黑 → 清理登录态并跳转登录页
          pendingQueue.forEach((p) => p.reject(refreshErr))
          pendingQueue = []
          localStorage.removeItem('access_token')
          localStorage.removeItem('refresh_token')
          const { pathname, search } = window.location
          if (!url.includes('/login')) {
            window.location.href = `/login?next=${encodeURIComponent(pathname + search)}`
          }
          return Promise.reject(refreshErr)
        } finally {
          isRefreshing = false
        }
      } else {
        // 已有刷新在进行：排队等待新 token 后重放
        await new Promise((resolve, reject) => pendingQueue.push({ resolve, reject }))
        config.headers.Authorization = `Bearer ${localStorage.getItem('access_token')}`
      }
      return client(config) // 重放原请求
    } catch (e) {
      return Promise.reject(e)
    }
  },
)

// 认证相关接口
export const authApi = {
  login: (data) => client.post('/auth/login/', data),
  register: (data) => client.post('/auth/register/', data),
  me: () => client.get('/auth/me/'),
  logout: (refresh) => client.post('/auth/logout/', { refresh }),
}

// 维权记录相关接口
export const disputeApi = {
  // 提交纠纷：FormData（title/description/files），axios 自动设置 multipart 头
  submit: (formData) => client.post('/dispute/submit/', formData),
  history: () => client.get('/dispute/history/'),
  detail: (id) => client.get(`/dispute/detail/${id}/`),
  // 对已完成分析补充执行单工具：action=evidence|document|procedure
  runTool: (id, payload) => client.post(`/dispute/detail/${id}/tools/`, payload),
}

export default client
