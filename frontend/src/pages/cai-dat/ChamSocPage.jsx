import { useState, useEffect, useCallback } from 'react'
import toast from 'react-hot-toast'
import { IconHeartHandshake, IconHourglassLow, IconPencil, IconPlus, IconTrash } from '@tabler/icons-react'
import { getCareRules, saveCareRule, deleteCareRule } from '../../api/cauhinh'
import api from '../../api/client'
import useSettingsForm from './useSettingsForm'
import SaveBar from './SaveBar'
import { Dialog, Field, Head, Loading, LoadError, showErr } from './ui'

const LOW = 'care.low_sessions'
const KEYS = [LOW]
const DAYS = [['care_days', 'Gọi hỏi thăm sau'], ['rebook_days', 'Nhắc đặt lịch buổi tiếp sau'], ['risk_days', 'Báo nguy cơ rơi khách sau']]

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
  const submit = () => {
    if (form.isNew && !form.service) { toast.error('Chọn dịch vụ.'); return }
    run(() => saveCareRule({ service: form.service, ...Object.fromEntries(DAYS.map(([k]) => [k, Number(form[k])])) }), 'Đã lưu nhịp chăm sóc')
  }
  const free = services.filter(s => !rows?.some(r => r.service === s.id))

  return (
    <>
      <Head title="Nhịp chăm sóc"><button className="cd-btn p" disabled={!rows || !free.length} onClick={() => setForm({ ...rows[0], service: '', isNew: true })}><IconPlus size={16} />Cài riêng cho dịch vụ</button></Head>
      {failed ? <LoadError onRetry={load} /> : !rows ? <Loading /> : (
        <section className="cd-card">
          <div className="cd-ct"><span className="cd-ci"><IconHeartHandshake size={17} /></span>Tính từ buổi điều trị gần nhất</div>
          <div style={{ overflow: 'auto' }}><table>
            <thead><tr><th>Dịch vụ</th><th className="n">Hỏi thăm sau (ngày)</th><th className="n">Nhắc đặt lịch sau (ngày)</th><th className="n">Nguy cơ rơi sau (ngày)</th><th aria-label="Thao tác" /></tr></thead>
            <tbody>{rows.map(r => (
              <tr key={r.service ?? 0}><td>{r.service_name} {r.service == null && <span className="cd-mut cd-sm">(mọi dịch vụ chưa cài riêng)</span>}</td>
                {DAYS.map(([k]) => <td key={k} className="n">{r[k]}</td>)}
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
      <SaveBar form={f} />
      {form && (
        <Dialog title={form.isNew ? 'Cài riêng cho dịch vụ' : `Nhịp chăm sóc · ${form.service_name}`} busy={busy} onClose={() => setForm(null)} onSubmit={submit}>
          {form.isNew && <Field label="Dịch vụ"><select autoFocus className="cd-in" value={form.service} onChange={e => setForm({ ...form, service: Number(e.target.value) || '' })}><option value="">Chọn dịch vụ</option>{free.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>}
          {DAYS.map(([k, l]) => <Field key={k} label={`${l} (ngày)`}><input type="number" min={1} max={365} className="cd-in num" value={form[k]} onChange={e => setForm({ ...form, [k]: e.target.value })} /></Field>)}
        </Dialog>
      )}
    </>
  )
}
