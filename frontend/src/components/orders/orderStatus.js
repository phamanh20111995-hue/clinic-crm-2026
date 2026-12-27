// Trạng thái đơn, dùng chung mọi màn. Chưa duyệt thì hiện bước duyệt, đã duyệt thì hiện tình trạng thu.
export const money = n => Number(n || 0).toLocaleString('vi-VN') + ' ₫'
export const day = s => (s ? new Date(s).toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' }) : '—')

const T = {
  gray: { bg: '#f3f4f6', color: '#4b5563' }, yellow: { bg: '#fef9c3', color: '#854d0e' }, red: { bg: '#fef2f2', color: '#b91c1c' },
  green: { bg: '#dcfce7', color: '#15803d' }, orange: { bg: '#fff7ed', color: '#c2410c' },
}
export function orderStatus(c) {
  if (c.approval_status === 'draft') return { label: 'Nháp', ...T.gray }
  if (c.approval_status === 'pending_kt') return { label: 'Chờ duyệt', ...T.yellow }
  if (c.approval_status === 'rejected') return { label: 'Từ chối', ...T.red }
  if (c.approval_status === 'cancelled') return Number(c.held_amount) > 0 ? { label: 'Đã huỷ, chưa trả tiền', ...T.red } : { label: 'Đã huỷ', ...T.gray }
  if (Number(c.con_no) <= 0) return { label: 'Đã thanh toán', ...T.green }
  return Number(c.final_amount) - Number(c.con_no) > 0 ? { label: 'Thu một phần', ...T.orange } : { label: 'Chưa thu', ...T.red }
}
