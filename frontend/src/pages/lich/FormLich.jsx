/* Một form cho mọi việc: khách ở quầy, hẹn ngày khác, sửa lịch, đặt lịch tiếp. */
import { LuuY } from '../khieunai/chung'
import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { datLich, getKhachDat, gioTrong, suaLich, timKhach } from '../../api/lich'
import { Btn, Field, Loading, Modal, Seg, Tag } from '../../components/khung'
import { useCan, useSetting, useVisitTypes } from '../../store/configStore'
import { addDays, dmy, today } from '../../utils/timeRange'
import AddCustomerModal from '../letan/modals/AddCustomerModal'
import { Chon, Nut, TT, Trung, baoTrung, chonNguoi, chonPhong, gio, maTT, ngay, ngayGio, useKho, useXet, vnd } from './chung'

const THU = ['CN', 'T2', 'T3', 'T4', 'T5', 'T6', 'T7']
const thang = (d, n) => { const x = new Date(d + 'T00:00'); const day = x.getDate(); x.setDate(1); x.setMonth(x.getMonth() + n); x.setDate(Math.min(day, new Date(x.getFullYear(), x.getMonth() + 1, 0).getDate())); return ngay(x) }
const phut = (a, b) => { const [h, m] = a.split(':').map(Number), [k, n] = b.split(':').map(Number); return k * 60 + n - h * 60 - m }

