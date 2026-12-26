import { useState, useEffect, useCallback } from 'react'
import toast from 'react-hot-toast'
import { IconPencil, IconPlus, IconSearch, IconTrash } from '@tabler/icons-react'
import { getCatalog, createCatalogItem, updateCatalogItem, deleteCatalogItem } from '../../api/cauhinh'
import { getClinics } from '../../api/clinics'
import useConfigStore from '../../store/configStore'
import { ALERT_COLOR } from '../../utils/waitAlert'
import { Dialog, Field, Head, Loading, LoadError, Switch, showErr } from './ui'

const COLORS = ['#0369a1', '#15803d', '#92400e', '#7c3aed', '#be185d', '#dc2626', '#0f766e', '#475569']
const FROM = { cho: 'Khách đã đến, đang chờ', phong: 'Đang tư vấn hoặc điều trị', qua_gio: 'Quá giờ hẹn mà chưa đến' }
const LEVEL = { cam: 'Chữ cam', do: 'Chữ đỏ', nhay: 'Đỏ nhấp nháy' }

const KINDS = {
  source: { title: 'Nguồn khách', add: 'Thêm nguồn', ph: 'Ví dụ: Threads', used: 'Số khách' },
  group: { title: 'Nhóm khách', add: 'Thêm nhóm', ph: 'Ví dụ: Khách quen', used: 'Số khách', color: true },
  end_huy: { title: 'Lý do huỷ lịch', add: 'Thêm lý do', ph: 'Ví dụ: Khách bận', used: 'Số lượt' },
  end_khong_den: { title: 'Lý do không đến', add: 'Thêm lý do', ph: 'Ví dụ: Quên lịch', used: 'Số lượt' },
  end_chua_chot: { title: 'Lý do chưa chốt', add: 'Thêm lý do', ph: 'Ví dụ: Giá cao', used: 'Số lượt' },
  wait_rule: { title: 'Cảnh báo khách chờ', add: 'Thêm quy tắc', ph: 'Ví dụ: Khách đến trễ', rule: true },
}
const NEW_RULE = { from: 'cho', minutes: 15, level: 'do', message: '', clinic: null }

