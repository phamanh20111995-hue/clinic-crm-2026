/* Khung gọi một khách: thông tin cần biết, ghi kết quả, những lần đã liên hệ. Tele, Sale, CSKH dùng chung. */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { getKhachGoi, ghiGoi, xinHoanSo } from '../../api/calls'
import { Btn, Card, Check, Drawer, Failed, Field, Loading, Modal, Tag, errText } from '../../components/khung'
import { useCan, useCatalog, useSetting, useVisitTypes } from '../../store/configStore'
import { getKN } from '../../api/khieunai'
import GhiKhieuNai from '../khieunai/GhiKhieuNai'
import Phieu from '../khieunai/Phieu'
import AnhKhachGui from '../anh/AnhKhachGui'
import DatLichCho from '../lich/DatLichCho'
import ChotHDModal from '../sale/modals/ChotHDModal'
import { gio, lau, ngay, vnd } from '../lich/chung'
import './goi.css'

export const LOAI = { nong: ['Nóng', 'rd'], am: ['Ấm', 'wa'], thuong: ['Thường', ''] }
export const TEN_BP = { tele: 'Tele', sale: 'Sale', cskh: 'CSKH' }
const VIEC = [['khieu_nai', 'Ghi khiếu nại'], ['bac_si', 'Nhờ bác sĩ gọi lại'], ['hen', 'Hẹn hỏi lại ngày mai']]
const LY_HOAN = [['treu', 'Khách trêu, số ảo'], ['khong_ton_tai', 'Số không tồn tại'], ['nham_so', 'Không nhớ để số'], ['trung', 'Trùng khách cũ']]

/** "14:00 hôm nay", "09:00 mai", "09:00 04/01" */
export const lucGi = v => {
  if (!v) return ''
  const d = ngay(v), so = Math.round((new Date(d + 'T00:00') - new Date(ngay(new Date()) + 'T00:00')) / 864e5)
  return `${gio(v)} ${so === 0 ? 'hôm nay' : so === 1 ? 'mai' : so === -1 ? 'hôm qua' : d.slice(5).split('-').reverse().join('/') + (d.slice(0, 4) !== ngay(new Date()).slice(0, 4) ? '/' + d.slice(0, 4) : '')}`
}
const dm = v => (v ? ngay(v).split('-').reverse().join('/') : '')
export const chepSo = so => navigator.clipboard?.writeText(so).then(() => toast.success('Đã chép số điện thoại'), () => toast.error('Trình duyệt không cho chép'))

const p2 = n => String(n).padStart(2, '0'), khung = d => `${ngay(d)}T${p2(d.getHours())}:${p2(d.getMinutes())}`
/** Các giờ gọi lại hay dùng, bỏ giờ đã qua. */
function gioGoiY([mo, dong]) {
  const now = new Date(), sau = m => { const d = new Date(+now + m * 6e4); d.setSeconds(0, 0); return d }, luc = (n, h) => { const d = new Date(now); d.setDate(d.getDate() + n); d.setHours(h, 0, 0, 0); return d }
  const sang = Math.max(9, mo), t2 = ((8 - now.getDay()) % 7) || 7
  return [['Sau 30 phút', sau(30)], ['Sau 2 giờ', sau(120)], ['Chiều nay 16:00', luc(0, 16)], ['Tối nay 19:00', luc(0, 19)], [`Mai ${p2(sang)}:00`, luc(1, sang)], [`Thứ hai tuần sau ${p2(sang)}:00`, luc(t2, sang)]]
    .filter(([l, d]) => d > sau(5) && d.getHours() >= mo && d.getHours() < dong && !(l.startsWith('Thứ hai') && t2 === 1))
}
export const MocHoiTham = ({ ds }) => <div className="kn-m" role="list" aria-label="Các mốc hỏi thăm">{ds.map(t => <div key={t.days} role="listitem" className={t.state}><i /><b>{t.name}</b><span>{dm(t.date).slice(0, 5)}{MOC[t.state]}{CACH[t.way]}</span></div>)}</div>
const MOC = { ok: ', ổn', vd: ', có vấn đề', nay: ', hôm nay', qua: ', bỏ lỡ', '': '' }, CACH = { goi: '', tin: ', nhắn tin', lich: ', nhắc đặt lịch' }
/** Vừa ghi khiếu nại từ cuộc gọi: mở form bổ sung loại, mức độ, ảnh; khách đã có phiếu đủ loại thì mở thẳng phiếu. */
function PhieuMoi({ id, onClose }) {
  const [p, setP] = useState(null), [xong, setXong] = useState(false)
  useEffect(() => { getKN(id).then(r => { setP(r.data); setXong(r.data.types.length > 0) }).catch(onClose) }, [id])   // eslint-disable-line react-hooks/exhaustive-deps
  return !p ? null : xong ? <Phieu id={id} onClose={onClose} /> : <GhiKhieuNai p={p} onClose={() => setXong(true)} />
}
const Chip = ({ label, value, onChange, options }) => <div className="kh-chip" role="group" aria-label={label}>{options.map(([k, l]) => <Btn key={k} s className={value === k ? 'on' : ''} aria-pressed={value === k} onClick={() => onChange(k)}>{l}</Btn>)}</div>

