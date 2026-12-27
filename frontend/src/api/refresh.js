import axios from 'axios'
import useAuthStore from '../store/authStore'

let running = null

/** Đổi phiên khi hết hạn. Nhiều yêu cầu cùng lúc chỉ đổi một lần; mã cũ dùng xong là bỏ nên phải lưu cả hai mã mới. */
export function refreshSession(baseURL) {
  running ??= (async () => {
    const refresh = localStorage.getItem('refresh_token')
    if (!refresh) throw new Error('no session')
    const { data } = await axios.post(`${baseURL}/api/auth/refresh/`, { refresh })
    const next = data.refresh || refresh
    localStorage.setItem('access_token', data.access)
    localStorage.setItem('refresh_token', next)
    useAuthStore.setState({ accessToken: data.access, refreshToken: next })
    return data.access
  })().finally(() => { running = null })
  return running
}
