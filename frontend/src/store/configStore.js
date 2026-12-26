import { useEffect } from 'react'
import { create } from 'zustand'
import { getBootstrap } from '../api/cauhinh'
import useAuthStore from './authStore'

// Cài đặt + danh mục dùng chung cho mọi màn. Tải 1 lần khi màn đầu tiên cần, tải lại sau khi sửa Cài đặt.
let pending = null

const useConfigStore = create((set) => ({
  settings: null,
  catalogs: {},
  canEdit: false,
  reload: () => {
    const run = getBootstrap()
      .then(({ data }) => set({ settings: data.settings, catalogs: data.catalogs, canEdit: data.can_edit }))
      .finally(() => { if (pending === run) pending = null })
    pending = run
    return run
  },
}))

function useLoaded() {
  const settings = useConfigStore(s => s.settings)
  useEffect(() => {
    if (!settings && !pending) useConfigStore.getState().reload().catch(() => {})
  }, [settings])
}

/** Giá trị một cài đặt của cơ sở đang xem. fallback dùng trong lúc chưa tải xong. */
export function useSetting(key, fallback) {
  useLoaded()
  return useConfigStore(s => s.settings?.[key]) ?? fallback
}

const EMPTY = []
/** Mọi mục của một danh mục, gồm cả mục đã ngưng. */
export function useCatalog(kind) {
  useLoaded()
  return useConfigStore(s => s.catalogs[kind]) ?? EMPTY
}

/** Lựa chọn cho ô chọn: chỉ mục đang dùng, cộng giá trị đang lưu nếu mục đó đã ngưng.
 *  by = 'code' (nguồn khách) hoặc 'name' (nhóm khách lưu thẳng tên). */
export function catalogOptions(items, current = '', by = 'code') {
  const opts = items.filter(i => i.is_active || i[by] === current).map(i => ({ value: i[by], label: i.name }))
  return current && !opts.some(o => o.value === current) ? [...opts, { value: current, label: current }] : opts
}

// Đăng nhập người khác trên cùng máy -> bỏ cấu hình cũ, màn kế tiếp tự tải lại
useAuthStore.subscribe((now, before) => {
  if (now.user?.id !== before.user?.id) useConfigStore.setState({ settings: null, catalogs: {}, canEdit: false })
})

export default useConfigStore