export default function DanhMucPage({ kind, embedded }) {
  const k = KINDS[kind]
  const [rows, setRows] = useState(null)
  const [failed, setFailed] = useState(false)
  const [clinics, setClinics] = useState([])
  const [q, setQ] = useState('')
  const [state, setState] = useState('')
  const [form, setForm] = useState(null)
  const [del, setDel] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const load = useCallback(() => {
    setFailed(false)
    return getCatalog(kind).then(r => setRows(r.data)).catch(() => setFailed(true))
  }, [kind])
  useEffect(() => { setRows(null); setQ(''); setState(''); load() }, [load])
  useEffect(() => { if (k.rule) getClinics().then(r => setClinics(r.data.results ?? r.data)) }, [k.rule])

  // Sửa xong: tải lại bảng + cấu hình chung để các màn khác thấy ngay
  const run = async (fn, msg) => {
    setBusy(true)
    try {
      await fn()
      toast.success(msg)
      setForm(null); setDel(null)
      await load()
      useConfigStore.getState().reload().catch(() => {})
    } catch (e) { showErr(e) } finally { setBusy(false) }
  }

  const openForm = (r) => {
    setErr('')
    setForm(r ? { id: r.id, name: r.name, color: r.color || COLORS[0], order: r.order, data: { ...NEW_RULE, ...r.data } }
      : { name: '', color: COLORS[0], order: rows.length ? Math.max(...rows.map(x => x.order)) + 1 : 0, data: { ...NEW_RULE } })
  }
  const submit = () => {
    if (!form.name.trim()) { setErr('Nhập tên.'); return }
    if (k.rule && !(form.data.minutes >= 1 && form.data.minutes <= 240)) { setErr('Số phút từ 1 đến 240.'); return }
    const body = { name: form.name.trim(), order: Number(form.order) || 0, ...(k.color && { color: form.color }), ...(k.rule && { data: form.data }) }
    run(() => (form.id ? updateCatalogItem(kind, form.id, body) : createCatalogItem(kind, body)), form.id ? 'Đã lưu' : `Đã thêm "${body.name}"`)
  }
  const setData = (patch) => setForm(f => ({ ...f, data: { ...f.data, ...patch } }))

  const add = <button className="cd-btn p" disabled={!rows} onClick={() => openForm()}><IconPlus size={16} />{k.add}</button>
  const shown = (rows ?? []).filter(r => (!q || r.name.toLowerCase().includes(q.trim().toLowerCase())) && (!state || r.is_active === (state === 'on')))
  const clinicName = (id) => (id == null ? 'Mọi cơ sở' : clinics.find(c => c.id === id)?.name ?? `Cơ sở #${id}`)

  return (
    <>
      {!embedded && <Head title={k.title}>{add}</Head>}
      <div className="cd-bar">
        <div className="cd-find"><IconSearch size={16} /><input value={q} onChange={e => setQ(e.target.value)} placeholder="Tìm kiếm" aria-label="Tìm trong danh mục" /></div>
        <select className="cd-in" value={state} onChange={e => setState(e.target.value)} aria-label="Lọc trạng thái">
          <option value="">Trạng thái: Tất cả</option><option value="on">Đang dùng</option><option value="off">Đã ngưng</option>
        </select>
        {embedded && <div className="cd-r">{add}</div>}
      </div>

      {failed ? <LoadError onRetry={load} /> : !rows ? <Loading /> : (
        <div className="cd-tw">
          <table>
            <thead><tr>
              <th>Tên</th>
              {k.rule && <><th>Tính khi</th><th className="n">Quá (phút)</th><th>Mức</th><th>Cơ sở</th></>}
              {k.used && <th className="n">{k.used}</th>}
              <th className="n">Thứ tự</th><th>Dùng</th><th aria-label="Thao tác" />
            </tr></thead>
            <tbody>
              {shown.map(r => (
                <tr key={r.id} className={r.is_active ? '' : 'off'}>
                  <td>{k.color && <span className="cd-dot" style={{ background: r.color }} />}{r.name} {r.is_system && <span className="cd-tag">Hệ thống</span>}
                    {k.rule && r.data.message && <div className="cd-mut cd-sm">{r.data.message}</div>}</td>
                  {k.rule && <><td>{FROM[r.data.from]}</td><td className="n">{r.data.minutes}</td>
                    <td style={{ color: ALERT_COLOR[r.data.level], fontWeight: 600 }}>{LEVEL[r.data.level]}</td><td>{clinicName(r.data.clinic)}</td></>}
                  {k.used && <td className="n">{r.used}</td>}
                  <td className="n">{r.order}</td>
                  <td className="keep"><Switch checked={r.is_active} disabled={busy || r.is_system} label={`Dùng ${r.name}`}
                    onChange={v => run(() => updateCatalogItem(kind, r.id, { is_active: v }), v ? `Đã dùng lại "${r.name}"` : `Đã ngưng "${r.name}"`)} /></td>
                  <td className="n keep" style={{ whiteSpace: 'nowrap' }}>
                    <button className="cd-ib" aria-label={`Sửa ${r.name}`} title="Sửa" onClick={() => openForm(r)}><IconPencil size={16} /></button>
                    <button className="cd-ib" aria-label={`Xoá ${r.name}`} title={r.is_system ? 'Mục hệ thống, không xoá được' : r.used ? 'Đang dùng, chỉ ngưng được' : 'Xoá'}
                      disabled={r.is_system || !!r.used} style={{ opacity: r.is_system || r.used ? .3 : 1 }} onClick={() => setDel(r)}><IconTrash size={16} /></button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {!shown.length && <div className="cd-em">{rows.length ? 'Không có mục nào khớp.' : 'Chưa có mục nào.'}</div>}
        </div>
      )}

      {form && (
        <Dialog title={form.id ? `Sửa ${k.title.toLowerCase()}` : k.add} busy={busy} onClose={() => setForm(null)} onSubmit={submit}>
          <Field label="Tên" help={form.id && kind === 'group' ? 'Đổi tên thì hồ sơ các khách trong nhóm đổi theo.' : undefined}>
            <input autoFocus className={`cd-in${err === 'Nhập tên.' ? ' er' : ''}`} value={form.name} maxLength={100} placeholder={k.ph} onChange={e => { setErr(''); setForm({ ...form, name: e.target.value }) }} />
          </Field>
          {k.color && (
            <div className="cd-f"><span>Màu</span><div className="cd-cols">
              {COLORS.map(c => <button type="button" key={c} aria-label={`Màu ${c}`} className={form.color === c ? 'on' : ''} style={{ background: c }} onClick={() => setForm({ ...form, color: c })} />)}
              <input type="color" aria-label="Màu khác" value={form.color} onChange={e => setForm({ ...form, color: e.target.value })} />
            </div></div>
          )}
          {k.rule && <>
            <Field label="Tính khi">
              <select className="cd-in" value={form.data.from} onChange={e => setData({ from: e.target.value })}>{Object.entries(FROM).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            </Field>
            <Field label="Quá số phút"><input type="number" className="cd-in num" min={1} max={240} value={form.data.minutes} onChange={e => { setErr(''); setData({ minutes: parseInt(e.target.value, 10) || '' }) }} /></Field>
            <Field label="Mức cảnh báo">
              <select className="cd-in" value={form.data.level} onChange={e => setData({ level: e.target.value })}>{Object.entries(LEVEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select>
            </Field>
            <Field label="Lời nhắc cho lễ tân" help="Hiện khi rê chuột vào đồng hồ của lượt."><input className="cd-in" maxLength={120} value={form.data.message} placeholder="Ví dụ: Ra chào khách, báo thời gian chờ" onChange={e => setData({ message: e.target.value })} /></Field>
            <Field label="Cơ sở">
              <select className="cd-in" value={form.data.clinic ?? ''} onChange={e => setData({ clinic: e.target.value ? Number(e.target.value) : null })}>
                <option value="">Mọi cơ sở</option>{clinics.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
              </select>
            </Field>
          </>}
          <Field label="Thứ tự" help="Số nhỏ hiện trước."><input type="number" min={0} className="cd-in num" value={form.order} onChange={e => setForm({ ...form, order: e.target.value })} /></Field>
          {err && <div role="alert" style={{ color: '#b91c1c' }}>{err}</div>}
        </Dialog>
      )}

      {del && (
        <Dialog title={`Xoá "${del.name}"?`} danger submitText="Xoá" busy={busy} onClose={() => setDel(null)} onSubmit={() => run(() => deleteCatalogItem(kind, del.id), `Đã xoá "${del.name}"`)}>
          <div>Xoá hẳn khỏi danh mục, không lấy lại được. Chỉ muốn tạm ẩn thì tắt công tắc "Dùng".</div>
        </Dialog>
      )}
    </>
  )
}
