import { useEffect, useState } from 'react'
import { getClosed } from '../../api/don'

const d = s => `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}`

/** Nhắc khi ngày hẹn rơi vào lúc cơ sở đóng cửa. Chỉ nhắc, không chặn. clinic trống thì theo cơ sở của người đặt. onPick(ngày): bấm chọn ngày mở lại. */
export default function ClosedNote({ clinic, date, time, onPick, style }) {
  const [c, setC] = useState(null)
  useEffect(() => {
    if (!date) return setC(null)
    let on = true
    const t = setTimeout(() => getClosed({ clinic: clinic ?? undefined, date, time: time || undefined }).then(r => on && setC(r.data.closed)).catch(() => on && setC(null)), 250)
    return () => { on = false; clearTimeout(t) }
  }, [clinic, date, time])
  if (!c) return null
  return <div role="status" style={{ background: '#fdefd9', color: '#78350f', borderRadius: 8, padding: '9px 12px', fontSize: 13, lineHeight: 1.5, ...style }}>
    <b>{c.clinic || 'Cơ sở'} đóng cửa:</b> {c.name}, {c.start === c.end ? d(c.start) : `${d(c.start).slice(0, 5)} đến ${d(c.end)}`}{c.part === 'sang' ? ', buổi sáng' : c.part === 'chieu' ? ', buổi chiều' : ''}. Mở lại {d(c.reopen)}.
    {onPick && <button type="button" onClick={() => onPick(c.reopen)} style={{ marginLeft: 6, border: '1px solid #e0b678', background: '#fff', color: '#78350f', borderRadius: 6, padding: '2px 8px', cursor: 'pointer', font: 'inherit' }}>Chọn ngày mở lại</button>}
    <div>Vẫn đặt được nếu đã hẹn riêng với khách.</div>
  </div>
}
