import { createContext, useContext, useEffect, useMemo, useState } from 'react'
import { checkInboxPhone } from '../../api/trucpage'
import { useCatalog } from '../../store/configStore'
import { Tag } from '../../components/khung'
import { digits, plain } from '../cai-dat/nhansu/chung'

/** base: trang, người, Tele, chương trình, dịch vụ, cơ sở, quyền · stamp: tăng khi có thay đổi · refresh() · go(tham số) */
export const TrucCtx = createContext(null)
export const useTruc = () => useContext(TrucCtx)

export const STATUS = [['moi', 'Mới', 'rd'], ['dang', 'Đang xử lý', 'bl'], ['giu', 'Tạm giữ', 'wa'], ['xong', 'Hoàn tất', 'ok']]
export const STEPS = [['moi', 'Chưa trả lời', 'rd'], ['anh', 'Chờ ảnh', 'wa'], ['so', 'Chờ số điện thoại', 'bl'], ['co', 'Đã có hồ sơ', 'ok'], ['bo', 'Không tiềm năng', '']]
const pick = (list, k) => list.find(x => x[0] === k) ?? ['', k, '']
export const StatusTag = ({ s }) => { const x = pick(STATUS, s); return <Tag plain tone={x[2]}>{x[1]}</Tag> }
export const StepTag = ({ s }) => { const x = pick(STEPS, s); return <Tag plain tone={x[2]}>{x[1]}</Tag> }
export const PageTag = ({ code }) => { const { base } = useTruc(), p = base.pages.find(x => x.code === code); return <Tag color={p?.color || '#475569'}>{p?.name ?? code}</Tag> }
export const span = m => (m < 1 ? 'vừa xong' : m < 60 ? `${m} phút` : m < 1440 ? `${Math.floor(m / 60)} giờ` : `${Math.floor(m / 1440)} ngày`)
export const ago = at => span(Math.max(0, Math.floor((Date.now() - new Date(at)) / 6e4)))
export const nameOf = c => c.customer_name || c.name

export const phoneOf = raw => { const d = digits(raw); return d.length === 11 && d.startsWith('84') ? `0${d.slice(2)}` : d }
export const goodPhone = p => /^0\d{9}$/.test(p)
/** Hồ sơ đang có số này, null là chưa có. */
export function useOld(phone) {
  const [old, setOld] = useState(null), ok = goodPhone(phone)
  useEffect(() => { setOld(null); if (!ok) return; let on = true; checkInboxPhone(phone).then(r => on && setOld(r.data.customer)).catch(() => {}); return () => { on = false } }, [phone, ok])
  return old
}
/** Chương trình, bài, mẫu quảng cáo chọn được cho một trang. */
export function useChoices(page) {
  const { base } = useTruc(), source = base.pages.find(p => p.code === page)?.source
  return useMemo(() => { const d = base.choices, items = d.items.filter(p => p.sources.includes(source)); return { ...d, items, all: d.items, need: d.need && items.length > 0, origins: d.origins.filter(o => o.sources.includes(source)) } }, [base, source])
}

/** Ô Hiển thị: tên và cách lọc. sla: số phút phải trả lời. */
export const VIEWS = (me, sla) => [
  ['', 'Tất cả', () => true], ['tre', 'Chờ quá hạn', c => c.wait > sla], ['cho', 'Đang chờ trả lời', c => c.wait !== null], ['un', 'Chưa đọc', c => c.unread > 0], ['me', 'Của tôi', c => c.user === me], ['ko', 'Chưa ai nhận', c => !c.user && c.status !== 'xong'],
  ['nhan', 'Đến giờ nhắn lại', c => c.due], ['anh', 'Thiếu ảnh', c => !c.has_photo && !c.customer && !c.reason], ['so', 'Thiếu số', c => !c.phone && !c.customer && !c.reason],
  ['win', 'Sắp hết giờ trả lời', c => c.left && c.left[1] > 0 && c.left[1] <= 24 && c.status !== 'xong'], ['hen', 'Sắp có lịch hẹn', c => c.ahead], ['lo', 'Lỡ hẹn', c => c.missed],
]
/** Khách đang chờ lên trước, chờ lâu nhất trên cùng; đến giờ nhắn lại; rồi tin mới nhất. */
export const order = (a, b) => (b.wait ?? -1) - (a.wait ?? -1) || b.due - a.due || (a.last_at < b.last_at ? 1 : -1)
export const useTags = () => useCatalog('inbox_tag')
export const match = (c, q) => { const w = plain(q).split(' ').filter(Boolean), t = plain(`${c.name} ${c.customer_name} ${c.phone} ${c.last_text} ${c.note}`); return w.every(k => t.includes(k)) }
