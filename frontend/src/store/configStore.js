import { useCallback, useEffect, useMemo } from 'react'
import { create } from 'zustand'
import { getBootstrap } from '../api/cauhinh'
import { getRoleLabel, getUserRole } from '../utils/rolesV2'
import useAuthStore from './authStore'

// Cài đặt + danh mục dùng chung cho mọi màn. Tải 1 lần khi màn đầu tiên cần, tải lại sau khi sửa Cài đặt.
let pending = null

const useConfigStore = create((set) => ({
  settings: null,
  catalogs: {},
  canEdit: false,
  roleName: null,   // tên vai tự tạo của người đang đăng nhập, null = vai có sẵn
  approver: {},     // { mã luồng duyệt: có thể phải duyệt không }
  perms: null,      // { mã quyền: true | 'mine' | 'team' | 'all' }, null = chưa tải
  failed: false,
  reload: () => {
    const run = getBootstrap()
      .then(({ data }) => set({ settings: data.settings, catalogs: data.catalogs, canEdit: data.can_edit, perms: { ...data.perms, 'reports.more': ['team', 'all'].includes(data.perms?.['reports.read']) },     /* mã suy ra: có báo cáo của nhóm trở lên thì mới hiện menu Báo cáo */ approver: data.approver, roleName: data.role_name, failed: false }))
      .catch((e) => { set({ failed: true }); throw e })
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

/** const can = useCan(); can('customers.create') -> có quyền không. Nhiều mã = có một trong số đó là đủ.
 *  Chỉ để ẩn/hiện trên màn hình; máy chủ luôn tự kiểm tra lại. */
export function useCan() {
  useLoaded()
  const perms = useConfigStore(s => s.perms)
  return useCallback((...codes) => codes.some(c => !!perms?.[c]), [perms])
}

/** Phạm vi đang có: true | 'mine' | 'team' | 'all' | undefined */
export function useScope(code) {
  useLoaded()
  return useConfigStore(s => s.perms?.[code])
}

/** Tên vai của người đang đăng nhập. */
export function useRoleLabel() {
  useLoaded()
  const role = getUserRole(useAuthStore(s => s.user))
  return useConfigStore(s => s.roleName) ?? getRoleLabel(role)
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

/** Loại lượt hẹn. of(code) = màu, tên, số phút; isTreat(code) = lượt đi vào hàng chờ điều trị, được trừ buổi. */
export function useVisitTypes() {
  const items = useCatalog('visit_type')
  return useMemo(() => {
    const find = (code) => items.find(i => i.code === code)
    return {
      active: items.filter(i => i.is_active),
      options: (current) => catalogOptions(items, current),
      isTreat: (code) => find(code)?.data.treat ?? code === 'dieu_tri',
      of: (code) => { const i = find(code); return i && { label: i.name, c: i.color, bg: `${i.color}1a`, minutes: i.data.minutes } },
    }
  }, [items])
}

// Đăng nhập người khác trên cùng máy -> bỏ cấu hình cũ, màn kế tiếp tự tải lại
useAuthStore.subscribe((now, before) => {
  if (now.user?.id !== before.user?.id) useConfigStore.setState({ settings: null, catalogs: {}, canEdit: false, perms: null, approver: {}, roleName: null, failed: false })
})

// Quyền hoặc cài đặt có thể vừa được đổi ở máy khác: quay lại tab thì tải lại, tối đa 1 lần mỗi phút
let last = Date.now()
window.addEventListener('focus', () => {
  if (!useAuthStore.getState().user || pending || Date.now() - last < 60000) return
  last = Date.now()
  useConfigStore.getState().reload().catch(() => {})
})

export default useConfigStore
