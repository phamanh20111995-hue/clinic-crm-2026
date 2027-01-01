import { useState, useEffect, useCallback } from 'react'
import toast from 'react-hot-toast'
import { IconHeartHandshake, IconHourglassLow, IconPencil, IconPlus, IconTrash } from '@tabler/icons-react'
import { getCareRules, saveCareRule, deleteCareRule } from '../../api/cauhinh'
import api from '../../api/client'
import useSettingsForm from './useSettingsForm'
import SaveBar from './SaveBar'
import { Dialog, Field, Head, Loading, LoadError, showErr } from './ui'

const LOW = 'care.low_sessions'
const KEEP = 'care.keep_days', MSG = 'care.message', KEYS = [LOW, KEEP, MSG], CACH = [['goi', 'Nhân viên gọi'], ['tin', 'Gửi tin nhắn mẫu'], ['lich', 'Nhắc đặt lịch']]
const DAYS = [['rebook_days', 'Nhắc đặt lịch buổi tiếp sau'], ['risk_days', 'Báo nguy cơ rơi khách sau']]

export default function ChamSocPage({ onDirty }) {
  const f = useSettingsForm(KEYS, null, onDirty)
  const [rows, setRows] = useState(null)
  const [failed, setFailed] = useState(false)
  const [services, setServices] = useState([])
  const [form, setForm] = useState(null)
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => { setFailed(false); getCareRules().then(r => setRows(r.data)).catch(() => setFailed(true)) }, [])
  useEffect(() => { load(); api.get('/api/services/').then(r => setServices(r.data.results ?? r.data)).catch(() => {}) }, [load])

  const run = async (fn, msg) => {
    setBusy(true)
    try { const r = await fn(); setRows(r.data); setForm(null); toast.success(msg) } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  const suaMoc = (i, v) => setForm(x => ({ ...x, touches: x.touches.map((t, k) => (k === i ? { ...t, ...v } : t)) }))
  const submit = () => {
    if (form.isNew && !form.service) { toast.error('Chọn dịch vụ.'); return }
    run(() => saveCareRule({ service: form.service, touches: form.touches.map(t => ({ ...t, days: Number(t.days) })), ...Object.fromEntries(DAYS.map(([k]) => [k, Number(form[k])])) }), 'Đã lưu nhịp chăm sóc')
  }
  const free = services.filter(s => !rows?.some(r => r.service === s.id))

  return (
    <>
      <Head title="Nhịp chăm sóc"><button className="cd-btn p" disabled={!rows || !free.length} onClick={() => setForm({ ...rows[0], service: '', isNew: true })}><IconPlus size={16} />Cài riêng cho dịch vụ</button></Head>
      {failed ? <LoadError onRetry={load} /> : !rows ? <Loading /> : (
        <section className="cd-card">
          <div className="cd-ct"><span className="cd-ci"><IconHeartHandshake size={17} /></span>Tính từ buổi điều trị gần nhất</div>
          <div style={{ overflow: 'auto' }}><table>
            <thead><tr><th>Dịch vụ</th><th>Các mốc hỏi thăm sau buổi</th><th className="n">Nhắc đặt lịch sau (ngày)</th><th className="n">Nguy cơ rơi sau (ngày)</th><th aria-label="Thao tác" /></tr></thead>
            <tbody>{rows.map(r => (
              <tr key={r.service ?? 0}><td>{r.service_name} {r.service == null && <span className="cd-mut cd-sm">(mọi dịch vụ chưa cài riêng)</span>}</td>
                <td>{r.touches.map(t => `${t.name} (${t.days} ngày)`).join(', ')}</td>{DAYS.map(([k]) => <td key={k} className="n">{r[k]}</td>)}
                <td className="n" style={{ whiteSpace: 'nowrap' }}><button className="cd-ib" aria-label={`Sửa ${r.service_name}`} onClick={() => setForm({ ...r })}><IconPencil size={16} /></button>
                  {r.service != null && <button className="cd-ib" aria-label={`Bỏ cài riêng ${r.service_name}`} title="Bỏ cài riêng, dùng mặc định" disabled={busy} onClick={() => run(() => deleteCareRule(r.service), `${r.service_name} dùng lại mặc định`)}><IconTrash size={16} /></button>}</td></tr>
            ))}</tbody>
          </table></div>
        </section>
      )}
      {f.info && (
        <section className="cd-card">
          <div className="cd-ct"><span className="cd-ci"><IconHourglassLow size={17} /></span>Sắp hết gói</div>
          <div className="cd-row"><div><b>Báo khi khách còn từ mấy buổi trở xuống</b><div className="cd-mut cd-sm">Để 0 thì không báo.</div></div>
            <input type="number" min={0} max={20} className="cd-in num" aria-label="Số buổi còn lại" value={f.value(LOW)} onChange={e => f.set(LOW, e.target.value === '' ? '' : Number(e.target.value))} /></div>
        </section>
      )}
      {f.info && <section className="cd-card"><div className="cd-ct"><span className="cd-ci"><IconHeartHandshake size={17} /></span>Hỏi thăm theo mốc</div>
        <div className="cd-row"><div><b>Tới mốc mà chưa gọi được thì giữ thêm mấy ngày</b><div className="cd-mut cd-sm">Hết số ngày này thì mốc đó coi như bỏ lỡ, chờ mốc sau.</div></div><input type="number" min={0} max={14} className="cd-in num" aria-label="Giữ thêm mấy ngày" value={f.value(KEEP)} onChange={e => f.set(KEEP, e.target.value === '' ? '' : Number(e.target.value))} /></div>
        <Field label="Tin nhắn mẫu chung" help="Phần mềm tự thay {ten}, {dich_vu}, {ngay}, {phong_kham}."><textarea className="cd-in" rows={3} maxLength={1000} value={f.value(MSG)} onChange={e => f.set(MSG, e.target.value)} /></Field></section>}
      <SaveBar form={f} />
      {form && (
        <Dialog width={620} title={form.isNew ? 'Cài riêng cho dịch vụ' : `Nhịp chăm sóc · ${form.service_name}`} busy={busy} onClose={() => setForm(null)} onSubmit={submit}>
          {form.isNew && <Field label="Dịch vụ"><select autoFocus className="cd-in" value={form.service} onChange={e => setForm({ ...form, service: Number(e.target.value) || '' })}><option value="">Chọn dịch vụ</option>{free.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>}
          <div className="cd-f"><span>Các mốc hỏi thăm, tính từ ngày làm</span>{form.touches.map((t, i) => <div key={i} style={{ display: 'grid', gridTemplateColumns: '76px minmax(0,1fr) 160px 32px', gap: 6, marginBottom: 6 }}>
            <input type="number" min={1} max={365} className="cd-in" aria-label={`Mốc ${i + 1}: sau mấy ngày`} title="Sau mấy ngày" value={t.days} onChange={e => suaMoc(i, { days: e.target.value })} />
            <input className="cd-in" maxLength={40} aria-label={`Mốc ${i + 1}: tên`} placeholder="Ví dụ: 1 tuần" value={t.name} onChange={e => suaMoc(i, { name: e.target.value })} />
            <select className="cd-in" aria-label={`Mốc ${i + 1}: cách làm`} value={t.way} onChange={e => suaMoc(i, { way: e.target.value })}>{CACH.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select>
            <button type="button" className="cd-ib" aria-label={`Bỏ mốc ${i + 1}`} disabled={form.touches.length < 2} onClick={() => setForm({ ...form, touches: form.touches.filter((_, k) => k !== i) })}><IconTrash size={16} /></button>
            <input className="cd-in" style={{ gridColumn: '1 / 4' }} maxLength={1000} aria-label={`Mốc ${i + 1}: tin nhắn mẫu`} placeholder="Tin nhắn mẫu riêng cho mốc này, bỏ trống thì dùng mẫu chung" value={t.text} onChange={e => suaMoc(i, { text: e.target.value })} /></div>)}
            {form.touches.length < 8 && <div><button type="button" className="cd-btn s" onClick={() => setForm({ ...form, touches: [...form.touches, { days: Number(form.touches.at(-1)?.days || 0) + 7, name: '', way: 'goi', text: '' }] })}>Thêm mốc</button></div>}</div>
          {DAYS.map(([k, l]) => <Field key={k} label={`${l} (ngày)`}><input type="number" min={1} max={365} className="cd-in num" value={form[k]} onChange={e => setForm({ ...form, [k]: e.target.value })} /></Field>)}
        </Dialog>
      )}
    </>
  )
}
