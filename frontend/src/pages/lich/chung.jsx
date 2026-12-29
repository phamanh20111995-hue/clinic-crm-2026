/* Dùng chung cho màn Lịch hẹn của mọi bộ phận: trạng thái, bước tiếp theo, danh mục phòng người máy. */
import { createContext, useContext, useEffect, useRef, useState } from 'react'
import api from '../../api/client'
import { getRooms, getServices, getUsers } from '../../api/letan'
import { xetLich } from '../../api/lich'
import { waitAlert, waitMinutes } from '../../utils/waitAlert'
import { Btn, Tag } from '../../components/khung'

export const TT = {
  pending: ['Đã đặt', '', 'Đã đặt lịch, khách chưa đến'], confirmed: ['Đã đến', 'wa', 'Khách đã đến, chưa vào hàng chờ'], waiting_consult: ['Chờ tư vấn', 'wa', 'Khách đã đến, chờ vào tư vấn'],
  consulting: ['Đang tư vấn', 'bl', 'Đang trong phòng tư vấn'], waiting_treat: ['Chờ điều trị', 'wa', 'Chờ phòng, máy hoặc người làm'], in_progress: ['Đang điều trị', 'vi', 'Đang làm dịch vụ'],
  done: ['Hoàn thành', 'ok', 'Đã làm xong, khách về'], chua_chot: ['Chưa chốt', 'wa', 'Đã tư vấn nhưng chưa mua'], cancelled: ['Đã huỷ', 'rd', 'Khách báo huỷ trước'], khong_den: ['Không đến', '', 'Tới giờ không đến'],
}
export const maTT = a => (a.status === 'cancelled' && a.cancel_reason === 'khong_den' ? 'khong_den' : a.status)
export const TTTag = ({ a }) => { const [l, t, h] = TT[maTT(a)] ?? [a.status, '', '']; return <Tag tone={t} title={[h, lyDo(a)].filter(Boolean).join('. ')}>{l}</Tag> }
export const lyDo = a => [a.end_reason_name, a.cancel_note].filter(Boolean).join(', ')
export const ketThuc = a => ['done', 'cancelled', 'chua_chot'].includes(a.status)
export const COT = [
  { key: 'dat', label: 'Đã đặt', tone: '' }, { key: 'tv', label: 'Tư vấn', tone: 'bl' }, { key: 'dt', label: 'Điều trị', tone: 'vi' }, { key: 'xong', label: 'Hoàn thành', tone: 'ok' },
  { key: 'chua_chot', label: 'Chưa chốt', tone: 'wa', tuy: 'chuaChot' }, { key: 'cancelled', label: 'Đã huỷ', tone: 'rd', tuy: 'huy' }, { key: 'khong_den', label: 'Không đến', tone: '', tuy: 'khongDen' },
]
export const cotCua = (a, treat) => ({ pending: 'dat', confirmed: treat(a.visit_type) ? 'dt' : 'tv', waiting_consult: 'tv', consulting: 'tv', waiting_treat: 'dt', in_progress: 'dt', done: 'xong' })[a.status] ?? maTT(a)

const p2 = n => String(n).padStart(2, '0')
export const gio = v => { if (!v) return ''; const d = new Date(v); return `${p2(d.getHours())}:${p2(d.getMinutes())}` }
export const ngay = v => { const d = new Date(v); return `${d.getFullYear()}-${p2(d.getMonth() + 1)}-${p2(d.getDate())}` }
export const ngayGio = v => { const d = new Date(v); return `${gio(v)} ${p2(d.getDate())}/${p2(d.getMonth() + 1)}` }
export const xongLuc = a => gio(+new Date(a.scheduled_at) + a.minutes * 6e4)
export const vnd = n => `${Number(n || 0).toLocaleString('vi-VN')}đ`
export const lau = n => (n < 60 ? `${n} phút` : n < 1440 ? `${Math.floor(n / 60)} giờ${n % 60 ? ` ${n % 60} phút` : ''}` : `${Math.floor(n / 1440)} ngày`)
export const tenSale = a => (a.visit_type === 'tu_van' ? a.sale_name || a.customer_detail?.sale_name : a.customer_detail?.sale_name || a.sale_name) || ''
export const ganNguoi = (a, id) => [a.doctor, a.bs_dieu_tri, a.ktv, a.sale, a.booked_by].includes(id)
/** Người, phòng của chặng khách đang làm hoặc sắp làm. */
export const noiLam = (a, treat) => {
  const dt = ['waiting_treat', 'in_progress'].includes(a.status) || (a.status !== 'consulting' && treat(a.visit_type))
  return dt ? [a.treatment_room_name, a.bs_dieu_tri_name, a.ktv_name].filter(Boolean) : [a.room_name, a.doctor_name, a.sale_name].filter(Boolean)
}

