/* Hoàn thành buổi, 2 bước: hôm nay làm gì (trừ buổi theo đó), rồi buổi sau. Dùng chung cho Lịch hẹn và Buổi khám. */
import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { getBuoi, suaDong } from '../../api/kham'
import { getThieu } from '../../api/anh'
import { datLich, khachVe } from '../../api/lich'
import { Btn, Check, Field, Loading, Modal, O_LAI, Seg, errText, showErr } from '../../components/khung'
import { useCan, useSetting, useVisitTypes } from '../../store/configStore'
import { addDays, dmy, today } from '../../utils/timeRange'
import { Chon, Nut, Trung, baoTrung, chonNguoi, gio, ngay, useKho, useXet, vnd } from '../lich/chung'
import { cauThieu } from '../anh/chung'
import './kham.css'

/** a: dòng lịch hẹn. onDone(dòng mới). onForm(điền sẵn): mở form đặt lịch đầy đủ. */
export default function HoanThanh({ a, onClose, onDone, onForm }) {
  const kho = useKho(), can = useCan(), vt = useVisitTypes(), dt = vt.isTreat(a.visit_type)
  const canNguoi = useSetting('appt.need_operator', true), canLyDo = useSetting('appt.session_reason', true), canTso = useSetting('appt.need_params', false)
  const [v, setV] = useState(null), [hong, setHong] = useState(false), [b, setB] = useState(1), [lam, setLam] = useState([]), [ly, setLy] = useState(''), [pu, setPu] = useState(false), [chu, setChu] = useState('')
  const [h, setH] = useState({ k: 'khong', d: null, t: gio(a.scheduled_at) })
  useEffect(() => { getBuoi(a.id).then(({ data }) => { const x = data.lines.filter(l => l.done); setV(data); setLam((x.length ? x : data.lines).map(l => l.service)) }).catch(() => setHong(true)) }, [a.id])
  const nhacAnh = useSetting('photo.remind', true) && can('customers.photos'), [anh, setAnh] = useState('')      // chỉ nhắc, không chặn
  useEffect(() => { if (nhacAnh) getThieu(a.id).then(r => setAnh(r.data.need.map(n => ({ ...n, due: true })))).catch(() => {}) }, [a.id, nhacAnh])
  const doi = async x => { try { const r = await suaDong(a.id, x); setV(o => ({ ...o, lines: r.data.lines.map(l => ({ ...o.lines.find(y => y.service === l.service), ...l })) })); if (x.add) setLam(o => [...new Set([...o, x.service])]) } catch (e) { showErr(e) } }

  const L = v?.lines ?? [], did = L.filter(l => lam.includes(l.service)), khong = did.filter(l => !l.courses.length), goi = i => v.courses.find(c => c.id === i)
  const thieuNguoi = dt && canNguoi && did.some(l => !l.worker), thieuTso = dt && canTso && did.filter(l => l.param_names.some(k => !l.params[k])), canLy = dt && canLyDo && (khong.length > 0 || !did.length)
  const ok1 = !!v && !thieuNguoi && !(thieuTso?.length) && (!canLy || !!ly.trim()) && (!pu || !!chu.trim())
  const them = v?.courses.filter(c => c.usable && c.left > 0 && !L.some(l => l.service === c.service)) ?? []
  // buổi sau: dịch vụ còn buổi, cách ra theo nhịp chăm sóc của dịch vụ vừa làm
  const sau = did.filter(l => l.courses.some(i => (goi(i)?.left ?? 0) > 1)), nhip = (sau[0] ?? did[0] ?? L[0])?.rebook_days ?? 28, hen = h.d ?? addDays(today(), nhip), hoi = (did[0] ?? L[0])?.care_days ?? v?.care_days ?? 1
  const moi = { visit_type: dt || sau.length ? (dt ? a.visit_type : vt.active.find(x => x.data?.treat)?.code) : a.visit_type, services: (sau.length ? sau : did).map(l => l.service), courses: sau.flatMap(l => l.courses.filter(i => goi(i).left > 1)) }
  const dat = { customer: a.customer, visit_type: moi.visit_type, services: moi.services, scheduled_at: `${hen}T${h.t || '09:00'}:00` }, x = useXet(b === 2 && h.k === 'dat' ? dat : null)
  const toi = async () => { setH(o => ({ ...o, k: v.next ? 'khong' : can('appointments.create') && (sau.length || dt) ? 'dat' : dt ? 'goi' : 'khong' })); setB(2); return O_LAI }
  const ve = async mo => {
    const r = await khachVe(a.id, { done: dt ? did.map(l => l.service) : [], no_session_reason: canLy || ly.trim() ? ly.trim() : '', reaction: pu ? chu.trim() : '', next_plan: h.k === 'dat' || mo ? '' : h.k })
    onDone(r.data)
    const xong = `${a.customer_name} về${r.data.ghi_buoi ? `, trừ ${r.data.ghi_buoi} buổi` : ''}`
    if (mo) { toast.success(xong); return onForm(moi) }
    if (h.k !== 'dat') return toast.success(xong)
    try { const s = await datLich({ ...dat, treatment_course_ids: moi.courses }); toast.success(`${xong}, đã đặt ${h.t} ${dmy(hen)}`); const w = baoTrung(s); if (w) toast(w, { duration: 6000 }); onDone(r.data) } catch (e) { toast.error(`${xong}. Chưa đặt được lịch sau: ${errText(e)}`, { duration: 8000 }); onForm?.({ ...moi, day: hen, time: h.t }) }
  }
  if (b === 1) return <Modal key="1" title={`Hoàn thành: ${a.customer_name}, bước 1/2`} width={600} submitText="Tiếp: buổi sau" ready={ok1} onClose={onClose} onSubmit={toi}>
    {!v ? hong ? <div className="kh-note wa">Không tải được buổi khám. Đóng hộp này rồi mở lại.</div> : <Loading /> : <>
      {!dt && <div>Lượt {a.visit_type_display?.toLowerCase()}, không trừ buổi.</div>}
      {dt && <div className="kh-f"><span>Hôm nay đã làm gì</span>{L.map(l => { const on = lam.includes(l.service), g = l.courses.map(goi).filter(Boolean), chonG = v.courses.filter(c => c.service === l.service && c.usable && c.left > 0)
        return <div key={l.service} className="hs-ck2"><Check checked={on} onChange={y => setLam(y ? [...lam, l.service] : lam.filter(i => i !== l.service))}><b>{l.name}</b>{l.worker_name && `, ${l.worker_name}`}<br /><span className="kh-mu">{!on ? 'Không làm, không trừ buổi' : g.length ? g.map(c => `Trừ 1 buổi ${c.contract}, còn lại ${c.left - 1}`).join('. ') : chonG.length ? 'Chưa chọn gói để trừ' : 'Khách không còn gói dịch vụ này'}</span></Check>
          {on && (!l.worker || chonG.length > 1 || (!g.length && chonG.length > 0)) && <div className="kh-fx" style={{ padding: '7px 0 0 23px' }}>{!l.worker && <Chon label={`Người làm ${l.name}`} style={{ width: 200 }} value="" trong="Chọn người làm" onChange={y => doi({ service: l.service, worker: +y })} options={[...chonNguoi(kho.bs), ...chonNguoi(kho.ktv)]} />}
            {(chonG.length > 1 || !g.length) && chonG.length > 0 && <Chon label={`Trừ vào gói ${l.name}`} style={{ width: 230 }} value={l.courses[0]} trong="Không trừ gói" onChange={y => doi({ service: l.service, course: y ? +y : null })} options={chonG.map(c => [c.id, `${c.contract}, còn ${c.left}/${c.total}`])} />}</div>}</div> })}
        {!L.length && <div className="kh-note wa">Lịch này chưa chọn dịch vụ.</div>}
        {them.length > 0 && <div className="kh-chip"><span>Làm thêm</span>{them.map(c => <Btn s key={c.id} onClick={() => doi({ service: c.service, add: true, course: c.id })}>+ {c.name}, còn {c.left} buổi</Btn>)}</div>}</div>}
      {thieuTso?.length > 0 && <div className="kh-note wa">Chưa điền đủ thông số của {thieuTso.map(l => l.name).join(', ')}. Điền ở trang Buổi khám rồi quay lại.</div>}
      {dt && (khong.length > 0 || !did.length) && <Field label={did.length ? `Vì sao ${khong.map(l => l.name).join(', ')} không trừ gói` : 'Vì sao hôm nay không làm gì'} need={canLyDo}><input className="kh-in" maxLength={300} value={ly} onChange={e => setLy(e.target.value)} placeholder="Ví dụ: tặng khách, làm bù buổi trước" /></Field>}
      {dt && <Check checked={pu} onChange={setPu}>Khách có phản ứng sau khi làm</Check>}
      {pu && <Field label="Phản ứng thế nào" need help="CSKH nhận việc gọi hỏi, dịch vụ nào cũng vậy."><textarea className="kh-in" rows={2} maxLength={500} value={chu} onChange={e => setChu(e.target.value)} /></Field>}
      {anh && cauThieu(anh) && <div className="kh-note wa">Còn thiếu ảnh. {cauThieu(anh)}. <a className="kh-lnk" href={`/kham/${a.id}?tab=anh&chup=1`} target="_blank" rel="noreferrer">Chụp ngay</a><div className="kh-mu">Vẫn cho khách về được.</div></div>}
      {+a.customer_detail?.total_debt > 0 && <div className="kh-note wa">Khách còn nợ <b>{vnd(a.customer_detail.total_debt)}</b>. Nhắc khách ghé quầy trước khi về.</div>}</>}
  </Modal>
  const goiY = [nhip, nhip + 7, nhip + 14].map(n => addDays(today(), n))
  return <Modal key="2" title={`Hoàn thành: ${a.customer_name}, bước 2/2`} width={600} submitText={h.k === 'dat' ? 'Khách về, đặt lịch' : 'Khách về'} ready={h.k !== 'dat' || (!!h.t && !!hen && x?.can_save !== false)} onClose={onClose} onSubmit={() => ve(false)} extra={<Btn onClick={() => setB(1)}>Quay lại</Btn>} alt={h.k === 'dat' && onForm && ['Khách về, mở form đầy đủ', () => ve(true), true]}>
    {v.next && <div className="kh-note">Khách đã có lịch <b>{gio(v.next.at)} {dmy(ngay(v.next.at))}</b>.</div>}
    <div><Seg label="Buổi sau" value={h.k} onChange={k => setH({ ...h, k })} options={[can('appointments.create') && ['dat', v.next ? 'Đặt thêm lịch' : 'Đặt lịch luôn'], !v.next && ['goi', 'Khách chưa chốt ngày'], ['khong', v.next ? 'Giữ lịch đã có' : 'Không cần']].filter(Boolean)} /></div>
    {h.k === 'dat' ? <><div className="kh-chip">{goiY.map((d, i) => <Nut key={d} on={hen === d} onClick={() => setH({ ...h, d })}>{dmy(d)}{!i && `, sau ${nhip} ngày`}</Nut>)}</div>
      <div className="lh-3"><Field label="Ngày"><input type="date" className="kh-in" min={today()} value={hen} onChange={e => e.target.value && setH({ ...h, d: e.target.value })} /></Field><Field label="Giờ"><input type="time" className="kh-in" value={h.t} onChange={e => setH({ ...h, t: e.target.value })} /></Field></div>
      <div className="kh-sm">Dịch vụ: <b>{(sau.length ? sau : did).map(l => l.name).join(', ') || 'chưa chọn'}</b></div>
      {x && <Trung x={x} />}{x && !x.conflicts.length && <div className="kh-note">Giờ này còn chỗ, xong khoảng {gio(x.end)}.</div>}</>
      : h.k === 'goi' ? <div className="kh-note">Khách còn buổi thì CSKH thấy trong danh sách Cần liên hệ từ <b>{dmy(addDays(today(), nhip))}</b> để nhắc đặt lịch.</div> : !v.next && <div className="kh-note">CSKH không nhắc đặt lịch. Khách còn buổi mà lâu quá không quay lại thì vẫn báo nguy cơ rơi.</div>}
    {(pu || did.some(l => l.courses.length > 0)) && <div className="kh-f"><span>CSKH sẽ gọi</span><div className="kh-sm">{dmy(addDays(today(), pu ? v.care_days : hoi))}: {pu ? 'hỏi phản ứng sau khi làm' : 'hỏi thăm sau buổi, theo Nhịp chăm sóc trong Cài đặt'}</div></div>}
  </Modal>
}