/** a: lịch đang sửa. khach: {id, name, phone} khoá sẵn. moi: giá trị điền sẵn {day, time, visit_type, services, courses, bs, ktv}. */
export default function FormLich({ a, khach, moi = {}, onClose, onDone, onOpen }) {
  const kho = useKho(), v = useVisitTypes(), can = useCan(), quay = can('appointments.reception') && !a && !khach && !moi.day
  const s = x => String(x ?? '')
  const [f, setF] = useState(() => (a ? { visit_type: a.visit_type, services: a.services, minutes: null, day: ngay(a.scheduled_at), time: gio(a.scheduled_at), room: s(a.room), doctor: s(a.doctor), sale: s(a.sale), treatment_room: s(a.treatment_room), bs_dieu_tri: s(a.bs_dieu_tri), ktv: s(a.ktv), courses: a.treatment_course_ids ?? [], notes: a.notes }
    : { visit_type: moi.visit_type || 'tu_van', services: moi.services || [], minutes: null, day: moi.day || addDays(today(), 1), time: moi.time || '09:00', room: '', doctor: s(moi.doctor), sale: '', treatment_room: '', bs_dieu_tri: s(moi.bs), ktv: s(moi.ktv), courses: moi.courses || [], notes: '' }))
  const [now, setNow] = useState(quay), [c, setC] = useState(a ? { id: a.customer, name: a.customer_name, phone: a.customer_phone } : khach ?? null), [k, setK] = useState(null)
  const [q, setQ] = useState(''), [found, setFound] = useState(null), [add, setAdd] = useState(false), [days, setDays] = useState(null), [tim, setTim] = useState('')
  const set = x => setF(o => ({ ...o, ...x })), dt = v.isTreat(f.visit_type), only = useSetting('appt.walkin_edit_only', true)
  const giua = a && a.status !== 'pending', khoa = !!a && !a.is_walkin && only && !can('appointments.reschedule')
  useEffect(() => { if (q.trim().length < 2) return setFound(null); let on = true; const h = setTimeout(() => timKhach(q.trim()).then(r => on && setFound(r.data.results)).catch(() => on && setFound([])), 300); return () => { on = false; clearTimeout(h) } }, [q])
  const id = c?.id, fresh = !a && !moi.services
  useEffect(() => {
    if (!id) return setK(null)
    let on = true
    getKhachDat(id).then(r => {
      if (!on) return
      setK(r.data)
      const g = r.data.courses[0]                 // khách đang theo gói thì điền sẵn gói đầu
      if (fresh && g) setF(o => (o.services.length ? o : { ...o, visit_type: v.isTreat(o.visit_type) ? o.visit_type : v.active.find(x => x.data.treat)?.code ?? o.visit_type, services: [g.service], courses: [g.id] }))
    }).catch(() => on && setK(false))
    return () => { on = false }
  }, [id, fresh])  
  const doiDV = services => set({ services, minutes: null, courses: k ? f.courses.filter(i => services.includes(k.courses.find(x => x.id === i)?.service)) : f.courses })
  const start = f.day && f.time ? `${f.day}T${f.time}:00` : null
  const nguoi = dt ? { treatment_room: f.treatment_room, bs_dieu_tri: f.bs_dieu_tri, ktv: f.ktv } : { room: f.room, doctor: f.doctor, sale: f.sale }
  const clinic = a?.clinic ?? (+localStorage.getItem('active_clinic') || null)
  const mayDV = kho.machines.filter(m => kho.services.some(x => f.services.includes(x.id) && x.machines?.includes(m.id)) && (!f.treatment_room || s(m.room) === f.treatment_room) && kho.rooms.some(r => r.id === m.room && (!clinic || r.clinic === clinic)))
  const machines = dt ? (a && !f.moiMay && f.services === a.services && f.treatment_room === s(a.treatment_room) ? a.machines : mayDV.map(m => m.id)) : []
  const goc = { ...(a && { id: a.id }), ...(id && { customer: id }), visit_type: f.visit_type, services: f.services, ...((f.minutes ?? (a && f.services === a.services && f.visit_type === a.visit_type ? a.minutes : null)) && { minutes: f.minutes ?? a.minutes }), ...nguoi, machines, ...(now || giua ? { now: true } : { scheduled_at: start }) }
  const x = useXet(start || now ? goc : null), het = x ? gio(giua && start ? +new Date(start) + x.minutes * 6e4 : x.end) : '', tenDV = i => kho.services.find(z => z.id === i)?.name ?? a?.service_names?.[a.services.indexOf(i)] ?? 'Dịch vụ cũ'
  const xemTrong = async () => { if (days) return setDays(null); setDays([]); try { setDays((await gioTrong({ ...goc, now: undefined, scheduled_at: start })).data.days) } catch { setDays(null); toast.error('Không tìm được giờ trống') } }
  const nhay = d => { set({ day: d }); setDays(null) }

  const save = async () => {
    const num = o => Object.fromEntries(Object.entries(o).map(([p, y]) => [p, y ? +y : null]))
    let r
    if (a) {
      const body = { visit_type: f.visit_type, services: f.services, ...num(nguoi), machines, notes: f.notes, treatment_course_ids: dt ? f.courses : [] }
      if (f.day !== ngay(a.scheduled_at) || f.time !== gio(a.scheduled_at)) body.scheduled_at = start
      if (f.minutes || f.services !== a.services || f.visit_type !== a.visit_type) body.minutes = f.minutes
      if (!dt && body.sale === null && !a.sale) delete body.sale
      r = await suaLich(a.id, body)
    } else r = await datLich({ customer: id, visit_type: f.visit_type, services: f.services, minutes: f.minutes, ...num(nguoi), machines, notes: f.notes, treatment_course_ids: dt ? f.courses : [], ...(now ? { now: true } : { scheduled_at: start }) })
    toast.success(a ? 'Đã lưu' : now ? `${c.name} vào hàng chờ` : `Đã đặt ${f.time} ${dmy(f.day)}`)
    const t = baoTrung(r)
    if (t && x?.conflicts.length !== r.data.warnings.length) toast(t)
    onDone(r.data)
  }
  const dv = kho.services.filter(z => !f.services.includes(z.id) && (!tim || z.name.toLowerCase().includes(tim.toLowerCase()))).slice(0, tim ? 12 : 10)
  const title = a ? `Sửa ${a.code}` : khach ? 'Đặt lịch' : quay ? 'Khách đến, đặt lịch' : 'Đặt lịch'
  if (add) return <AddCustomerModal prefillPhone={/^\d+$/.test(q.replace(/\s/g, '')) ? q.replace(/\s/g, '') : ''} onClose={() => setAdd(false)} onCreated={n => { setC({ id: n.id, name: n.full_name, phone: n.phone }); setAdd(false); setQ('') }} />
  return <Modal title={title} width={920} submitText={a ? 'Lưu' : now ? 'Lưu, vào hàng chờ' : x?.conflicts.length ? 'Vẫn đặt' : 'Đặt lịch'} ready={!!id && (now || !!start) && x?.can_save !== false} onClose={onClose} onSubmit={save}>
    <div className="lh-form"><div className="kh-stk" style={{ gap: 14 }}>
      {quay && <Seg label="Khách đến lúc nào" value={now} onChange={setNow} options={[[true, 'Khách đang ở quầy'], [false, 'Hẹn ngày khác']]} />}
      {c ? <div className="kh-f"><span>Khách</span><div className="kh-fx"><b>{c.name}</b><span className="kh-mu">{c.phone}</span>{!a && !khach && <button type="button" className="kh-lnk" onClick={() => { setC(null); setQ('') }}>Đổi</button>}</div></div>
        : <div className="kh-f"><span>Khách<em> *</em></span><div className="kh-fx" style={{ flexWrap: 'nowrap' }}><input className="kh-in" autoFocus aria-label="Tìm khách" placeholder="Gõ tên hoặc số điện thoại" value={q} onChange={e => setQ(e.target.value)} />{can('customers.create') && <Btn onClick={() => setAdd(true)}>+ Khách mới</Btn>}</div>
          {found?.map(z => <button type="button" key={z.id} className="lh-kq" onClick={() => setC(z)}><b>{z.name}</b> <span className="kh-mu">{z.phone}{z.group && `, ${z.group}`}</span></button>)}{found?.length === 0 && <small>Chưa có khách này.{can('customers.create') && ' Bấm Khách mới để thêm.'}</small>}</div>}
      <div className="kh-f"><span>Loại lượt</span><div className="kh-chip">{v.options(f.visit_type).map(o => <Nut key={o.value} on={f.visit_type === o.value} onClick={() => set({ visit_type: o.value, minutes: null })}>{o.label}</Nut>)}</div></div>
      <div className="kh-f"><span>Dịch vụ</span><div className="kh-chip">{f.services.map(i => <Nut key={i} on onClick={() => doiDV(f.services.filter(z => z !== i))}>{tenDV(i)} ✕</Nut>)}{dv.map(z => <Nut key={z.id} onClick={() => doiDV([...f.services, z.id])}>{z.name}</Nut>)}{kho.services.length > 10 && <input className="kh-in" style={{ width: 150, height: 28 }} aria-label="Tìm dịch vụ" placeholder="Tìm dịch vụ" value={tim} onChange={e => setTim(e.target.value)} />}</div>
        {x && <small>{x.minutes} phút{mayDV.length > 0 && dt ? `, dùng máy ${mayDV.map(m => m.name).join(', ')}` : ''}</small>}</div>
      {dt && k?.courses?.length > 0 && <div className="kh-f"><span>Trừ vào gói</span><div className="kh-chip">{k.courses.map(g => <Nut key={g.id} on={f.courses.includes(g.id)} onClick={() => set({ courses: f.courses.includes(g.id) ? f.courses.filter(i => i !== g.id) : [...f.courses, g.id], ...(!f.courses.includes(g.id) && !f.services.includes(g.service) && { services: [...f.services, g.service], minutes: null }) })}>{g.name}{k.courses.filter(z => z.name === g.name).length > 1 && ` (${g.contract})`}, còn {g.left}/{g.total}</Nut>)}</div><small>Chỉ là dự kiến, buổi trừ khi khách về.</small></div>}
      {now ? <div className="kh-note">Bắt đầu từ bây giờ{het && <>, xong khoảng <b>{het}</b></>}. Lưu xong khách vào hàng chờ.</div> : <>
        <div className="lh-3"><Field label="Ngày" need><input type="date" className="kh-in" min={a ? undefined : today()} disabled={khoa} value={f.day} onChange={e => nhay(e.target.value)} /></Field>
          <Field label="Bắt đầu" need><input type="time" className="kh-in" disabled={khoa} value={f.time} onChange={e => set({ time: e.target.value })} /></Field>
          <Field label="Kết thúc"><input type="time" className="kh-in" disabled={khoa} value={het} onChange={e => { const n = e.target.value && phut(f.time, e.target.value); if (n >= 5) set({ minutes: n }) }} /></Field></div>
        {khoa ? <div className="kh-note">Lịch do {a.booked_by_name || 'bộ phận khác'} đặt nên không đổi giờ được. Phòng, người, dịch vụ vẫn sửa được.</div>
          : !giua && <div className="kh-chip">{[['+1 tuần', () => addDays(today(), 7)], ['+2 tuần', () => addDays(today(), 14)], ['+1 tháng', () => thang(today(), 1)], ['+3 tháng', () => thang(today(), 3)]].map(([l, fn]) => <Btn s key={l} onClick={() => nhay(fn())}>{l}</Btn>)}<Btn s onClick={xemTrong}>{days ? 'Đóng giờ trống' : 'Tìm giờ trống'}</Btn></div>}
        {days && <div className="lh-gt">{!days.length ? <Loading /> : days.map(d => <div key={d.date}><span>{THU[new Date(d.date + 'T00:00').getDay()]} {dmy(d.date).slice(0, 5)}</span>{d.times.map(t => <Btn s key={t} onClick={() => { set({ day: d.date, time: t }); setDays(null) }}>{t}</Btn>)}{!d.times.length && <span className="kh-bad">{d.why}</span>}</div>)}</div>}
        {x?.capacity && !giua && <div className="kh-note">Lúc {f.time}: {x.capacity.chu}. Còn nhận được <b>{Math.max(0, x.capacity.nhan - x.capacity.dang)}</b> khách.</div>}</>}
      {x?.upcoming && <div className="kh-note wa">Khách đang có lịch <b>{ngayGio(x.upcoming.at)}</b>{x.upcoming.by && `, ${x.upcoming.by} đặt`}. Nên dời lịch đó thay vì đặt thêm. {x.upcoming.in_scope && onOpen && <Btn s onClick={() => onOpen(x.upcoming.id)}>Mở lịch đó</Btn>}</div>}
      <div className="lh-3">{dt ? <>
        <Field label="Phòng điều trị"><Chon label="Phòng điều trị" trong="Xếp sau" value={f.treatment_room} onChange={y => set({ treatment_room: y })} options={chonPhong(kho.rooms, clinic, true, a?.treatment_room, a?.treatment_room_name)} /></Field>
        <Field label="BS điều trị"><Chon label="BS điều trị" trong="Xếp sau" value={f.bs_dieu_tri} onChange={y => set({ bs_dieu_tri: y })} options={chonNguoi(kho.bs, a?.bs_dieu_tri, a?.bs_dieu_tri_name)} /></Field>
        <Field label="KTV điều trị"><Chon label="KTV điều trị" trong="Xếp sau" value={f.ktv} onChange={y => set({ ktv: y })} options={chonNguoi(kho.ktv, a?.ktv, a?.ktv_name)} /></Field></> : <>
        <Field label="Phòng tư vấn"><Chon label="Phòng tư vấn" trong="Xếp sau" value={f.room} onChange={y => set({ room: y })} options={chonPhong(kho.rooms, clinic, false, a?.room, a?.room_name)} /></Field>
        <Field label="BS tư vấn"><Chon label="BS tư vấn" trong="Xếp sau" value={f.doctor} onChange={y => set({ doctor: y })} options={chonNguoi(kho.bs, a?.doctor, a?.doctor_name)} /></Field>
        <Field label="Sale"><Chon label="Sale" trong="Xếp sau" value={f.sale} onChange={y => set({ sale: y })} options={chonNguoi(kho.sale, a?.sale, a?.sale_name)} /></Field></>}</div>
      <Trung x={x} />
      <Field label="Ghi chú"><textarea rows={2} className="kh-in" value={f.notes} onChange={e => set({ notes: e.target.value })} placeholder="Ví dụ: khách muốn bác sĩ nữ" /></Field>
    </div>
    <aside className="lh-ben">{!id ? <span className="kh-mu">Chọn khách để xem gói còn buổi, công nợ, lịch trước.</span> : k === false ? <span className="kh-mu">Không xem được thông tin của khách này.</span> : !k ? <Loading /> : <>
      {k.alerts.length > 0 && <div><Tag tone="rd">{k.alerts.join(', ')}</Tag></div>}{k.reminds?.length > 0 ? <LuuY list={k.reminds} /> : k.complain && <div className="kh-note wa">Khách đang có khiếu nại, hỏi thăm trước.</div>}{+k.debt > 0 && <div className="kh-note wa">Còn nợ <b>{vnd(k.debt)}</b></div>}
      <b>Gói còn buổi</b>{k.courses.map(g => <div key={g.id} className="kh-fx kh-sm"><span>{g.name}{g.until && <span className="kh-mu">, dùng tới {dmy(g.until)}</span>}</span><span className="kh-r">còn <b>{g.left}</b>/{g.total}</span></div>)}{k.expired?.map(g => <div key={g.id} className="kh-note wa">{g.name} còn {g.left} buổi nhưng hết hạn {dmy(g.until)}. Gia hạn ở hồ sơ khách, mục Gói và buổi.</div>)}{!k.courses.length && !k.expired?.length && <span className="kh-mu">Không còn gói nào</span>}
      <b>Lịch trước và sắp tới</b>{k.history.map(h => { const t = TT[maTT(h)] ?? [h.status]; return <div key={h.id} className="kh-fx kh-sm"><span>{ngayGio(h.at)}, {h.service}</span><span className="kh-r"><Tag plain tone={t[1]}>{t[0]}</Tag></span></div> })}{!k.history.length && <span className="kh-mu">Chưa có</span>}</>}</aside></div>
  </Modal>
}
