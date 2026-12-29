import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconArrowDown, IconArrowUp, IconInfoCircle, IconPencil, IconPlus, IconTrash } from '@tabler/icons-react'
import { createCatalogItem, deleteCatalogItem, getCatalog, updateCatalogItem } from '../../api/cauhinh'
import useConfigStore, { catalogOptions, useCatalog, useSetting } from '../../store/configStore'
import { getStepTimes } from '../../api/marketing2'
import { dur, stepMinutes, useWork } from '../marketing/viec/gio'
import SaveBar from './SaveBar'
import { Dialog, Field, Head, LoadError, Loading, Switch, showErr } from './ui'

const KIND = [['lam', 'Làm'], ['duyet', 'Duyệt'], ['dang', 'Đăng']], COND = [['', 'Luôn có'], ['med', 'Khi có chuyên môn hoặc ảnh khách']]
const step = (name, dept, time, unit, kind) => ({ key: '', name, dept, time, unit, kind, cond: '', strict: false, shoot: false, src: false })
const UNIT = [['gio', 'giờ'], ['ngay', 'ngày']], DETAIL = [['', 'Không có'], ['canh', 'Storyboard theo cảnh'], ['anh', 'Nội dung từng ảnh']]

const OUT = [['', 'Không tính'], ['video', 'Video'], ['anh', 'Ảnh'], ['qc', 'Mẫu quảng cáo']]