/** Hộp xin hoàn số. */
export function XinHoan({ khach, onClose, onDone }) {
  const can = useSetting('lead.return_audio', true), [ly, setLy] = useState(''), [ghi, setGhi] = useState(''), [file, setFile] = useState(null)
  const gui = async () => { const f = new FormData(); f.append('customer_id', khach.id); f.append('reason_type', ly); f.append('reason', ghi.trim()); if (file) f.append('recording_file', file); await xinHoanSo(f); toast.success('Đã gửi Lead Tele duyệt'); onDone() }
  return <Modal title={`Xin hoàn số ${khach.name}`} submitText="Gửi duyệt" onClose={onClose} onSubmit={gui} ready={!!ly && (!can || !!file)}>
    <div className="kh-f"><span>Lý do<em> *</em></span><Chip label="Lý do" value={ly} onChange={setLy} options={LY_HOAN} /></div>
    <Field label="File ghi âm" need={can} help={can ? 'Cài đặt đang bắt có ghi âm mới gửi được.' : undefined}><input type="file" className="kh-in" style={{ padding: 5 }} accept="audio/*,video/*,.amr,.m4a" onChange={e => setFile(e.target.files[0] ?? null)} /></Field>
    <Field label="Ghi chú"><textarea className="kh-in" rows={2} maxLength={1000} value={ghi} onChange={e => setGhi(e.target.value)} /></Field>
    <div className="kh-note">Duyệt xong thì số ra khỏi data của Tele. Không duyệt thì số quay lại danh sách gọi của bạn.</div>
  </Modal>
}

