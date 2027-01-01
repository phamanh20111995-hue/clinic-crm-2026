import { useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import api from '../../../api/client'
import { getUsersLite } from '../../../api/cauhinh'
import { previewExpense } from '../../../api/don'
import { createExpense, editExpense, uploadExpenseDoc } from '../../../api/expenses'
import { getPrograms } from '../../../api/marketing2'
import { Check, Field, Modal } from '../../../components/khung'
import useAuthStore from '../../../store/authStore'
import { catalogOptions, useCan, useCatalog, useSetting } from '../../../store/configStore'
import { CoSo, useClinics } from '../../schedule/don/Forms'
import { Chain, Notes, vnd, useLate } from '../../schedule/don/chung'

const HOW = [['cash', 'Tiền mặt'], ['transfer', 'Chuyển khoản'], ['installment', 'Trả góp']], NONE = []
const monthKey = (n = 0) => { const d = new Date(); d.setDate(1); d.setMonth(d.getMonth() + n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}` }
const fileName = u => decodeURIComponent(String(u).split('?')[0].split('/').pop() || 'file')

/** Khoản xin chi so với kế hoạch marketing tháng đã duyệt. Người ngoài Marketing chỉ thấy vượt hay không. */
function NganSach({ b, amount, month }) {
  if (!b) return null
  const m = `${+month.slice(5)}/${month.slice(0, 4)}`
  if (!b.has) return <Notes list={[`Tháng ${m} chưa có kế hoạch marketing được duyệt.`]} />
  if (b.left == null) return b.over && amount ? <Notes list={['Khoản này vượt ngân sách marketing của tháng.']} /> : null
  const left = b.left - amount
  return <div className={`kh-note${left < 0 ? ' wa' : ''}`}><div className="d-ns"><span>Kế hoạch tháng {m} đã duyệt, {b.kind === 'ads' ? 'quảng cáo' : 'chi phí khác'}</span><b>{vnd(b.plan)}</b><span>Đã xin, tính cả đang chờ</span><b>{vnd(b.asked)}</b><span>Khoản này</span><b>{vnd(amount)}</b><span>{left < 0 ? 'Vượt ngân sách' : 'Còn lại sau khoản này'}</span><b className={left < 0 ? 'kh-bad' : 'kh-good'}>{vnd(Math.abs(left))}</b></div></div>
}

/** Form đề xuất chi dùng chung cho Đơn của tôi, Kế toán, Marketing. editing: phiếu đang sửa. copy: phiếu lấy làm mẫu.
 *  only: chỉ cho chọn các loại chi này. programs: danh sách chương trình có sẵn, không đưa thì tự tải khi cần. */
export default function ChiModal({ onClose, onDone, editing, copy, only, programs }) {
  const src = editing ?? copy, me = useAuthStore(s => s.user), can = useCan(), clinics = useClinics(), all = useCatalog('expense'), ads = useSetting('mkt.expense_ads', NONE), other = useSetting('mkt.expense_other', NONE)
  const cats = catalogOptions(all, src?.category).filter(c => !only || only.includes(c.value))
  const [f, setF] = useState(() => ({
    clinic: src?.clinic_id ?? null, category: src?.category ?? '', title: src?.title ?? '', amount: src ? Number(src.amount) : 0, method: src?.payment_method ?? 'cash', program: src?.program ?? '', month: editing?.plan_month || monthKey(),
    so_ky: src?.so_ky || '', ky_dau: src?.ky_dau ?? '', vat: src?.co_hoa_don_vat ?? false, urgent: src?.is_urgent ?? false, reason: src?.reason ?? '', note: src?.chung_tu_note ?? '',
    payee_name: src?.payee_name ?? '', payee_phone: src?.payee_phone ?? '', payee_account: src?.payee_account ?? '', payee_bank: src?.payee_bank ?? '', due: editing?.due_date ?? '', advance: src?.advance_for ?? me?.id ?? '' }))
  const [docs, setDocs] = useState(() => (editing?.chung_tu ?? []).map(u => ({ url: u, name: fileName(u) }))), [busy, setBusy] = useState(false), [staff, setStaff] = useState([]), [list, setList] = useState(programs ?? null)
  const set = v => setF(x => ({ ...x, ...v })), category = f.category || cats[0]?.value || 'khac', mkt = ads.includes(category) || other.includes(category), advance = category === 'luong_ung', inst = f.method === 'installment', seeMkt = can('mkt.read')
  const months = useMemo(() => [...new Set([...[-1, 0, 1, 2, 3].map(monthKey), ...(editing?.plan_month ? [editing.plan_month] : [])])].sort(), [editing])
  useEffect(() => { if (advance && !staff.length) getUsersLite().then(r => setStaff(r.data?.results ?? r.data ?? [])).catch(() => {}) }, [advance, staff.length])
  useEffect(() => { if (mkt && !list && seeMkt) getPrograms(f.month).then(r => setList((r.data.results ?? []).filter(p => p.is_active))).catch(() => setList([])) }, [mkt, list, seeMkt, f.month])
  const p = useLate(() => previewExpense({ category, amount: f.amount, month: f.month, id: editing?.id }), [category, f.amount, f.month, editing?.id])
  const upload = async e => {
    const files = [...e.target.files]; e.target.value = ''; setBusy(true)
    for (const x of files) { const d = new FormData(); d.append('file', x); try { const { data } = await uploadExpenseDoc(d); setDocs(v => [...v, { url: data.url, name: data.name }]) } catch { toast.error(`Không tải được ${x.name}`) } }
    setBusy(false)
  }
  const save = async () => {
    const data = { clinic_id: f.clinic, category, ...(src?.supplier && { supplier: src.supplier }), ...(mkt && { program: f.program || null, plan_month: f.month }), ...(!mkt && src?.program && { program: null }), title: f.title.trim(), amount: f.amount, payment_method: f.method, co_hoa_don_vat: f.vat, is_urgent: f.urgent, reason: f.reason, chung_tu_note: f.note,
      payee_name: f.payee_name, payee_phone: f.payee_phone, payee_account: f.payee_account, payee_bank: f.payee_bank, chung_tu: docs.map(d => d.url), due_date: f.due || null, so_ky: inst ? Number(f.so_ky) : 0, ky_dau: inst ? f.ky_dau || null : null, advance_for: advance ? f.advance || null : null }
    await (editing ? editExpense(editing.id, data) : createExpense(data)); toast.success(editing ? 'Đã sửa và gửi lại' : 'Đã gửi đề xuất chi'); onDone?.()
  }
  const text = (k, label, more = {}) => <Field label={label}><input className="kh-in" value={f[k]} onChange={e => set({ [k]: e.target.value })} {...more} /></Field>
  return <Modal width={700} title={editing ? `Sửa đề xuất chi ${editing.code}` : 'Đề xuất chi'} submitText={editing ? 'Lưu và gửi' : 'Gửi đề xuất'} onClose={onClose} onSubmit={save} ready={!!(f.title.trim() && f.amount > 0 && !busy && (!inst || Number(f.so_ky) > 0) && (!advance || f.advance))}>
    {src?.supplier && <div className="kh-note">Trả cho nhà cung cấp <b>{src.supplier_name}</b>. Ghi đã chi xong thì công nợ tự giảm.</div>}
    {editing?.reject_reason && <Notes list={[`Bị từ chối: ${editing.reject_reason}`]} />}
    <div className="d-g3">
      <Field label="Loại chi" need><select className="kh-in" value={category} onChange={e => set({ category: e.target.value })}>{cats.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}</select></Field>
      <Field label="Số tiền" need><input className="kh-in" inputMode="numeric" placeholder="0" value={f.amount ? f.amount.toLocaleString('vi-VN') : ''} onChange={e => set({ amount: Number(e.target.value.replace(/\D/g, '').slice(0, 12)) })} /></Field>
      {mkt && <Field label="Thuộc kế hoạch tháng"><select className="kh-in" value={f.month} onChange={e => set({ month: e.target.value })}>{months.map(m => <option key={m} value={m}>{m.slice(5)}/{m.slice(0, 4)}</option>)}</select></Field>}
      {mkt && list?.length > 0 && <Field label="Thuộc chương trình"><select className="kh-in" value={f.program ?? ''} onChange={e => set({ program: e.target.value })}><option value="">Dùng chung</option>{list.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field>}
      {advance && <Field label="Ứng cho nhân viên" need help="Tự trừ vào lương tháng chi."><select className="kh-in" value={f.advance ?? ''} onChange={e => set({ advance: Number(e.target.value) || '' })}><option value="">Chọn người</option>{staff.map(u => <option key={u.id} value={u.id}>{u.display_name}</option>)}</select></Field>}
      <Field label="Cơ sở"><CoSo list={clinics} value={f.clinic} onChange={clinic => set({ clinic })} none="Dùng chung" /></Field>
    </div>
    {mkt && <NganSach b={p?.budget} amount={f.amount} month={f.month} />}
    <Field label="Nội dung chi" need><input className="kh-in" maxLength={200} placeholder="Ví dụ: Mua mực in, vật tư laser" value={f.title} onChange={e => set({ title: e.target.value })} /></Field>
    <div className="d-g3">
      <Field label="Hình thức chi"><select className="kh-in" value={f.method} onChange={e => set({ method: e.target.value })}>{HOW.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field>
      {text('due', 'Cần chi trước ngày', { type: 'date' })}{text('payee_name', 'Người, nơi nhận tiền', { maxLength: 200 })}{text('payee_phone', 'SĐT người nhận', { maxLength: 20 })}
      {f.method === 'transfer' && <>{text('payee_account', 'Số tài khoản', { maxLength: 50 })}{text('payee_bank', 'Ngân hàng', { maxLength: 120 })}</>}
      {inst && <><Field label="Số kỳ, tháng" need help={Number(f.so_ky) > 0 && f.amount > 0 ? `Khoảng ${vnd(Math.floor(f.amount / Number(f.so_ky)))} mỗi kỳ` : undefined}><input type="number" min={1} className="kh-in" value={f.so_ky} onChange={e => set({ so_ky: e.target.value })} /></Field>{text('ky_dau', 'Ngày kỳ đầu', { type: 'date' })}</>}
    </div>
    <div className="kh-f"><span>Báo giá, hợp đồng</span><div className="kh-fx"><label className="kh-btn">{busy ? 'Đang tải…' : 'Tải tệp lên'}<input type="file" multiple hidden aria-label="Tải báo giá, hợp đồng" disabled={busy} onChange={upload} /></label>{docs.map((d, i) => <span className="kh-tag" key={i}><a href={new URL(d.url, api.defaults.baseURL || window.location.origin).href} target="_blank" rel="noreferrer">{d.name}</a><button type="button" className="d-bo" aria-label={`Bỏ ${d.name}`} onClick={() => setDocs(docs.filter(x => x !== d))}>✕</button></span>)}</div><small>Chứng từ chi bổ sung ở bước Ghi chi, do người chi tải lên.</small></div>
    {text('note', 'Ghi chú tài liệu', { maxLength: 255 })}
    <Field label="Lý do, diễn giải"><textarea rows={2} className="kh-in" value={f.reason} onChange={e => set({ reason: e.target.value })} /></Field>
    <div className="kh-fx" style={{ gap: 18 }}><Check checked={f.vat} onChange={vat => set({ vat })}>Có hoá đơn VAT đầu vào</Check><Check checked={f.urgent} onChange={urgent => set({ urgent })}>Chi gấp</Check></div>
    <Chain chain={p?.chain} />
  </Modal>
}
