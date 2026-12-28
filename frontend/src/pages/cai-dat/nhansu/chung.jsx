import toast from 'react-hot-toast'
import { errText } from '../ui'

export const MKT = ['MKT', 'LEAD_MKT']
export const STATUS = { cho: ['Chưa có người', ''], on: ['Hoạt động', 'ok'], moi: ['Đã mời', 'bl'], het: ['Lời mời hết hạn', 'wa'], khoa: ['Đã khoá', 'rd'] }
export const digits = s => String(s ?? '').replace(/\D/g, '')
export const plain = s => String(s ?? '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/g, 'd').replace(/\s+/g, ' ').trim()
export const phoneText = p => (digits(p).length === 10 ? digits(p).replace(/(\d{4})(\d{3})(\d{3})/, '$1 $2 $3') : p)
export const day = d => new Date(d).toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' })
export function when(d) {
  if (!d) return ''
  const t = new Date(d), hour = t.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' }), n = Math.round((new Date().setHours(0, 0, 0, 0) - new Date(d).setHours(0, 0, 0, 0)) / 864e5)
  return n === 0 ? `Hôm nay ${hour}` : n === 1 ? `Hôm qua ${hour}` : day(d)
}
export const linkOf = l => `${window.location.origin}/moi/${l.token}`
export const onlyHere = ['localhost', '127.0.0.1'].includes(window.location.hostname)
export async function copy(text, msg) {
  try { await navigator.clipboard.writeText(text) } catch {
    const t = Object.assign(document.createElement('textarea'), { value: text })      // trang chưa có https thì trình duyệt chặn cách trên
    document.body.append(t); t.select(); const ok = document.execCommand('copy'); t.remove()
    if (!ok) return toast.error('Trình duyệt không cho chép, bôi đen rồi bấm Ctrl+C')
  }
  toast.success(msg)
}
export const inviteText = (p, l) => l.kind === 'dat_lai'
  ? `Chào ${p.name}, đây là link đặt lại mật khẩu RIO CRM của bạn. Link dùng một lần, hết hạn ngày ${day(l.until)}: ${linkOf(l)}`
  : `Chào ${p.name}, đây là link vào phần mềm RIO CRM của bạn. Mở link, tự đặt mật khẩu rồi đăng nhập bằng ${p.phone ? `số ${p.phone}` : p.email}. Link dùng một lần, hết hạn ngày ${day(l.until)}: ${linkOf(l)}`
export const rowErrors = e => e?.response?.data?.rows
export { errText }
/** Bộ phận Marketing mà vai này vào được. */
const ROLES = { bs: ['BS'], ctv: ['KHAC'], lead: ['LEAD_MKT'] }      // bộ phận sửa từ bản cũ có thể mất ô vai thì suy ra theo mã
export const deptsFor = (depts, role) => depts.filter(d => { const r = d.data.roles?.length ? d.data.roles : ROLES[d.code] ?? ['MKT']; return d.is_active && (r.includes(role) || r.includes(role.replace('LEAD_', ''))) })
export const Need = ({ children }) => <>{children}<em className="tk-r"> *</em></>
/** Nhãn cho nhóm nút: không dùng <label> vì bấm vào chữ sẽ bấm nhầm nút đầu tiên. */
export const Group = ({ label, help, children }) => <div className="cd-f" role="group" aria-label={typeof label === 'string' ? label : undefined}><span>{label}</span>{children}{help && <small>{help}</small>}</div>
export const Chips = ({ options, value, onChange }) => <div className="cd-chips">{options.map(([k, l]) => <button type="button" key={k} aria-pressed={value.includes(k)} className={`cd-chip tk-c${value.includes(k) ? ' on' : ''}`} onClick={() => onChange(value.includes(k) ? value.filter(x => x !== k) : [...value, k])}>{l}</button>)}</div>
