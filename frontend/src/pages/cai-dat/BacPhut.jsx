import { useState } from 'react'
import { IconPlus, IconStairs, IconTrash } from '@tabler/icons-react'

const vnd = (n) => `${Math.round(n || 0).toLocaleString('vi-VN')}đ`
const num = (v) => (v === '' ? '' : Number(v))

/** Bảng bậc phút đi muộn: [[đến phút, đồng mỗi phút], ..., [null, đồng mỗi phút]] */
export default function BacPhut({ rows, onChange, onReset }) {
  const [minutes, setMinutes] = useState(12)
  const put = (i, col, v) => onChange(rows.map((r, k) => (k === i ? r.map((x, c) => (c === col ? v : x)) : r)))
  const add = () => { const last = rows[rows.length - 1], before = Number(rows[rows.length - 2]?.[0] ?? 0); onChange([...rows.slice(0, -1), [before + 5, last[1]], last]) }
  let low = 0, fine = 0
  for (const [top, price] of rows) {
    const to = top === null ? Infinity : Number(top)
    if (minutes > low) fine += (Math.min(minutes, to) - low) * Number(price)
    low = to
  }
  return (
    <section className="cd-card">
      <div className="cd-ct"><span className="cd-ci"><IconStairs size={17} /></span>Bảng mức trừ chung
        {onReset && <><span className="cd-tag vi">Cài riêng</span><button className="cd-btn s" onClick={onReset}>Dùng lại cài đặt chung</button></>}</div>
      <table>
        <thead><tr><th>Từ phút</th><th>Đến phút</th><th>Trừ mỗi phút</th><th aria-label="Thao tác" /></tr></thead>
        <tbody>{rows.map(([top, price], i) => (
          <tr key={i}>
            <td>{i ? Number(rows[i - 1][0]) + 1 : 1}</td>
            <td>{top === null ? 'trở đi' : <input type="number" min={1} className="cd-in num" aria-label={`Đến phút, dòng ${i + 1}`} value={top} onChange={e => put(i, 0, num(e.target.value))} />}</td>
            <td><span className="cd-unit"><input type="number" min={0} step={1000} className="cd-in num" style={{ width: 110 }} aria-label={`Trừ mỗi phút, dòng ${i + 1}`} value={price} onChange={e => put(i, 1, num(e.target.value))} />đ</span></td>
            <td className="n">{top !== null && <button className="cd-ib" aria-label={`Xoá dòng ${i + 1}`} onClick={() => onChange(rows.filter((_, k) => k !== i))}><IconTrash size={16} /></button>}</td>
          </tr>
        ))}</tbody>
      </table>
      <div style={{ margin: '10px 0 12px' }}><button className="cd-btn s" disabled={rows.length >= 12} onClick={add}><IconPlus size={15} />Thêm mức</button></div>
      <div className="cd-unit">Một ngày đi muộn <input type="number" min={0} className="cd-in num" aria-label="Số phút thử" value={minutes} onChange={e => setMinutes(num(e.target.value))} /> phút thì trừ <b>{vnd(fine)}</b></div>
    </section>
  )
}
