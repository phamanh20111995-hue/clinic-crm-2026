import { IconPlus, IconTrash, IconUsersGroup } from '@tabler/icons-react'
import { useCatalog } from '../../store/configStore'
import Control from './Control'

/** Nhóm bộ phận bấm một lần khi thêm ngày nghỉ chung. value: [{name, depts}] */
export default function NhomBoPhan({ value = [], onChange, disabled }) {
  const depts = useCatalog('work_dept').filter(d => d.is_active || value.some(g => g.depts.includes(d.code))).map(d => [d.code, d.name]), put = (i, v) => onChange(value.map((g, k) => (k === i ? { ...g, ...v } : g)))
  return <section className="cd-card">
    <div className="cd-ct"><span className="cd-ci"><IconUsersGroup size={17} /></span>Nhóm chọn nhanh khi thêm ngày nghỉ<button className="cd-btn s cd-r" disabled={disabled || value.length >= 10} onClick={() => onChange([...value, { name: '', depts: [] }])}><IconPlus size={15} />Thêm nhóm</button></div>
    {value.map((g, i) => <div className="cd-row col" key={i}>
      <div style={{ display: 'flex', gap: 8 }}><input className="cd-in" style={{ maxWidth: 260 }} maxLength={60} aria-label={`Tên nhóm ${i + 1}`} placeholder="Tên nhóm" value={g.name} disabled={disabled} onChange={e => put(i, { name: e.target.value })} />
        <button type="button" className="cd-ib" aria-label={`Bỏ nhóm ${g.name || i + 1}`} disabled={disabled} onClick={() => onChange(value.filter((_, k) => k !== i))}><IconTrash size={16} /></button></div>
      <Control kind={{ many: depts }} label={`Bộ phận trong nhóm ${g.name}`} value={g.depts} disabled={disabled} onChange={v => put(i, { depts: v })} />
    </div>)}
    {!value.length && <div className="cd-mut">Chưa có nhóm nào. Khi thêm ngày nghỉ sẽ chọn từng bộ phận.</div>}
  </section>
}