/** Đồng hồ chờ theo Cài đặt > Cảnh báo khách chờ. */
export function dongHo(a, now, rules) {
  const n = waitMinutes(a, now), w = waitAlert(a, now, rules)
  if (n == null || (a.status === 'pending' && !w) || ketThuc(a)) return null
  const run = ['consulting', 'in_progress'].includes(a.status)
  return { tre: !!w, tone: w ? (w.level === 'cam' ? 'wa' : 'rd') : run ? 'bl' : 'wa', text: `${a.status === 'pending' ? 'Trễ' : run ? 'Đã' : 'Chờ'} ${lau(n)}`, tip: w ? [w.name, w.message].filter(Boolean).join(': ') : '', nhay: w?.level === 'nhay' }
}
export const DongHo = ({ c }) => (c ? <span className={c.nhay ? 'wait-blink' : undefined} title={c.tip}><Tag tone={c.tone}>{c.text}</Tag></span> : null)

/** Nút của bước tiếp theo: [chữ, việc, quyền cần có]. */
export function buocToi(a, treat) {
  switch (a.status) {
    case 'pending': return ['Khách đã đến', 'den', 'appointments.reception']
    case 'confirmed': case 'waiting_consult': case 'waiting_treat':
      return a.status === 'waiting_treat' || (a.status === 'confirmed' && treat(a.visit_type)) ? ['Vào điều trị', 'dt', 'appointments.update'] : ['Vào tư vấn', 'tv', 'appointments.update']
    case 'consulting': return a.visit_type === 'tu_van' || treat(a.visit_type) ? ['Chuyển điều trị', 'chodt', 'appointments.to_treatment'] : ['Hoàn thành', 've', 'appointments.checkout']
    case 'in_progress': return ['Hoàn thành', 've', 'appointments.checkout']
    default: return null
  }
}
export const LUI = a => ({ confirmed: 'pending', waiting_consult: 'pending', consulting: 'waiting_consult', waiting_treat: a.room || a.doctor ? 'consulting' : 'pending', in_progress: 'waiting_treat', cancelled: 'pending', chua_chot: 'consulting' })[a.status]

/** Phòng, máy, người, dịch vụ: tải một lần cho cả màn. */
export const Kho = createContext(null)
export const useKho = () => useContext(Kho)
const list = r => r.data?.results ?? r.data ?? []
export function useNguonLuc() {
  const [k, setK] = useState({ rooms: [], machines: [], services: [], bs: [], ktv: [], sale: [], ready: false })
  useEffect(() => {
    let on = true
    const calls = [getRooms(), api.get('/api/rooms/machines/', { params: { page_size: 500 } }), getServices(), getUsers({ role: 'BS' }), getUsers({ role: 'KTV' }), getUsers({ role: 'SALE' })]
    Promise.all(calls.map(c => c.then(list).catch(() => []))).then(([rooms, machines, services, bs, ktv, sale]) => on && setK({ rooms, machines: machines.filter(m => m.is_active !== false), services, bs, ktv, sale, ready: true }))
    return () => { on = false }
  }, [])
  return k
}
export const tenNguoi = u => u.display_name || u.full_name || u.first_name || u.email
/** Lựa chọn cho ô chọn; người đang gán mà đã nghỉ việc vẫn hiện. */
export const chonNguoi = (l, id, name) => { const o = l.map(u => [String(u.id), tenNguoi(u)]); return id && !o.some(x => x[0] === String(id)) ? [...o, [String(id), name || '(đã nghỉ)']] : o }
export const chonPhong = (rooms, clinic, dt, id, name) => {
  const o = rooms.filter(r => (!clinic || r.clinic === clinic) && (r.room_type === 'consultation') === !dt).map(r => [String(r.id), r.floor_name ? `${r.name}, ${r.floor_name}` : r.name])
  return id && !o.some(x => x[0] === String(id)) ? [...o, [String(id), name]] : o
}
export const Chon = ({ label, value, onChange, options, trong = 'Chưa xếp', ...rest }) => <select className="kh-in" aria-label={label} value={value ?? ''} onChange={e => onChange(e.target.value)} {...rest}><option value="">{trong}</option>{options.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
export const Nut = ({ on, children, ...r }) => <Btn s className={on ? 'on' : ''} aria-pressed={!!on} {...r}>{children}</Btn>

/** Hỏi máy chủ: trùng gì, còn nhận mấy khách, xong lúc nào. body = null thì thôi. */
export function useXet(body, delay = 300) {
  const [x, setX] = useState(null), key = body && JSON.stringify(body), turn = useRef(0)
  useEffect(() => {
    if (!key) return setX(null)
    const me = ++turn.current, h = setTimeout(() => xetLich(JSON.parse(key)).then(r => me === turn.current && setX(r.data)).catch(() => me === turn.current && setX(null)), delay)
    return () => clearTimeout(h)
  }, [key, delay])
  return key ? x : null
}
export const Trung = ({ x }) => x?.conflicts.length > 0 && <div className="kh-note wa" role="alert"><b>{x.conflicts.some(c => ['person', 'room', 'machine', 'customer'].includes(c.kind)) ? 'Đang trùng:' : 'Lưu ý:'}</b>{x.conflicts.map(c => <div key={c.text}>{c.text}</div>)}{!x.can_save && <div><b>{x.mode === 'manager' ? 'Chỉ Quản lý lưu được.' : 'Đổi giờ, phòng hoặc người rồi lưu.'}</b></div>}</div>
export const baoTrung = r => r?.data?.warnings?.length > 0 && `Đã lưu, lưu ý: ${r.data.warnings.map(w => w.text).join('; ')}`
