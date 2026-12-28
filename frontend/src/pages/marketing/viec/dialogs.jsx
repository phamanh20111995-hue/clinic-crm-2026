import { useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { createTask, previewSteps, updateTask } from '../../../api/marketing2'
import { catalogOptions, useCatalog, useSetting } from '../../../store/configStore'
import { Check, Field, Modal, dm, errText } from '../../../components/khung'
import { ProgramOptions, addDays, curStep, today, useMkt } from './shared'

const Opts = ({ list, empty }) => <>{empty && <option value="">{empty}</option>}{list.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</>
const active = l => l.filter(i => i.is_active)

export function PeopleOptions({ dept }) {
  const { depts, people } = useMkt(), own = depts[dept]?.people ?? [], rest = people.filter(p => !own.some(o => o.id === p.id))
  return <><option value="">Chưa giao</option>{own.length > 0 && <optgroup label={depts[dept].name}>{own.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</optgroup>}{rest.length > 0 && <optgroup label="Bộ phận khác">{rest.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</optgroup>}</>
}

/** request: tạo việc từ một yêu cầu, xong thì yêu cầu thành Đã nhận. preset: điền sẵn, dùng khi làm bản mới của một mẫu quảng cáo. */
export function NewTask({ request, preset, onClose, onDone }) {
  const m = useMkt(), briefMin = useSetting('mkt.brief_min', 4)
  const pillars = useCatalog('mkt_pillar'), stages = useCatalog('mkt_stage'), types = active(m.types), channels = active(m.channels), briefs = active(m.briefs)
  const [f, setF] = useState(() => ({ title: request?.title ?? '', type: '', program: null, channels: [], due: request && request.need_by > addDays(today(), 3) ? request.need_by : addDays(today(), 10), time: '19:00', pillar: '', stage: '', medical: false, has_customer: false, brief: request ? { msg: request.why } : {}, who: {}, ...preset?.values }))
  const type = f.type || types[0]?.code || '', set = v => setF(x => ({ ...x, ...v }))
  const [steps, setSteps] = useState(null), [why, setWhy] = useState('')
  const doctor = f.medical || f.has_customer
  useEffect(() => {
    if (!type || !f.due) return
    let on = true
    previewSteps({ type, due: f.due, medical: doctor ? 1 : '' }).then(r => { if (on) { setSteps(r.data); setWhy('') } }).catch(e => { if (on) { setSteps(null); setWhy(errText(e, 'Không xem trước được các bước.')) } })
    return () => { on = false }
  }, [type, f.due, doctor])
  const filled = briefs.filter(b => (f.brief[b.code] || '').trim()).length, need = Math.min(briefMin, briefs.length), tight = steps && steps[0] && steps[0].due < today()
  const submit = async () => {
    const who = m.manage ? Object.fromEntries(Object.entries(f.who).filter(([k]) => steps?.some(s => s.key === k))) : {}
    const r = await createTask({ ...f, title: f.title.trim(), type, time: f.time || null, who, ...(request && { request: request.id }) })
    toast.success(r.data.status === 'cho' ? 'Đã tạo, đang chờ đủ đề bài' : `Đã tạo, báo ${curStep(r.data)?.assignee_name || 'bộ phận'}`)
    m.refresh(); onDone?.(r.data)
  }
  return (
    <Modal title={request ? `Nhận yêu cầu ${request.code}` : 'Tạo việc'} width={720} submitText="Tạo việc" ready={!!(f.title.trim() && type && f.channels.length && f.due && steps)} onClose={onClose} onSubmit={submit}>
      {preset?.note && <div className="kh-note">{preset.note}</div>}
      {request && <div className="kh-note">{request.by} cần trước {dm(request.need_by)}. {request.why}</div>}
      <Field label="Tên việc" need><input autoFocus className="kh-in" maxLength={200} value={f.title} onChange={e => set({ title: e.target.value })} /></Field>
      <div className="kh-g2 w">
        <Field label="Loại việc" need><select className="kh-in" value={type} onChange={e => set({ type: e.target.value, who: {} })}><Opts list={catalogOptions(m.types)} /></select></Field>
        <Field label="Chương trình"><select className="kh-in" value={f.program ?? ''} onChange={e => set({ program: e.target.value ? +e.target.value : null })}><ProgramOptions /></select></Field>
        <Field label="Ngày đăng" need><input type="date" className="kh-in" min={today()} value={f.due} onChange={e => set({ due: e.target.value })} /></Field>
        <Field label="Giờ đăng"><input type="time" className="kh-in" value={f.time} onChange={e => set({ time: e.target.value })} /></Field>
      </div>
      <div className="kh-f"><span>Kênh đăng<em> *</em></span><div className="kh-fx">{channels.map(c => { const on = f.channels.includes(c.code); return <button type="button" key={c.code} aria-pressed={on} className={`kh-btn s${on ? ' p' : ''}`} onClick={() => set({ channels: on ? f.channels.filter(x => x !== c.code) : [...f.channels, c.code] })}>{c.name}</button> })}</div></div>
      <Check checked={f.medical} onChange={v => set({ medical: v })}>Có nội dung chuyên môn, cần bác sĩ duyệt</Check>
      <Check checked={f.has_customer} onChange={v => set({ has_customer: v })}>Có ảnh hoặc video của khách, cần khách đồng ý dùng ảnh</Check>
      <div className="kh-g2">
        <Field label="Trụ cột nội dung"><select className="kh-in" value={f.pillar} onChange={e => set({ pillar: e.target.value })}><Opts empty="Chưa chọn" list={catalogOptions(pillars)} /></select></Field>
        <Field label="Giai đoạn khách"><select className="kh-in" value={f.stage} onChange={e => set({ stage: e.target.value })}><Opts empty="Chưa chọn" list={catalogOptions(stages)} /></select></Field>
      </div>
      <div className="kh-stk"><div><b>Đề bài</b> <span className="kh-mu kh-sm">{filled}/{briefs.length} mục, cần ít nhất {need} mục mới bắt đầu làm</span></div>
        <div className="kh-g2 w">{briefs.map(b => <Field key={b.code} label={b.name}><textarea rows={2} className="kh-in" maxLength={1000} value={f.brief[b.code] ?? ''} onChange={e => set({ brief: { ...f.brief, [b.code]: e.target.value } })} /></Field>)}</div></div>
      {why && <div className="kh-note wa">{why}</div>}
      {steps && <div className={`kh-note${tight ? ' wa' : ''}`}><b>Các bước, hạn tính lùi từ ngày đăng</b>
        <div className="kh-stk" style={{ marginTop: 8, gap: 6 }}>{steps.map(s => <div key={s.key} style={{ display: 'grid', gridTemplateColumns: '1fr 58px minmax(130px, 190px)', gap: 10, alignItems: 'center' }}>
          <span>{s.name}</span><span className={s.due < today() ? 'kh-bad' : ''}>{dm(s.due)}</span>
          {m.manage ? <select className="kh-in" style={{ height: 30 }} aria-label={`Người làm ${s.name}`} value={(s.key in f.who ? f.who[s.key] : s.assignee) ?? ''} onChange={e => set({ who: { ...f.who, [s.key]: e.target.value ? +e.target.value : null } })}><PeopleOptions dept={s.dept} /></select> : <span>{s.assignee_name || m.depts[s.dept]?.name}</span>}
        </div>)}</div>{tight && <div style={{ marginTop: 8 }}>Ngày đăng quá gần, vài bước đã trễ ngay từ đầu.</div>}</div>}
    </Modal>
  )
}

export function BackModal({ task, to, onClose }) {
  const { run } = useMkt(), errors = active(useCatalog('mkt_error'))
  const pre = task.steps.slice(0, task.current).filter(s => s.kind === 'lam')
  const [f, setF] = useState({ to: pre.some(s => s.id === to) ? to : pre.at(-1)?.id, error: '', at: '', text: '' }), set = v => setF({ ...f, ...v })
  return <Modal title={`Trả lại: ${task.title}`} submitText="Trả lại" danger ready={!!(f.to && f.error && f.text.trim())} onClose={onClose} onSubmit={() => run(task, 'back', { step: curStep(task).id, ...f }, 'Đã trả lại, báo người sửa')}>
    <div className="kh-g2">
      <Field label="Trả về bước"><select className="kh-in" value={f.to} onChange={e => set({ to: +e.target.value })}>{pre.map(s => <option key={s.id} value={s.id}>{s.name}{s.assignee_name && ` (${s.assignee_name})`}</option>)}</select></Field>
      <Field label="Loại lỗi" need><select className="kh-in" value={f.error} onChange={e => set({ error: e.target.value })}><option value="">Chọn loại lỗi</option>{errors.map(i => <option key={i.code} value={i.code}>{i.name}</option>)}</select></Field>
    </div>
    <Field label="Cần sửa gì" need><textarea autoFocus rows={3} maxLength={500} className="kh-in" value={f.text} onChange={e => set({ text: e.target.value })} /></Field>
    <Field label="Vị trí"><input className="kh-in" maxLength={80} placeholder="Giây 0:12, ảnh 2, đoạn cuối" value={f.at} onChange={e => set({ at: e.target.value })} /></Field>
  </Modal>
}

export function PublishModal({ task, onClose }) {
  const { run, channelOf } = useMkt(), checks = active(useCatalog('mkt_check')), needConsent = useSetting('mkt.need_consent', true)
  const [links, setLinks] = useState(task.links ?? {}), [ok, setOk] = useState([])
  const blocked = task.has_customer && !task.consent && needConsent
  const ready = !blocked && task.channels.every(c => /^https?:\/\/\S+\.\S+/.test((links[c] ?? '').trim())) && checks.every(c => ok.includes(c.code))
  return <Modal title={`Đăng: ${task.title}`} submitText="Đã đăng" ready={ready} onClose={onClose} onSubmit={() => run(task, 'next', { step: curStep(task).id, links, checks: ok }, 'Đã đăng xong')}>
    {blocked && <div className="kh-note wa">Bài có ảnh khách nhưng chưa xác nhận khách đồng ý. Mở chi tiết việc để xác nhận trước.</div>}
    {checks.length > 0 && <div className="kh-stk"><b>Kiểm tra trước khi đăng</b>{checks.map(c => <Check key={c.code} checked={ok.includes(c.code)} onChange={v => setOk(v ? [...ok, c.code] : ok.filter(x => x !== c.code))}>{c.name}</Check>)}</div>}
    {task.channels.map(c => <Field key={c} label={`Link bài trên ${channelOf[c]?.name ?? c}`} need><input className="kh-in" type="url" placeholder="Dán link sau khi đăng, bắt đầu bằng https://" value={links[c] ?? ''} onChange={e => setLinks({ ...links, [c]: e.target.value })} /></Field>)}
  </Modal>
}

/** Hộp cần lý do: huỷ, mở lại. */
export function ReasonModal({ ask, onClose }) {
  const { run } = useMkt(), [why, setWhy] = useState(''), cancel = ask.type === 'cancel'
  const verb = cancel ? 'Huỷ việc' : ask.task.status === 'huy' ? 'Khôi phục' : 'Mở lại'
  return <Modal title={`${verb}: ${ask.task.title}`} submitText={verb} danger={cancel} ready={!!why.trim()} onClose={onClose} onSubmit={() => run(ask.task, ask.type, { reason: why }, cancel ? 'Đã huỷ việc' : 'Đã mở lại')}>
    {!cancel && ask.task.status === 'xong' && <div className="kh-note">Việc quay lại bước cuối để đăng lại, link cũ vẫn giữ.</div>}
    <Field label="Lý do" need><textarea autoFocus rows={3} maxLength={300} className="kh-in" value={why} onChange={e => setWhy(e.target.value)} /></Field>
  </Modal>
}

/** Sửa mọi thông tin đã nhập lúc tạo. Đề bài sửa ngay trong khung chi tiết; người làm ở Giao người, đổi hạn. */
export function EditInfo({ t, onClose }) {
  const { types, channels, run, refresh, manage } = useMkt(), pillars = useCatalog('mkt_pillar'), stages = useCatalog('mkt_stage')
  const [f, setF] = useState({ title: t.title, program: t.program, due: t.due, type: t.type, channels: t.channels, time: t.time, pillar: t.pillar, stage: t.stage, medical: t.medical, has_customer: t.has_customer }), set = v => setF({ ...f, ...v })
  const sel = (k, list) => <select className="kh-in" value={f[k]} onChange={e => set({ [k]: e.target.value })}><option value="">Chưa chọn</option>{catalogOptions(list, t[k]).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
  return <Modal title="Sửa thông tin" width={720} ready={!!(f.title.trim() && f.channels.length && f.due)} onClose={onClose} onSubmit={async () => { const { due, ...body } = Object.fromEntries(Object.entries({ ...f, title: f.title.trim() }).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(t[k]))); if ('time' in body) body.time = body.time || null; if (Object.keys(body).length) await updateTask(t.id, body); if (due) await run(t, 'due', { due }); if (due || Object.keys(body).length) { refresh(); toast.success('Đã lưu') } }}>
    <Field label="Tên việc" need><input autoFocus className="kh-in" maxLength={200} value={f.title} onChange={e => set({ title: e.target.value })} /></Field>
    <div className="kh-g2 w"><Field label="Loại việc"><select className="kh-in" disabled={!t.can_rebuild} value={f.type} onChange={e => set({ type: e.target.value })}>{catalogOptions(types, t.type).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></Field>
      <Field label="Chương trình"><select className="kh-in" value={f.program ?? ''} onChange={e => set({ program: e.target.value ? +e.target.value : null })}><ProgramOptions value={t.program} /></select></Field>
      <Field label="Ngày đăng" help={manage ? 'Đổi ngày thì các bước chưa xong dời theo.' : 'Nhờ Lead đổi ngày đăng.'}><input type="date" className="kh-in" disabled={!manage} value={f.due} onChange={e => set({ due: e.target.value })} /></Field><Field label="Giờ đăng"><input type="time" className="kh-in" value={f.time} onChange={e => set({ time: e.target.value })} /></Field><Field label="Trụ cột nội dung">{sel('pillar', pillars)}</Field><Field label="Giai đoạn khách">{sel('stage', stages)}</Field></div>
    <div className="kh-f"><span>Kênh đăng<em> *</em></span><div className="kh-fx">{channels.filter(c => c.is_active || t.channels.includes(c.code)).map(c => { const on = f.channels.includes(c.code); return <button type="button" key={c.code} aria-pressed={on} className={`kh-btn s${on ? ' p' : ''}`} onClick={() => set({ channels: on ? f.channels.filter(x => x !== c.code) : [...f.channels, c.code] })}>{c.name}</button> })}</div></div>
    <Check disabled={!t.can_rebuild} checked={f.medical} onChange={v => set({ medical: v })}>Có nội dung chuyên môn, cần bác sĩ duyệt</Check>
    <Check disabled={!t.can_rebuild} checked={f.has_customer} onChange={v => set({ has_customer: v })}>Có ảnh hoặc video của khách</Check>
    <div className="kh-mu kh-sm">{t.can_rebuild ? 'Đổi loại việc hoặc hai mục trên thì các bước được xếp lại.' : 'Loại việc và hai mục trên chỉ đổi được khi việc còn ở bước đầu.'} Đề bài sửa ngay trong khung chi tiết, người làm ở Giao người, đổi hạn.</div>
  </Modal>
}


export function AssignModal({ task, onClose }) {
  const { run } = useMkt(), rows = useMemo(() => task.steps.filter((s, i) => i >= task.current), [task])
  const [who, setWho] = useState(() => Object.fromEntries(rows.map(s => [s.id, s.assignee ?? '']))), [due, setDue] = useState(task.due)
  const changed = rows.filter(s => String(who[s.id]) !== String(s.assignee ?? ''))
  return <Modal title={`Giao người, đổi hạn: ${task.title}`} ready={!!due && (changed.length > 0 || due !== task.due)} onClose={onClose} onSubmit={async () => {
    for (const s of changed) await run(task, 'assign', { step: s.id, person: who[s.id] || null })
    if (due !== task.due) await run(task, 'due', { due })
    toast.success('Đã lưu')
  }}>
    <Field label="Ngày đăng" help="Đổi ngày thì các bước chưa xong dời theo."><input type="date" className="kh-in" value={due} onChange={e => setDue(e.target.value)} /></Field>
    {rows.map(s => <Field key={s.id} label={`${s.name}, hạn ${dm(s.due)}`}><select className="kh-in" value={who[s.id]} onChange={e => setWho({ ...who, [s.id]: e.target.value ? +e.target.value : '' })}><PeopleOptions dept={s.dept} /></select></Field>)}
  </Modal>
}
