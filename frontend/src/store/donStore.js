import { useEffect } from 'react'
import { create } from 'zustand'
import { getDonCount } from '../api/don'
import useAuthStore from './authStore'

/** Số việc đang chờ mình ở Lịch & Đề xuất, dùng cho chấm đỏ trên menu và tab. */
const useDonStore = create((set) => ({
  count: 0, can_approve: false, can_pay: false, can_take: false,
  reload: () => getDonCount().then(r => set(r.data)).catch(() => {}),
}))

let timer = null, users = 0
export function useDonCount() {
  const user = useAuthStore(s => s.user?.id)
  useEffect(() => {
    if (!user) return
    users += 1
    if (users === 1) { useDonStore.getState().reload(); timer = setInterval(() => { if (!document.hidden) useDonStore.getState().reload() }, 120000) }
    return () => { users -= 1; if (!users) clearInterval(timer) }
  }, [user])
  return useDonStore()
}

useAuthStore.subscribe((now, before) => { if (now.user?.id !== before.user?.id) useDonStore.setState({ count: 0, can_approve: false, can_pay: false, can_take: false }) })
export default useDonStore