/** Quy trình từng loại việc của Marketing. Mỗi bước là một cột trên kanban. */
export default function QuyTrinhPage({ onDirty }) {
  const depts = useCatalog('mkt_dept')
  const [rows, setRows] = useState(null), [failed, setFailed] = useState(false), [id, setId] = useState(null), [draft, setDraft] = useState(null), [busy, setBusy] = useState(false), [form, setForm] = useState(null), [del, setDel] = useState(false)
  const load = useCallback(() => { setFailed(false); return getCatalog('mkt_type').then(r => setRows(r.data)).catch(() => setFailed(true)) }, [])
  useEffect(() => { load() }, [load])
  const work = useWork(), gap = useSetting('mkt.real_gap', 20), [real, setReal] = useState({})
  const cur = rows?.find(r => r.id === id) ?? rows?.[0], steps = draft ?? cur?.data.steps ?? []
  const dirty = !!draft && JSON.stringify(draft) !== JSON.stringify(cur?.data.steps)
  useEffect(() => { let on = true; setReal({}); if (cur?.code) getStepTimes(cur.code).then(r => on && setReal(r.data)).catch(() => {}); return () => { on = false } }, [cur?.code])
  useEffect(() => { onDirty?.(dirty); return () => onDirty?.(false) }, [dirty, onDirty])

  const run = async (fn, msg) => {
    setBusy(true)
    try { const r = await fn(); toast.success(msg); await load(); useConfigStore.getState().reload().catch(() => {}); return r } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  const set = (i, v) => setDraft(steps.map((s, k) => (k === i ? { ...s, ...v } : s)))
  const move = (i, n) => { const l = [...steps], [x] = l.splice(i, 1); l.splice(i + n, 0, x); setDraft(l) }
  const save = () => run(() => updateCatalogItem('mkt_type', cur.id, { data: { ...cur.data, steps } }), 'Đã lưu quy trình').then(r => r && setDraft(null))
  const submit = async () => {
    const name = form.name.trim()
    if (!name) return toast.error('Nhập tên loại việc.')
    const first = depts.find(d => d.code === 'content')?.code ?? depts[0]?.code, lead = depts.find(d => d.code === 'lead')?.code ?? first, post = depts.find(d => d.code === 'social')?.code ?? first
    const r = await run(() => (form.id ? updateCatalogItem('mkt_type', form.id, { name }) : createCatalogItem('mkt_type', { name, data: { steps: [step('Làm', first, 1, 'ngay', 'lam'), step('Lead duyệt', lead, 2, 'gio', 'duyet'), step('Đăng', post, 1, 'gio', 'dang')] } })), form.id ? 'Đã đổi tên' : `Đã thêm "${name}"`)
    if (r) { setForm(null); if (!form.id) setId(r.data.id) }
  }
  const wrong = steps[0]?.kind !== 'lam' || steps[0]?.cond ? 'Bước đầu tiên phải là kiểu Làm và luôn có.' : steps.slice(0, -1).some(s => s.kind === 'dang') ? 'Kiểu Đăng chỉ dùng cho bước cuối.' : steps.at(-1)?.kind !== 'dang' ? 'Bước cuối nên là kiểu Đăng, để việc kết thúc bằng link bài.' : ''

  return <>
    <Head title="Quy trình, kanban"><button className="cd-btn p" disabled={!rows || dirty} onClick={() => setForm({ name: '' })}><IconPlus size={16} />Thêm loại việc</button></Head>
    {failed ? <LoadError onRetry={load} /> : !cur ? <Loading /> : <>
      <div className="cd-bar" style={{ alignItems: 'center' }}>
        <select className="cd-in" aria-label="Loại việc" disabled={dirty} title={dirty ? 'Lưu hoặc bỏ thay đổi trước' : undefined} value={cur.id} onChange={e => { setId(+e.target.value); setDraft(null) }}>{rows.map(r => <option key={r.id} value={r.id}>{r.name}{r.is_active ? '' : ' (đã ngưng)'}</option>)}</select>
        <button className="cd-ib" aria-label="Đổi tên loại việc" title="Đổi tên" onClick={() => setForm({ id: cur.id, name: cur.name })}><IconPencil size={16} /></button>
        <button className="cd-ib" aria-label="Xoá loại việc" disabled={!!cur.used} style={{ opacity: cur.used ? .3 : 1 }} title={cur.used ? `Đang có ${cur.used} việc, chỉ ngưng được` : 'Xoá'} onClick={() => setDel(true)}><IconTrash size={16} /></button>
        <label style={{ display: 'inline-flex', gap: 8, alignItems: 'center' }}><Switch label="Đang dùng" checked={cur.is_active} disabled={busy} onChange={v => run(() => updateCatalogItem('mkt_type', cur.id, { is_active: v }), v ? 'Đã dùng lại' : 'Đã ngưng, việc đang chạy vẫn chạy tiếp')} />Đang dùng</label>
        <label style={{ display: 'inline-flex', gap: 8, alignItems: 'center', whiteSpace: 'nowrap' }} title="Để tính sản lượng quay dựng, thiết kế. Mẫu quảng cáo làm xong thì tự vào màn Mẫu quảng cáo.">Tính là<select className="cd-in" style={{ width: 'auto' }} aria-label="Tính sản lượng là" disabled={busy || dirty} value={cur.data.out ?? ''} onChange={e => run(() => updateCatalogItem('mkt_type', cur.id, { data: { ...cur.data, out: e.target.value } }), 'Đã lưu')}>{OUT.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <label style={{ display: 'inline-flex', gap: 8, alignItems: 'center', whiteSpace: 'nowrap' }} title="Người làm mô tả từng cảnh hoặc từng ảnh trong việc này">Nội dung chi tiết<select className="cd-in" style={{ width: 'auto' }} aria-label="Nội dung chi tiết" disabled={busy || dirty} value={cur.data.detail ?? ''} onChange={e => run(() => updateCatalogItem('mkt_type', cur.id, { data: { ...cur.data, detail: e.target.value } }), 'Đã lưu')}>{DETAIL.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
        <label style={{ display: 'inline-flex', gap: 8, alignItems: 'center' }} title="Đối tượng, điều khách lo, bằng chứng... Danh sách mục đặt ở Yêu cầu, lỗi, kiểm tra"><Switch label="Mục đề bài" checked={!!cur.data.brief} disabled={busy || dirty} onChange={v => run(() => updateCatalogItem('mkt_type', cur.id, { data: { ...cur.data, brief: v } }), v ? 'Việc loại này có thêm các mục đề bài' : 'Đã bỏ các mục đề bài')} />Mục đề bài</label>
        <span className="cd-r cd-mut">{steps.length} bước, tổng {dur(steps.reduce((a, s) => a + (stepMinutes(s, work.day) || 0), 0), work.day)}</span>
      </div>
      <div className="cd-tw" style={{ flex: 'none' }}><table><thead><tr><th>Thứ tự</th><th>Tên bước</th><th>Bộ phận</th><th>Kiểu</th><th>Thời gian làm</th><th title="Mức giữa các lần làm gần nhất, từ lúc nhận bước tới lúc bấm Xong, trừ giờ nghỉ, gồm cả lúc việc nằm chờ">Làm thật gần đây</th><th title="Chưa có tư liệu gốc thì việc không chuyển sang bước này được">Cần tư liệu gốc</th><th>Khi nào có</th><th title="Lead không bấm thay được">Chỉ bộ phận này</th><th title="Việc tới bước này thì hiện ở Lịch quay để xếp">Xếp lịch quay</th><th aria-label="Thao tác" /></tr></thead>
        <tbody>{steps.map((s, i) => <tr key={s.key || `m${i}`}>
          <td style={{ whiteSpace: 'nowrap' }}><button className="cd-ib" aria-label={`Đưa ${s.name} lên`} disabled={!i} style={{ opacity: i ? 1 : .3 }} onClick={() => move(i, -1)}><IconArrowUp size={16} /></button><button className="cd-ib" aria-label={`Đưa ${s.name} xuống`} disabled={i === steps.length - 1} style={{ opacity: i < steps.length - 1 ? 1 : .3 }} onClick={() => move(i, 1)}><IconArrowDown size={16} /></button></td>
          <td style={{ minWidth: 170 }}><input className="cd-in" aria-label="Tên bước" maxLength={60} value={s.name} onChange={e => set(i, { name: e.target.value })} /></td>
          <td style={{ minWidth: 150 }}><select className="cd-in" aria-label="Bộ phận" value={s.dept} onChange={e => set(i, { dept: e.target.value })}>{catalogOptions(depts, s.dept).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></td>
          <td style={{ minWidth: 118 }}><select className="cd-in" aria-label="Kiểu" value={s.kind} onChange={e => set(i, { kind: e.target.value })}>{KIND.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></td>
          <td><span style={{ display: 'inline-flex', gap: 6 }}><input className="cd-in num" style={{ width: 70 }} type="number" min={0.25} step={0.25} max={400} aria-label={`Thời gian ${s.name}`} value={s.time} onChange={e => set(i, { time: e.target.value === '' ? '' : Number(e.target.value) })} />
            <select className="cd-in" style={{ width: 82 }} aria-label={`Đơn vị ${s.name}`} value={s.unit} onChange={e => set(i, { unit: e.target.value })}>{UNIT.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></span></td>
          <td style={{ whiteSpace: 'nowrap' }}><Real x={real[s.key]} base={stepMinutes(s, work.day)} day={work.day} gap={gap} use={m => set(i, m % work.day ? { time: Math.max(0.25, Math.round(m / 15) / 4), unit: 'gio' } : { time: m / work.day, unit: 'ngay' })} /></td>
          <td>{i > 0 && s.kind === 'lam' ? <Switch label={`Cần tư liệu gốc cho bước ${s.name}`} checked={!!s.src} onChange={src => set(i, { src })} /> : <span className="cd-mut">—</span>}</td>
          <td style={{ minWidth: 215 }}><select className="cd-in" aria-label="Khi nào có" value={s.cond} onChange={e => set(i, { cond: e.target.value })}>{COND.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></td>
          <td><Switch label={`Chỉ bộ phận này làm bước ${s.name}`} checked={s.strict} onChange={strict => set(i, { strict })} /></td>
          <td><Switch label={`Xếp lịch quay cho bước ${s.name}`} checked={!!s.shoot} onChange={shoot => set(i, { shoot })} /></td>
          <td className="n"><button className="cd-ib" aria-label={`Xoá bước ${s.name}`} disabled={steps.length < 2} onClick={() => setDraft(steps.filter((_, k) => k !== i))}><IconTrash size={16} /></button></td>
        </tr>)}</tbody></table>
        <div style={{ padding: 12 }}><button className="cd-btn" disabled={steps.length >= 15} onClick={() => setDraft([...steps.slice(0, -1), step(`Bước ${steps.length}`, steps[0].dept, 4, 'gio', 'lam'), ...steps.slice(-1)])}><IconPlus size={16} />Thêm bước</button></div></div>
      {wrong && <div className="cd-note" style={{ marginTop: 10 }}><IconInfoCircle size={17} style={{ flex: 'none', marginTop: 2 }} />{wrong}</div>}
      <div className="cd-mut" style={{ margin: '10px 4px' }}>Mỗi bước là một cột trên kanban. Việc đang chạy giữ quy trình cũ, việc tạo sau khi lưu mới theo quy trình này. Giờ làm: {work.text}, 1 ngày là {dur(work.day, 1e9)}. Đổi giờ làm ở trang Quy định, phần Marketing.</div>
    </>}
    <SaveBar form={{ dirty, busy, discard: () => setDraft(null), save }} />
    {form && <Dialog title={form.id ? 'Đổi tên loại việc' : 'Thêm loại việc'} busy={busy} onClose={() => setForm(null)} onSubmit={submit}><Field label="Tên" help={form.id ? undefined : 'Có sẵn 3 bước Làm, Lead duyệt, Đăng. Sửa thêm sau.'}><input autoFocus className="cd-in" maxLength={100} placeholder="Ví dụ: Podcast" value={form.name} onChange={e => setForm({ ...form, name: e.target.value })} /></Field></Dialog>}
    {del && <Dialog title={`Xoá "${cur.name}"?`} danger submitText="Xoá" busy={busy} onClose={() => setDel(false)} onSubmit={async () => { if (await run(() => deleteCatalogItem('mkt_type', cur.id), 'Đã xoá')) { setDel(false); setId(null) } }}><div>Xoá hẳn loại việc và quy trình của nó, không lấy lại được.</div></Dialog>}
  </>
}

/** Thời gian làm thật của một bước, lệch nhiều so với mặc định thì tô đỏ và cho lấy làm mặc định. */
function Real({ x, base, day, gap, use }) {
  if (!x?.minutes && x?.minutes !== 0) return <span className="cd-mut">{x ? `Mới ${x.n} lần làm` : 'Chưa có'}</span>
  const off = Math.abs(x.minutes - base) > Math.max(30, base * gap / 100)
  return <span style={{ display: 'inline-flex', gap: 8, alignItems: 'center' }}><span style={off ? { color: '#b91c1c' } : undefined}>{dur(x.minutes, day)}</span><span className="cd-mut">{x.n} lần</span>{off && x.minutes >= 15 && <button type="button" className="cd-btn" onClick={() => use(x.minutes)}>Dùng số này</button>}</span>
}
