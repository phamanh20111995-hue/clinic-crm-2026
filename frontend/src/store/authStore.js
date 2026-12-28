import { create } from 'zustand'
import { persist } from 'zustand/middleware'

const useAuthStore = create(
  persist(
    (set) => ({
      user: null,
      accessToken: null,
      refreshToken: null,

      setAuth: (user, accessToken, refreshToken) =>
        set({ user, accessToken, refreshToken }),

      setUser: (user) => set({ user }),

      logout: () => {
        localStorage.removeItem('access_token')
        localStorage.removeItem('refresh_token')
        set({ user: null, accessToken: null, refreshToken: null })
      },
    }),
    {
      name: 'crm-auth',
      partialize: (s) => ({
        user: s.user,
        accessToken: s.accessToken,
        refreshToken: s.refreshToken,
      }),
      onRehydrateStorage: () => (state) => {
        if (state?.accessToken) localStorage.setItem('access_token', state.accessToken)
        if (state?.refreshToken) localStorage.setItem('refresh_token', state.refreshToken)
      },
    }
  )
)

/** Vào phiên mới từ câu trả lời của máy chủ: đăng nhập, đặt mật khẩu qua link, đổi mật khẩu. */
export function startSession(data) {
  const u = data.user
  localStorage.setItem('access_token', data.access)
  localStorage.setItem('refresh_token', data.refresh)
  useAuthStore.getState().setAuth({ id: u.id, email: u.email, display_name: u.display_name, role: u.role, role_display: u.role_display, avatar: u.avatar }, data.access, data.refresh)
}

export default useAuthStore
