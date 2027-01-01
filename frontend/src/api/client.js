import axios from 'axios'
import { refreshSession } from './refresh'

const BASE_URL = import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000'

const api = axios.create({
  baseURL: BASE_URL,
  headers: { 'Content-Type': 'application/json' },
})

// Trang chưa đăng nhập: không gắn phiên, 401 là lỗi của chính yêu cầu đó chứ không phải hết phiên
const OPEN = /\/api\/(auth\/(login|link|forgot)|photos\/link\/[^/]+)\//

// Attach access token to every request
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token')
  if (token && !OPEN.test(config.url)) config.headers.Authorization = `Bearer ${token}`
  const clinic = localStorage.getItem('active_clinic')
  if (clinic) config.headers['X-Active-Clinic'] = clinic
  return config
})

// Auto-refresh on 401
api.interceptors.response.use(
  (res) => res,
  async (err) => {
    const original = err.config
    if (err.response?.status === 401 && original && !original._retry && !OPEN.test(original.url)) {
      original._retry = true
      const now = localStorage.getItem('access_token')
      const used = String(original.headers?.Authorization ?? '').replace('Bearer ', '')
      try {
        // tab khác hoặc yêu cầu khác vừa đổi phiên xong thì dùng luôn mã mới
        const access = now && used && now !== used ? now : await refreshSession(BASE_URL)
        original.headers.Authorization = `Bearer ${access}`
        return api(original)
      } catch (e) {
        if (e.response || e.message === 'no session') {       // phiên hết thật; mất mạng thì giữ nguyên, không đẩy ra
          localStorage.clear()
          window.location.href = '/login'
        }
        return Promise.reject(err)
      }
    }
    return Promise.reject(err)
  }
)

export default api

