import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconPlus } from '@tabler/icons-react'
import { cancelShoot, checkShoot, getShoots, saveShoot } from '../../../api/marketing2'
import { useSetting } from '../../../store/configStore'
import { Body, Btn, Card, Check, Failed, Field, HeadActions, Loading, Menu, Modal, Tag, dm, useUrlState } from '../../../components/khung'
import { Table } from '../quangcao/theodoi'
import '../quangcao/theodoi.css'
import { addDays, dmt, today, useMkt } from './shared'

const local = v => { const d = new Date(v), p = n => String(n).padStart(2, '0'); return [`${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`, `${p(d.getHours())}:${p(d.getMinutes())}`] }
export default function LichQuay() {
  const m = useMkt(), [f, set] = useUrlState({ cu: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [del, setDel] = useState(null), [why, setWhy] = useState('')
  const load = useCallback(() => getShoots(f.cu).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [f.cu])
  useEffect(() => { load() }, [load, m.stamp])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  return <Body>
    <HeadActions>{d.can_edit && <Btn p onClick={() => setAsk({})}><IconPlus size={16} />Xếp lịch quay</Btn>}</HeadActions>
    {d.need.length > 0 && <Card title="Chưa xếp lịch quay" extra={<Tag tone="wa">{d.need.length}</Tag>}>{d.need.map(t => <div key={t.id} className="kh-row"><span className="td-g"><button type="button" className="kh-lnk" onClick={() => m.show(t.id)}>{t.title}</button><div className="kh-mu kh-sm">Đang ở bước {t.step}, hạn quay {dm(t.due)}</div></span>{d.can_edit && <Btn s p onClick={() => setAsk({ task: t.id, due: t.due })}>Xếp lịch</Btn>}</div>)}</Card>}
    <Card title="Lịch quay" extra={<span className="kh-r"><Check checked={f.cu} onChange={v => set({ cu: v ? '1' : '' })}>Hiện buổi đã qua</Check></span>}>
      <Table cols={[['Ngày, giờ'], ['Nội dung'], ['Địa điểm'], ['Bác sĩ, nhân vật'], ['Người quay'], ['Chuẩn bị'], d.can_edit && ['']]}>{d.results.map(s => <tr key={s.id}><td style={{ whiteSpace: 'nowrap' }}><b>{dmt(s.start).replace(' ', ', ')}</b><div className="kh-mu kh-sm">{s.minutes} phút</div></td><td>{s.tasks.map(t => <div key={t.id}><button type="button" className="kh-lnk" onClick={() => m.show(t.id)}>{t.title}</button></div>)}</td><td>{s.where}</td><td>{[s.doctor_name, s.talent].filter(Boolean).join(', ') || '—'}{s.warn.map(w => <div key={w} className="kh-bad kh-sm">{w}</div>)}</td><td>{s.crew.map(c => c.name).join(', ') || <span className="kh-bad">Chưa giao</span>}</td><td style={{ minWidth: 160 }}>{s.note || '—'}</td>{d.can_edit && <td className="n"><Menu label={`Thao tác buổi quay ${dmt(s.start)}`} items={[['Sửa', () => setAsk({ row: s })], ['Huỷ buổi quay', () => { setWhy(''); setDel(s) }]]} /></td>}</tr>)}{!d.results.length && <tr><td colSpan={7} className="kh-mu">Chưa có buổi quay nào.</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">Máy đối chiếu với lịch hẹn của bác sĩ, phòng và các buổi quay khác, trùng thì báo đỏ. Bác sĩ, người quay nhận tin khi xếp, đổi, huỷ.</div></Card>
    {ask && <ShootForm d={d} ask={ask} onClose={() => setAsk(null)} onDone={() => { load(); m.refresh() }} />}
    {del && <Modal title="Huỷ buổi quay?" submitText="Huỷ buổi quay" danger ready={!!why.trim()} onClose={() => setDel(null)} onSubmit={async () => { await cancelShoot(del.id, why.trim()); toast.success('Đã huỷ, báo người liên quan'); load(); m.refresh() }}><div>{dmt(del.start)}, {del.where}. Nội dung quay lại danh sách chưa xếp lịch.</div><Field label="Lý do" need><input autoFocus className="kh-in" maxLength={300} value={why} onChange={e => setWhy(e.target.value)} /></Field></Modal>}
  </Body>
}

function ShootForm({ d, ask, onClose, onDone }) {
  const { depts, people } = useMkt(), len = useSetting('mkt.shoot_minutes', 90), r = ask.row
  const [f, setF] = useState(() => { const [day, time] = r ? local(r.start) : [ask.due > today() ? ask.due : addDays(today(), 1), '09:00']; return { day, time, minutes: r?.minutes ?? len, tasks: r ? r.tasks.map(t => t.id) : ask.task ? [ask.task] : [], room: r?.room ?? '', place: r?.place ?? '', doctor: r?.doctor ?? '', talent: r?.talent ?? '', crew: r ? r.crew.map(c => c.id) : [], note: r?.note ?? '' } })
  const set = v => setF(o => ({ ...o, ...v })), [warn, setWarn] = useState([])
  const start = f.day && f.time ? new Date(`${f.day}T${f.time}:00`).toISOString() : '', body = { start, minutes: +f.minutes || 0, tasks: f.tasks, room: +f.room || null, place: f.place, doctor: +f.doctor || null, talent: f.talent, crew: f.crew, note: f.note }
  const key = JSON.stringify([start, body.minutes, body.room, body.doctor, f.crew])
  useEffect(() => { let on = true; const h = setTimeout(() => { if (!start || body.minutes < 15) return setWarn([]); checkShoot({ ...body, id: r?.id }).then(x => on && setWarn(x.data.warn)).catch(() => on && setWarn([])) }, 300); return () => { on = false; clearTimeout(h) } }, [key])
  const doctors = depts.bs?.people ?? [], docs = r?.doctor && !doctors.some(x => x.id === r.doctor) ? [...doctors, { id: r.doctor, name: r.doctor_name }] : doctors
  const all = [...d.tasks, ...(r?.tasks ?? []).filter(t => !d.tasks.some(x => x.id === t.id))], left = all.filter(t => !f.tasks.includes(t.id))
  const own = depts.video?.people ?? [], crew = [...own, ...people.filter(p => !own.some(o => o.id === p.id)), ...(r?.crew ?? []).filter(c => !people.some(p => p.id === c.id))], free = crew.filter(c => !f.crew.includes(c.id))
  const lack = [!f.tasks.length && 'nội dung', !start && 'ngày giờ', !f.room && !f.place.trim() && 'địa điểm'].filter(Boolean)
  const Picked = ({ ids, list, drop }) => ids.length > 0 && <div className="kh-fx" style={{ gap: 6 }}>{ids.map(id => <span key={id} className="kh-tag vi">{list.find(x => x.id === id)?.name ?? list.find(x => x.id === id)?.title}<button type="button" aria-label="Bỏ" style={{ border: 0, background: 'none', padding: 0 }} onClick={() => drop(id)}>×</button></span>)}</div>
  return <Modal title={r ? 'Sửa buổi quay' : 'Xếp lịch quay'} width={720} submitText={r ? 'Lưu' : 'Lưu lịch'} ready={!lack.length} extra={lack.length > 0 && <span className="kh-mu kh-sm" style={{ marginRight: 'auto' }}>Còn thiếu: {lack.join(', ')}</span>} onClose={onClose} onSubmit={async () => { await saveShoot(r?.id, body); toast.success(r ? 'Đã lưu, báo người liên quan' : 'Đã xếp lịch quay'); onDone() }}>
    <div className="kh-f"><span>Nội dung quay<em> *</em></span><Picked ids={f.tasks} list={all} drop={id => set({ tasks: f.tasks.filter(x => x !== id) })} />{left.length > 0 && <select className="kh-in" aria-label="Thêm nội dung" value="" onChange={e => set({ tasks: [...f.tasks, +e.target.value] })}><option value="">Thêm nội dung</option>{d.need.some(n => left.some(l => l.id === n.id)) && <optgroup label="Chưa xếp lịch">{left.filter(l => d.need.some(n => n.id === l.id)).map(t => <option key={t.id} value={t.id}>{t.title}</option>)}</optgroup>}<optgroup label="Việc khác">{left.filter(l => !d.need.some(n => n.id === l.id)).map(t => <option key={t.id} value={t.id}>{t.title}</option>)}</optgroup></select>}<small>Một buổi quay được nhiều nội dung.</small></div>
    <div className="kh-g2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(160px, 1fr))' }}><Field label="Ngày" need><input type="date" className="kh-in" min={r ? undefined : today()} value={f.day} onChange={e => set({ day: e.target.value })} /></Field><Field label="Giờ" need><input type="time" className="kh-in" value={f.time} onChange={e => set({ time: e.target.value })} /></Field><Field label="Thời lượng (phút)" need><input type="number" className="kh-in" min={15} max={720} step={15} value={f.minutes} onChange={e => set({ minutes: e.target.value })} /></Field></div>
    <div className="kh-g2 w"><Field label="Phòng"><select className="kh-in" value={f.room} onChange={e => set({ room: e.target.value })}><option value="">Không dùng phòng</option>{d.rooms.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field><Field label="Địa điểm khác"><input className="kh-in" maxLength={150} placeholder="Ví dụ: sảnh, quán cà phê, nhà khách" value={f.place} onChange={e => set({ place: e.target.value })} /></Field>
      <Field label="Bác sĩ"><select className="kh-in" value={f.doctor} onChange={e => set({ doctor: e.target.value })}><option value="">Không cần</option>{docs.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></Field><Field label="Nhân vật, khách mẫu"><input className="kh-in" maxLength={150} value={f.talent} onChange={e => set({ talent: e.target.value })} /></Field></div>
    <div className="kh-f"><span>Người quay</span><Picked ids={f.crew} list={crew} drop={id => set({ crew: f.crew.filter(x => x !== id) })} />{free.length > 0 && <select className="kh-in" aria-label="Thêm người quay" value="" onChange={e => set({ crew: [...f.crew, +e.target.value] })}><option value="">Thêm người quay</option>{free.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}</select>}</div>
    <Field label="Chuẩn bị"><textarea rows={2} className="kh-in" maxLength={500} placeholder="Khách mẫu đến trước 15 phút, mang 2 đèn, mic cài áo" value={f.note} onChange={e => set({ note: e.target.value })} /></Field>
    {warn.length > 0 && <div className="kh-note wa"><b>Đang trùng lịch:</b> {warn.join('; ')}. Vẫn lưu được nếu đã hẹn trước với nhau.</div>}
  </Modal>
}
