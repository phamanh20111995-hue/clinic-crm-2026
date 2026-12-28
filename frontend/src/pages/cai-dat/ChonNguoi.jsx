import { useState } from 'react'
import { getRoleLabel } from '../../utils/rolesV2'

/** Ô chọn một hoặc nhiều nhân sự trong danh mục. f.from: chỉ chọn trong số người ở ô kia (trống thì theo vai của mục). */
export default function ChonNguoi({ f, users, data, setData }) {
  const [q, setQ] = useState('')
  if (f.kind === 'user') {
    const pool = !f.from ? users : users.filter(u => (data[f.from]?.length ? data[f.from].includes(u.id) : data.roles?.includes(u.role)))
    return <select className="cd-in" aria-label={f.label} value={data[f.key] ?? ''} onChange={e => setData({ [f.key]: e.target.value ? Number(e.target.value) : null })}>
      <option value="">Không chọn</option>{pool.map(u => <option key={u.id} value={u.id}>{u.display_name}</option>)}</select>
  }
  const on = data[f.key] ?? [], word = q.trim().toLowerCase()
  const list = users.filter(u => `${u.display_name} ${getRoleLabel(u.role)}`.toLowerCase().includes(word)).sort((a, b) => on.includes(b.id) - on.includes(a.id))
  const toggle = id => { const next = on.includes(id) ? on.filter(x => x !== id) : [...on, id]; setData({ [f.key]: next, ...(data.default && !next.includes(data.default) && { default: null }) }) }
  return <div>
    <input className="cd-in" placeholder="Tìm tên hoặc vai" aria-label="Tìm người" value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => { if (e.key === 'Enter') e.preventDefault() }} />
    <div className="cd-checks" style={{ gridTemplateColumns: '1fr', maxHeight: 190, overflow: 'auto', marginTop: 8 }}>
      {list.map(u => <label key={u.id}><input type="checkbox" checked={on.includes(u.id)} onChange={() => toggle(u.id)} />{u.display_name} <span className="cd-mut cd-sm">{getRoleLabel(u.role)}</span></label>)}
      {!list.length && <span className="cd-mut">Không tìm thấy ai.</span>}
    </div>
  </div>
}
