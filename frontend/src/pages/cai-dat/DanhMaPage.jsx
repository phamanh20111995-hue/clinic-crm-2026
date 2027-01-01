import { useState, useEffect, useCallback } from 'react'
import toast from 'react-hot-toast'
import { IconCash, IconFileText, IconInfoCircle, IconPackage, IconPencil, IconPlus, IconReceipt, IconReceiptRefund, IconSpeakerphone } from '@tabler/icons-react'
import { getCodes, saveSettings } from '../../api/cauhinh'
import { getClinics } from '../../api/clinics'
import { Dialog, Field, Head, Loading, LoadError, showErr } from './ui'

const ICON = { contract: IconFileText, deposit: IconCash, refund: IconReceiptRefund, expense: IconReceipt, stock_entry: IconPackage, stock_use: IconPackage, stock_move: IconPackage, stock_scrap: IconPackage, stock_return: IconPackage, stock_count: IconPackage, mkt_task: IconSpeakerphone, mkt_request: IconSpeakerphone }
const DATES = [['', 'Không có'], ['YY', 'Năm, 2 số'], ['YYYY', 'Năm, 4 số'], ['YYMM', 'Năm + tháng (YYMM)'], ['YYYYMM', 'Năm + tháng (YYYYMM)'], ['YYMMDD', 'Ngày (YYMMDD)'], ['YYYYMMDD', 'Ngày (YYYYMMDD)']]
const RESETS = [['none', 'Không đếm lại'], ['year', 'Đếm lại mỗi năm'], ['month', 'Đếm lại mỗi tháng'], ['day', 'Đếm lại mỗi ngày']]
const resetLabel = (r) => RESETS.find(x => x[0] === r)[1]

function sample({ prefix, date, digits }) {
  const d = new Date(), y = String(d.getFullYear()), m = String(d.getMonth() + 1).padStart(2, '0'), day = String(d.getDate()).padStart(2, '0')
  const part = date.replace('YYYY', y).replace('YY', y.slice(2)).replace('MM', m).replace('DD', day)
  return [prefix.trim().toUpperCase() || '…', part, '1'.padStart(Number(digits) || 3, '0')].filter(Boolean).join('-')
}

export default function DanhMaPage() {
  const [rows, setRows] = useState(null)
  const [failed, setFailed] = useState(false)
  const [clinics, setClinics] = useState([])
  const [form, setForm] = useState(null)     // {row, clinic, isNew, ...rule}
  const [busy, setBusy] = useState(false)
  const load = useCallback(() => { setFailed(false); return getCodes().then(r => setRows(r.data)).catch(() => setFailed(true)) }, [])
  useEffect(() => { load(); getClinics().then(r => setClinics(r.data.results ?? r.data)) }, [load])

  const save = async (value, msg) => {
    setBusy(true)
    try { await saveSettings({ [form.row.key]: value }, form.clinic || null); toast.success(msg); setForm(null); await load() } catch (e) { showErr(e) } finally { setBusy(false) }
  }
  const submit = () => {
    if (form.clinic === '') { toast.error('Chọn cơ sở.'); return }
    save({ prefix: form.prefix, date: form.date, reset: form.reset, digits: Number(form.digits) }, 'Đã lưu quy tắc mã')
  }
  const set = (p) => setForm(f => ({ ...f, ...p }))
  const free = (r) => clinics.filter(c => !r.clinics.some(x => x.clinic === c.id))

  return (
    <>
      <Head title="Quy tắc đánh mã" />
      {failed ? <LoadError onRetry={load} /> : !rows ? <Loading /> : (
        <section className="cd-card">
          {rows.map(r => {
            const Icon = (ICON[r.kind] ?? IconFileText)
            return (
              <div key={r.kind} className="cd-row">
                <div style={{ display: 'flex', gap: 14, alignItems: 'center' }}>
                  <span className="cd-ci"><Icon size={17} /></span>
                  <div><b style={{ fontWeight: 600 }}>{r.label}</b><div className="cd-mut cd-sm">Mã kế tiếp · {resetLabel(r.rule.reset)}</div>
                    {r.per_clinic && <div className="cd-chips cd-sm" style={{ marginTop: 4, alignItems: 'center' }}>Cài riêng theo cơ sở:
                      {r.clinics.map(c => <button key={c.clinic} className="cd-tag vi" onClick={() => setForm({ row: r, clinic: c.clinic, name: c.name, ...c.rule })}>{c.name}: {c.next}</button>)}
                      {free(r).length > 0 && <button className="cd-btn s" onClick={() => setForm({ row: r, clinic: '', isNew: true, ...r.rule })}><IconPlus size={13} />Cơ sở</button>}</div>}
                  </div>
                </div>
                <div style={{ display: 'flex', gap: 14, alignItems: 'center' }}><span className="cd-mono">{r.next}</span>
                  <button className="cd-btn s" onClick={() => setForm({ row: r, clinic: null, ...r.rule })}><IconPencil size={14} />Sửa</button></div>
              </div>
            )
          })}
        </section>
      )}
      <div className="cd-note"><IconInfoCircle size={17} style={{ flex: 'none', marginTop: 2 }} />Đổi quy tắc không làm đổi mã đã cấp. Hai người tạo cùng lúc vẫn ra hai mã khác nhau.</div>

      {form && (
        <Dialog title={`${form.row.label}${form.name ? ` · ${form.name}` : ''}`} busy={busy} onClose={() => setForm(null)} onSubmit={submit}>
          {form.isNew && <Field label="Cơ sở"><select autoFocus className="cd-in" value={form.clinic} onChange={e => set({ clinic: e.target.value && Number(e.target.value) })}>
            <option value="">Chọn cơ sở</option>{free(form.row).map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select></Field>}
          <Field label="Tiền tố" help="1–6 chữ hoặc số."><input className="cd-in" maxLength={6} value={form.prefix} onChange={e => set({ prefix: e.target.value })} /></Field>
          <Field label="Thời gian trong mã"><select className="cd-in" value={form.date} onChange={e => set({ date: e.target.value })}>{DATES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
          <Field label="Đếm lại từ 1"><select className="cd-in" value={form.reset} onChange={e => set({ reset: e.target.value })}>{RESETS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>
          <Field label="Số chữ số"><input type="number" min={3} max={8} className="cd-in num" value={form.digits} onChange={e => set({ digits: e.target.value })} /></Field>
          <div>Kiểu mã: <span className="cd-mono">{sample(form)}</span></div>
          {form.name && <button type="button" className="cd-btn s" style={{ justifySelf: 'start' }} disabled={busy} onClick={() => save(null, `${form.name} dùng lại quy tắc chung`)}>Bỏ cài riêng, dùng quy tắc chung</button>}
        </Dialog>
      )}
    </>
  )
}