/** nhom: dòng đang chọn ở Việc hôm nay (có lý do phải gọi). san: 'hen' mở sẵn bước hẹn gọi lại. onXong(kết quả), onBo(): để sau. */
export default function GhiGoi({ dept, id, nhom, san, tiep, setTiep, onXong, onBo }) {
  const can = useCan(), nav = useNavigate(), v = useVisitTypes(), hours = useSetting('call.hours', [8, 20]), most = useSetting(dept === 'cskh' ? 'care.max_miss' : 'call.max_miss', 5), retry = useSetting('call.retry_minutes', 30)
  const kq = useCatalog('call_result').filter(x => x.is_active && x.data.depts?.includes(dept)), buoc = useCatalog('call_next').filter(x => x.is_active && x.data.depts?.includes(dept) && (x.data.kind !== 'order' || can('contracts.create')) && (x.data.kind !== 'book' || can('appointments.create'))), lyDo = useCatalog('lost_reason').filter(x => x.is_active)
  const [c, setC] = useState(null), [q, setQ] = useState({}), [busy, setBusy] = useState(false), [err, setErr] = useState(''), [hop, setHop] = useState(null), luot = useRef(0)
  const tai = useCallback(() => { const n = ++luot.current; setC(null); getKhachGoi(id, dept).then(r => n === luot.current && setC(r.data)).catch(() => n === luot.current && setC(false)) }, [id, dept])
  useEffect(() => { setErr(''); setHop(null); tai() }, [tai])
  const noi = kq.find(x => x.data.kind === 'talk')?.code, hen = buoc.find(x => x.data.kind === 'again')?.code
  useEffect(() => { setQ(san === 'hen' ? { a: noi, b: hen } : {}) }, [id, san, noi, hen])
  if (c === false) return <div className="go-pn"><Card><Failed onRetry={tai} /></Card></div>
  if (!c) return <div className="go-pn"><Card><Loading /></Card></div>

  const a = kq.find(x => x.code === q.a), b = a?.data.kind === 'talk' ? buoc.find(x => x.code === q.b) : null, k = a?.data.kind, kb = b?.data.kind, set = x => { setErr(''); setQ(o => ({ ...o, ...x })) }
  const du = k && (k !== 'talk' || (kb && (kb !== 'again' || q.luc) && (kb !== 'lost' || q.ly))) && (k !== 'issue' || (q.vd && q.ghi?.trim()))
  const luu = async () => {
    setBusy(true); setErr('')
    try {
      const r = await ghiGoi({ customer_id: c.id, dept, result: q.a, notes: q.ghi || '', ...(b && { next: q.b }), ...(kb === 'again' && { again_at: new Date(q.luc).toISOString() }), ...(kb === 'lost' && { reason: q.ly }), ...(k === 'issue' && { issue: q.vd }) })
      const d = r.data
      toast.success(d.gave_up ? `${c.name}: đủ ${most} lần không nghe, ${dept === 'cskh' ? 'chuyển sang nhắn tin' : 'chuyển Không liên lạc được'}` : d.due_at ? `Đã lưu, gọi lại ${lucGi(d.due_at)}` : `Đã lưu kết quả gọi ${c.name}`)
      setQ({}); if (d.complaint) { setHop({ k: 'kn', d }); return true }
      onXong?.(d); return true
    } catch (e) { setErr(errText(e)); return false } finally { setBusy(false) }
  }
  const bam = () => (k === 'return' ? setHop('hoan') : kb === 'book' ? setHop('dat') : kb === 'order' ? setHop('don') : luu())
  const dat = async () => { if (!(await luu())) toast('Lịch đã đặt xong, chỉ chưa ghi được cuộc gọi. Bấm Lưu lại.', { duration: 6000 }) }
  const khach = { id: c.id, name: c.name, phone: c.phone }, treat = v.active.find(x => x.data?.treat)?.code, moi = dept === 'cskh' && c.courses.length ? { visit_type: treat, courses: c.courses.length === 1 ? c.courses : [], services: [] } : { visit_type: 'tu_van', services: c.interest_ids }
  const xemHS = () => nav(`/customers/${c.id}?from=${dept}`), nguoi = [c.tele && `Tele ${c.tele}`, c.sale && `Sale ${c.sale}`, c.cskh && `CSKH ${c.cskh}`].filter(Boolean).join(', ')
  const viec = [c.due && [`Hẹn ${lucGi(c.due.at)}`, c.due.note, new Date(c.due.at) <= new Date()], c.care && !c.complaint && [c.care, c.reaction, /khiếu nại|phản ứng|Lỡ|rơi/i.test(c.care)], c.reason && ['Lý do chưa chốt', c.reason], nhom?.why && !c.care && [nhom.why]].filter(Boolean)

  return <div className="go-pn">
    <section className="kh-card"><div className="kh-bd" style={{ display: 'grid', gap: 12 }}>
      <div className="kh-fx"><span className="go-av" aria-hidden>{c.name.trim().split(/\s+/).at(-1)[0]?.toUpperCase()}</span>
        <div style={{ minWidth: 0 }}><div className="kh-fx"><button type="button" className="kh-lnk go-ten" onClick={xemHS}>{c.name}</button>{dept === 'cskh' ? c.group && <Tag plain tone={/vip/i.test(c.group) ? 'vi' : ''}>{c.group}</Tag> : <Tag plain tone={LOAI[c.data_type]?.[1]}>{LOAI[c.data_type]?.[0]}</Tag>}<Tag plain>{c.status}</Tag></div>
          <div className="kh-mu">{[c.source, c.program, c.province, `để số ${lucGi(c.created_at)}`].filter(Boolean).join(', ')}</div></div>
        <span className="kh-r kh-fx"><span className="go-so">{c.phone}</span><Btn s onClick={() => chepSo(c.phone)}>Chép số</Btn><a className="kh-btn p" href={`tel:${c.phone}`}>Gọi</a></span></div>
      {viec.map(([t, n, gap]) => <div key={t} className={`kh-note${gap ? ' wa' : ''}`}><b>{t}{n ? '.' : ''}</b> {n}</div>)}
      {c.complaint && <div className={`kh-note kh-fx${c.complaint.open ? ' wa' : ''}`}><span><b>{c.complaint.open ? `Đang có khiếu nại ${c.complaint.code}.` : `Khiếu nại ${c.complaint.code} đã xong, hỏi lại khách đã hài lòng chưa.`}</b> {c.complaint.open ? c.complaint.content : c.complaint.result}</span><button type="button" className="kh-lnk" onClick={() => setHop({ k: 'phieu', id: c.complaint.id })}>Mở phiếu</button></div>}
      {c.timeline && <MocHoiTham ds={c.timeline.touches} />}
      <div className="go-ct"><span>Quan tâm<b>{c.interest.join(', ') || 'chưa ghi'}</b></span>{c.sessions && <span>Buổi đã làm<b>{c.sessions[0]}/{c.sessions[1]}</b></span>}{c.last_visit && <span>Đến gần nhất<b>{dm(c.last_visit)}</b></span>}
        <span>Lịch sắp tới<b>{c.next_visit ? lucGi(c.next_visit.at) : 'chưa có'}</b></span>{c.debt > 0 && <span>Còn nợ<b className="kh-bad">{vnd(c.debt)}</b></span>}<span>Phụ trách<b>{nguoi || 'chưa giao'}</b></span></div>
      {dept === 'tele' && <AnhKhachGui khach={khach} />}
    </div></section>

    <Card title={`Ghi kết quả gọi lần ${c.number}`} extra={setTiep && <span className="kh-r"><Check checked={tiep} onChange={setTiep}>Lưu xong sang khách kế tiếp</Check></span>}><div className="kh-bd go-kq">
      <Chip label="Kết quả gọi" value={q.a} onChange={x => set({ a: x, b: '', luc: '', ly: '', vd: '' })} options={kq.map(x => [x.code, x.name])} />
      {k === 'talk' && <div className="kh-f"><span>Bước tiếp theo<em> *</em></span><Chip label="Bước tiếp theo" value={q.b} onChange={x => set({ b: x, luc: '', ly: '' })} options={buoc.map(x => [x.code, x.name])} /></div>}
      {kb === 'again' && <div className="kh-f"><span>Gọi lại lúc nào<em> *</em></span><Chip label="Gọi lại lúc nào" value={q.luc} onChange={x => set({ luc: x })} options={gioGoiY(hours).map(([l, d]) => [khung(d), l])} />
        <div className="kh-fx"><input type="datetime-local" className="kh-in w0" style={{ maxWidth: 230 }} aria-label="Giờ gọi lại khác" min={khung(new Date())} value={q.luc || ''} onChange={e => set({ luc: e.target.value })} /><small className="kh-mu">Tới giờ thì khách tự lên đầu danh sách và bạn được báo chuông.</small></div></div>}
      {kb === 'book' && <div className="kh-note">Bấm nút dưới thì mở form đặt lịch, điền sẵn khách. Đặt xong thì cuộc gọi tự lưu.</div>}
      {kb === 'order' && <div className="kh-note">Bấm nút dưới thì mở form Tạo hoá đơn, điền sẵn khách. Tạo xong thì cuộc gọi tự lưu.</div>}
      {kb === 'lost' && <div className="kh-f"><span>Vì sao<em> *</em></span><Chip label="Vì sao" value={q.ly} onChange={x => set({ ly: x })} options={lyDo.map(x => [x.code, x.name])} /></div>}
      {k === 'miss' && <div className="kh-note">{most && c.misses + 1 >= most ? <>Đây là lần {c.misses + 1} liên tiếp gọi hụt. {dept === 'cskh' ? 'Không hẹn gọi lại nữa, nhắn tin cho khách.' : <>Khách chuyển sang <b>Không liên lạc được</b>, không hẹn gọi lại nữa.</>}</> : <>Tự hẹn gọi lại {dept === 'cskh' ? <b>sáng mai</b> : <>sau <b>{lau(retry)}</b></>}{most ? `. Lần ${c.misses + 1} trên ${most}` : ''}.</>}</div>}
      {k === 'issue' && <div className="kh-f"><span>Xử lý thế nào<em> *</em></span><Chip label="Xử lý thế nào" value={q.vd} onChange={x => set({ vd: x })} options={VIEC} /><small>{q.vd === 'khieu_nai' ? (c.complaint?.open ? `Ghi tiếp vào phiếu ${c.complaint.code} đang mở.` : 'Lưu xong mở luôn phiếu khiếu nại, điền sẵn khách, buổi, người làm, nội dung.') : 'Tự hẹn hỏi lại khách vào sáng mai.'}</small></div>}
      {k === 'return' ? <div className="kh-note">Bấm nút dưới để chọn lý do và gửi file ghi âm cho Lead Tele duyệt.</div>
        : <Field label="Ghi chú" need={k === 'issue'}><textarea className="kh-in" rows={2} maxLength={2000} placeholder="Khách nói gì, cần nhớ gì" value={q.ghi || ''} onChange={e => set({ ghi: e.target.value })} /></Field>}
      {err && <div role="alert" className="kh-err">{err}</div>}
      <div className="kh-fx">{onBo && <Btn onClick={onBo}>Để sau</Btn>}<span className="kh-r"><Btn p disabled={!du || busy} onClick={bam}>{busy ? 'Đang lưu…' : k === 'return' ? 'Xin hoàn số' : kb === 'book' ? 'Đặt lịch' : kb === 'order' ? 'Lên đơn' : 'Lưu kết quả'}</Btn></span></div>
    </div></Card>

    {c.message && <Card title="Tin nhắn mẫu" extra={<span className="kh-r"><Btn s onClick={() => navigator.clipboard?.writeText(c.message).then(() => toast.success('Đã chép tin nhắn'), () => toast.error('Trình duyệt không cho chép'))}>Chép tin</Btn></span>}><div className="kh-bd kn-pre">{c.message}</div></Card>}

    <Card title="Đã liên hệ"><div className="kh-bd" style={{ display: 'grid', gap: 9 }}>
      {c.calls.map(x => <div key={x.id}><b>{x.who || 'Đã nghỉ'}</b> <span className="kh-mu kh-sm">{TEN_BP[x.dept]}, {lucGi(x.at)}</span><div>{[x.result, VIEC.find(y => y[0] === x.next)?.[1] ?? x.next, x.reason].filter(Boolean).join(', ')}{x.notes && `. ${x.notes}`}</div></div>)}
      {!c.calls.length && <span className="kh-mu">Chưa ai gọi.</span>}</div></Card>

    {hop === 'dat' && <DatLichCho khach={khach} moi={moi} onClose={() => setHop(null)} onDone={dat} />}
    {hop === 'don' && <ChotHDModal defaultCustomer={{ id: c.id, customer_name: c.name, customer_phone: c.phone }} onClose={() => setHop(null)} onDone={dat} />}
    {hop?.k === 'kn' && <PhieuMoi id={hop.d.complaint} onClose={() => { const d = hop.d; setHop(null); onXong?.(d) }} />}
    {hop?.k === 'phieu' && <Phieu id={hop.id} onClose={() => { setHop(null); tai() }} />}
    {hop === 'hoan' && <XinHoan khach={khach} onClose={() => setHop(null)} onDone={() => { setQ({}); onXong?.({}) }} />}
  </div>
}

/** Mở khung gọi từ danh sách, bảng. */
export function KhungGoi({ dept, khach, san, onClose, onXong }) {
  return <div className="kh"><Drawer label={`Gọi ${khach.name}`} head={<h2>Gọi {khach.name}</h2>} onClose={onClose}><GhiGoi dept={dept} id={khach.id} san={san} onXong={d => { onXong?.(d); onClose() }} /></Drawer></div>
}
