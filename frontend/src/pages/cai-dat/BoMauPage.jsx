import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconArrowDown, IconArrowUp, IconPencil, IconPlus, IconTrash } from '@tabler/icons-react'
import { createCatalogItem, deleteCatalogItem, getCatalog, updateCatalogItem } from '../../api/cauhinh'
import useConfigStore, { catalogOptions, useCatalog } from '../../store/configStore'
import { stepMinutes, useWork } from '../marketing/viec/gio'
import SaveBar from './SaveBar'
import { Dialog, Field, Head, LoadError, Loading, Switch, showErr } from './ui'

/** Bộ nội dung mẫu: chọn khi thêm chương trình hoặc tạo việc hàng loạt thì sinh sẵn các việc này. */
export default function BoMauPage({ onDirty }) {
  const { day } = useWork(), types = useCatalog('mkt_type'), stages = useCatalog('mkt_stage'), pillars = useCatalog('mkt_pillar'), channels = useCatalog('mkt_channel')
  const [rows, setRows] = useState(null), [failed, setFailed] = useState(false), [id, setId] = useState(null), [draft, setDraft] = useState(null), [busy, setBusy] = useState(false), [form, setForm] = useState(null), [del, setDel] = useState(false)
  const load = useCallback(() => { setFailed(false); return getCatalog('mkt_template').then(r => setRows(r.data)).catch(() => setFailed(true)) }, [])
  useEffect(() => { load() }, [load])
  const cur = rows?.find(r => r.id === id) ?? rows?.[0], items = draft ?? cur?.data.items ?? []
  const dirty = !!draft && JSON.stringify(draft) !== JSON.stringify(cur?.data.items)
  useEffect(() => { onDirty?.(dirty); return () => onDirty?.(false) }, [dirty, onDirty])
  const run = async (fn, msg) => {
    setBusy(true)
    try { const r = await fn(); toast.success(msg); await load(); useConfigStore.getState().reload().catch(() => {}); return r } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  const first = l => l.find(i => i.is_active)?.code ?? '', blank = days => ({ title: '', type: first(types), stage: '', pillar: '', days, channels: [first(channels)].filter(Boolean) })
  const set = (i, v) => setDraft(items.map((s, k) => (k === i ? { ...s, ...v } : s)))
  const move = (i, n) => { const l = [...items], [x] = l.splice(i, 1); l.splice(i + n, 0, x); setDraft(l) }
  const save = () => run(() => updateCatalogItem('mkt_template', cur.id, { data: { items } }), 'Đã lưu bộ mẫu').then(r => r && setDraft(null))
  const submit = async () => {
    const name = form.name.trim()
    if (!name) return toast.error('Nhập tên bộ mẫu.')
    const r = await run(() => (form.id ? updateCatalogItem('mkt_template', form.id, { name }) : createCatalogItem('mkt_template', { name, data: { items: [{ ...blank(14), title: 'Bài giới thiệu {dv}' }] } })), form.id ? 'Đã đổi tên' : `Đã thêm "${name}"`)
    if (r) { setForm(null); if (!form.id) setId(r.data.id) }
  }
  const need = code => Math.ceil((types.find(t => t.code === code)?.data.steps ?? []).filter(s => !s.cond).slice(1).reduce((a, s) => a + stepMinutes(s, day), 0) / day)
  const pick = (i, k, list, label, empty) => <select className="cd-in" aria-label={label} value={items[i][k]} onChange={e => set(i, { [k]: e.target.value })}>{empty && <option value="">{empty}</option>}{catalogOptions(list, items[i][k]).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select>

  return <>
    <Head title="Bộ nội dung mẫu"><button className="cd-btn p" disabled={!rows || dirty} onClick={() => setForm({ name: '' })}><IconPlus size={16} />Thêm bộ mẫu</button></Head>
    {failed ? <LoadError onRetry={load} /> : !rows ? <Loading /> : !cur ? <div className="cd-em">Chưa có bộ mẫu nào.</div> : <>
      <div className="cd-bar" style={{ alignItems: 'center' }}>
        <select className="cd-in" aria-label="Bộ mẫu" disabled={dirty} title={dirty ? 'Lưu hoặc bỏ thay đổi trước' : undefined} value={cur.id} onChange={e => { setId(+e.target.value); setDraft(null) }}>{rows.map(r => <option key={r.id} value={r.id}>{r.name}{r.is_active ? '' : ' (đã ngưng)'}</option>)}</select>
        <button className="cd-ib" aria-label="Đổi tên bộ mẫu" title="Đổi tên" onClick={() => setForm({ id: cur.id, name: cur.name })}><IconPencil size={16} /></button>
        <button className="cd-ib" aria-label="Xoá bộ mẫu" title="Xoá" onClick={() => setDel(true)}><IconTrash size={16} /></button>
        <label style={{ display: 'inline-flex', gap: 8, alignItems: 'center' }}><Switch label="Đang dùng" checked={cur.is_active} disabled={busy} onChange={v => run(() => updateCatalogItem('mkt_template', cur.id, { is_active: v }), v ? 'Đã dùng lại' : 'Đã ngưng')} />Đang dùng</label>
        <span className="cd-r cd-mut">{items.length} việc</span>
      </div>
      <div className="cd-tw" style={{ flex: 'none' }}><table><thead><tr><th>Thứ tự</th><th>Tên việc, kênh đăng</th><th>Loại việc</th><th>Giai đoạn khách</th><th>Trụ cột</th><th>Đăng sau (ngày)</th><th aria-label="Thao tác" /></tr></thead>
        <tbody>{items.map((x, i) => <tr key={i}>
          <td style={{ whiteSpace: 'nowrap' }}><button className="cd-ib" aria-label={`Đưa việc ${i + 1} lên`} disabled={!i} style={{ opacity: i ? 1 : .3 }} onClick={() => move(i, -1)}><IconArrowUp size={16} /></button><button className="cd-ib" aria-label={`Đưa việc ${i + 1} xuống`} disabled={i === items.length - 1} style={{ opacity: i < items.length - 1 ? 1 : .3 }} onClick={() => move(i, 1)}><IconArrowDown size={16} /></button></td>
          <td style={{ minWidth: 330, padding: '9px 12px' }}><input className="cd-in" aria-label={`Tên việc ${i + 1}`} maxLength={150} value={x.title} onChange={e => set(i, { title: e.target.value })} /><div className="cd-days" style={{ marginTop: 6 }} role="group" aria-label={`Kênh việc ${i + 1}`}>{channels.filter(c => c.is_active || x.channels.includes(c.code)).map(c => { const on = x.channels.includes(c.code); return <button key={c.code} type="button" aria-pressed={on} className={on ? 'on' : ''} onClick={() => set(i, { channels: on ? x.channels.filter(k => k !== c.code) : [...x.channels, c.code] })}>{c.name}</button> })}</div></td>
          <td style={{ minWidth: 165 }}>{pick(i, 'type', types, `Loại việc ${i + 1}`)}</td><td style={{ minWidth: 150 }}>{pick(i, 'stage', stages, `Giai đoạn việc ${i + 1}`, 'Chưa chọn')}</td><td style={{ minWidth: 170 }}>{pick(i, 'pillar', pillars, `Trụ cột việc ${i + 1}`, 'Chưa chọn')}</td>
          <td><input className="cd-in num" style={{ width: 74 }} type="number" min={0} max={365} aria-label={`Số ngày việc ${i + 1}`} value={x.days} onChange={e => set(i, { days: e.target.value === '' ? '' : parseInt(e.target.value, 10) })} />{x.days !== '' && x.days < need(x.type) && <div className="cd-mut cd-sm" style={{ color: '#b45309', whiteSpace: 'normal' }}>Quy trình cần {need(x.type)} ngày</div>}</td>
          <td className="n"><button className="cd-ib" aria-label={`Xoá việc ${i + 1}`} disabled={items.length < 2} onClick={() => setDraft(items.filter((_, k) => k !== i))}><IconTrash size={16} /></button></td>
        </tr>)}</tbody></table>
        <div style={{ padding: 12 }}><button className="cd-btn" disabled={items.length >= 40} onClick={() => setDraft([...items, blank(items.at(-1)?.days || 14)])}><IconPlus size={16} />Thêm việc</button></div></div>
      <div className="cd-mut" style={{ margin: '10px 4px' }}>Viết {'{dv}'} vào chỗ cần thay bằng tên dịch vụ của chương trình. Đăng sau là tính từ ngày bắt đầu chọn lúc tạo. Sửa bộ mẫu không đổi các việc đã tạo.</div>
    </>}
    <SaveBar form={{ dirty, busy, discard: () => setDraft(null), save }} />
    {form && <Dialog title={form.id ? 'Đổi tên bộ mẫu' : 'Thêm bộ mẫu'} busy={busy} onClose={() => setForm(null)} onSubmit={submit}><Field label="Tên" help={form.id ? undefined : 'Có sẵn một việc, thêm các việc khác sau.'}><input autoFocus className="cd-in" maxLength={100} placeholder="Ví dụ: Khai trương cơ sở mới" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></Field></Dialog>}
    {del && <Dialog title={`Xoá "${cur.name}"?`} danger submitText="Xoá" busy={busy} onClose={() => setDel(false)} onSubmit={async () => { if (await run(() => deleteCatalogItem('mkt_template', cur.id), 'Đã xoá')) { setDel(false); setId(null); setDraft(null) } }}><div>Xoá hẳn bộ mẫu, không lấy lại được. Các việc đã tạo từ bộ này vẫn giữ nguyên.</div></Dialog>}
  </>
}
