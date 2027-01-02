import { Extra } from './YeuCau'
import { useEffect, useState } from 'react'
import { IconChevronDown, IconChevronRight } from '@tabler/icons-react'
import toast from 'react-hot-toast'
import { createTask, getTask, updateTask } from '../../../api/marketing2'
import { catalogOptions, useCatalog, useSetting } from '../../../store/configStore'
import { Check, Field, Modal, Seg, dm, showErr } from '../../../components/khung'
import { ProgramOptions, addDays, curStep, today, useMkt } from './shared'
import { StepsTable, clashNames, usePlan } from './han'
import { dg } from './gio'
import { Caption, DETAIL, Refs, Shots, Sources, packSources, srcName, toForm } from './tulieu'
import './taoviec.css'

/* Form tạo việc và form sửa thông tin. Hai form dùng chung các mảnh ở đây để không lệch ô. */
const active = l => l.filter(i => i.is_active)
const Opts = ({ list, empty }) => <>{empty && <option value="">{empty}</option>}{list.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</>
/** Hàng nút chọn. many: chọn nhiều, value là mảng. */
export function Chips({ label, need, help, options, value, many, onChange }) {
  const on = c => (many ? value.includes(c) : value === c)
  return <div className="kh-f" role="group" aria-label={label}><span>{label}{need && <em> *</em>}</span><div className="kh-fx">{options.map(o => <button type="button" key={o.value} aria-pressed={on(o.value)} className={`kh-btn s${on(o.value) ? ' p' : ''}`} onClick={() => onChange(many ? (on(o.value) ? value.filter(x => x !== o.value) : [...value, o.value]) : o.value)}>{o.label}</button>)}</div>{help && <small>{help}</small>}</div>
}
/** Mục thu gọn. */
function Fold({ title, sub, open: start, force, children }) {
  const [own, setOwn] = useState(null), open = own ?? !!(start || force), Icon = open ? IconChevronDown : IconChevronRight
  return <section className="tv-x fo"><button type="button" className="tv-h" aria-expanded={open} onClick={() => setOwn(!open)}><Icon size={16} /><span><b>{title}</b><span className="kh-mu kh-sm">{sub}</span></span></button>{open && <div>{children}</div>}</section>
}
const picked = (list, codes) => list.filter(i => i.is_active || codes.includes(i.code)).map(i => ({ value: i.code, label: i.name }))

/** Phần thiết kế, quay dựng cần biết: yêu cầu, kích thước, số lượng, khách làm gì, bắt buộc và không được có. */
export function NeedFields({ f, set, detail, avoid }) {
  const sizes = useCatalog('mkt_size'), lengths = useCatalog('mkt_length'), wants = useCatalog('mkt_want')
  return <>
    <Field label="Yêu cầu" need><textarea rows={3} className="kh-in" maxLength={3000} placeholder="Muốn làm gì, cho ai, giọng thế nào. 1 đến 2 câu là đủ" value={f.need} onChange={e => set({ need: e.target.value })} /></Field>
    {detail && <div className="kh-g2 w"><Chips label="Kích thước" need many options={picked(sizes, f.sizes)} value={f.sizes} onChange={v => set({ sizes: v, sized: true })} help={f.sized ? undefined : 'Tự gợi ý theo kênh đã chọn, bấm để đổi.'} />
      {detail === 'anh' ? <Field label="Số ảnh" need><input type="number" min={1} max={100} className="kh-in" value={f.pics ?? ''} onChange={e => set({ pics: e.target.value === '' ? null : parseInt(e.target.value, 10) })} /></Field>
        : <Field label="Thời lượng"><select className="kh-in" value={f.length} onChange={e => set({ length: e.target.value })}><Opts empty="Chưa chọn" list={catalogOptions(lengths, f.length)} /></select></Field>}</div>}
    <Chips label="Muốn khách làm gì" need options={picked(wants, [f.want])} value={f.want} onChange={want => set({ want })} />
    <div className="kh-g2 w"><Field label="Bắt buộc có"><input className="kh-in" maxLength={300} placeholder="Logo, giá, hotline, tên bác sĩ" value={f.must} onChange={e => set({ must: e.target.value })} /></Field><Field label="Không được có"><input className="kh-in" maxLength={300} placeholder="Câu, hình không được dùng" value={f.avoid} onChange={e => set({ avoid: e.target.value })} /></Field></div>
    {avoid && <div className="kh-note" style={{ whiteSpace: 'pre-wrap' }}><b>Chương trình dặn không được nói:</b> {avoid}</div>}
  </>
}
export const needOk = (f, detail) => !!(f.need.trim() && f.want && (!detail || f.sizes.length) && (detail !== 'anh' || f.pics >= 1))
const suggest = (channels, codes, detail) => [...new Set(codes.map(c => channels.find(x => x.code === c)?.data[`size_${detail}`]).filter(Boolean))]
const PICK = ['need', 'sizes', 'pics', 'length', 'want', 'must', 'avoid']
const BLANK = { need: '', sizes: [], pics: 1, length: '30', want: '', must: '', avoid: '', urgent: false, caption: '', refs: [], shots: [], sources: [] }

/** request: tạo việc từ một yêu cầu, xong thì yêu cầu thành Đã nhận. preset: điền sẵn, dùng khi làm bản mới của một mẫu quảng cáo. */
export function NewTask({ request, preset, onClose, onDone }) {
  const m = useMkt(), pillars = useCatalog('mkt_pillar'), stages = useCatalog('mkt_stage'), sizes = useCatalog('mkt_size'), lengths = useCatalog('mkt_length'), min = useSetting('mkt.brief_min', 0)
  const types = active(m.types), channels = active(m.channels), briefs = active(m.briefs)
  const [f, setF] = useState(() => ({ title: request?.title ?? '', type: '', program: null, channels: [], due: request && request.need_by > addDays(today(), 3) ? request.need_by : addDays(today(), 10), time: '19:00', pillar: '', stage: '', medical: false, has_customer: false, brief: {}, ...BLANK, need: request?.why ?? '', ...preset?.values }))
  const type = f.type || types[0]?.code || '', data = m.typeOf[type]?.data ?? {}, detail = data.detail || '', live = new Set(active(sizes).map(s => s.code))
  // chưa tự chọn kích thước thì đi theo kênh và loại việc
  const auto = f.sized || !detail ? f.sizes : suggest(m.channels, f.channels, detail).filter(c => live.has(c)), v = { ...f, sizes: detail ? auto : [] }
  const set = x => setF(o => ({ ...o, ...x }))
  const plan = usePlan({ type, due: f.due, time: f.time, medical: f.medical || f.has_customer }), names = clashNames(plan.data)
  const dropSrc = i => set({ sources: f.sources.filter((_, k) => k !== i), shots: f.shots.map(s => ({ ...s, src: s.src === i ? null : s.src > i ? s.src - 1 : s.src })) })
  const submit = async () => {
    const { items, files, at } = packSources(f.sources), keys = plan.data.steps.map(s => s.key), only = o => Object.fromEntries(Object.entries(o).filter(([k]) => keys.includes(k)))
    const { sized, sources, ...rest } = v                                     // eslint-disable-line no-unused-vars
    const body = { ...rest, title: f.title.trim(), type, time: f.time || null, sources: items, refs: f.refs.filter(r => r.url.trim()), shots: detail ? f.shots.map(s => ({ ...s, src: s.src === null ? null : at[s.src] })) : [],
      pics: detail === 'anh' ? f.pics : null, length: detail === 'canh' && lengths.some(l => l.code === f.length && l.is_active) ? f.length : '', brief: data.brief ? f.brief : { ...preset?.values?.brief }, ...(m.manage && { who: only(plan.who), minutes: only(plan.mins) }), ...(request && { request: request.id }) }
    const r = await createTask(toForm(body, files))
    toast.success(r.data.status === 'cho' ? 'Đã tạo, đang chờ đủ đề bài' : `Đã tạo, báo ${curStep(r.data)?.assignee_name || 'bộ phận'}`)
    m.refresh(); onDone?.(r.data)
  }
  return (
    <Modal title={request ? `Nhận yêu cầu ${request.code}` : 'Tạo việc'} width={780} submitText="Tạo việc" ready={!!(f.title.trim() && type && f.channels.length && f.due && f.time && needOk(v, detail) && plan.data && !plan.busy && !plan.err)} onClose={onClose} onSubmit={submit}>
      {preset?.note && <div className="kh-note">{preset.note}</div>}
      {request && <div className="kh-note">{request.by} cần trước {dm(request.need_by)}. {request.why}<Extra r={request} /></div>}
      <Field label="Tên việc" need><input autoFocus className="kh-in" maxLength={200} placeholder="Ví dụ: Trị sẹo rỗ có đau không?" value={f.title} onChange={e => set({ title: e.target.value })} /></Field>
      <div className="kh-g2 w">
        <Field label="Loại việc" need><select className="kh-in" value={type} onChange={e => set({ type: e.target.value, sized: false })}><Opts list={catalogOptions(m.types)} /></select></Field>
        <Field label="Chương trình"><select className="kh-in" value={f.program ?? ''} onChange={e => set({ program: e.target.value ? +e.target.value : null })}><ProgramOptions /></select></Field>
        <Field label="Ngày đăng" need><input type="date" className="kh-in" min={today()} value={f.due} onChange={e => set({ due: e.target.value })} /></Field>
        <Field label="Giờ đăng" need><input type="time" className="kh-in" value={f.time} onChange={e => set({ time: e.target.value })} /></Field>
      </div>
      <Chips label="Kênh đăng" need many options={channels.map(c => ({ value: c.code, label: c.name }))} value={f.channels} onChange={c => set({ channels: c })} />
      <div className="kh-f"><span>Ưu tiên</span><div><Seg label="Ưu tiên" value={f.urgent} onChange={urgent => set({ urgent })} options={[[false, 'Thường'], [true, 'Gấp']]} /></div></div>
      <NeedFields f={v} set={set} detail={detail} avoid={m.team.programs.find(p => p.id === f.program)?.avoid} />
      <Check checked={f.medical} onChange={x => set({ medical: x })}>Có nội dung chuyên môn, cần bác sĩ duyệt</Check>
      <Check checked={f.has_customer} onChange={x => set({ has_customer: x })}>Có ảnh hoặc video của khách, cần khách đồng ý dùng ảnh</Check>
      <div className="tv-x"><div><b>Bài tham khảo</b><div className="kh-mu kh-sm">Bài của nơi khác hoặc bài cũ của mình để học theo. Không bắt buộc.</div></div><Refs rows={f.refs} onChange={refs => set({ refs })} /></div>
      <div className="tv-x"><div><b>Tư liệu gốc</b><div className="kh-mu kh-sm">Ảnh, video thật để thiết kế và quay dựng dùng. Chưa có thì bỏ trống, bổ sung sau trong chi tiết việc.</div></div><Sources title={f.title} due={f.due} rows={f.sources} onChange={sources => set({ sources })} onRemove={dropSrc} /></div>
      {data.brief && <Fold title="Mục đề bài" sub={min ? `Cần ít nhất ${Math.min(min, briefs.length)} mục mới bắt đầu làm.` : 'Không bắt buộc, điền mục nào giúp người viết hiểu khách hơn.'} open={min > 0 || Object.values(f.brief).some(Boolean)}><div className="kh-g2 w">{briefs.map(b => <Field key={b.code} label={b.name}><textarea rows={2} className="kh-in" maxLength={1000} value={f.brief[b.code] ?? ''} onChange={e => set({ brief: { ...f.brief, [b.code]: e.target.value } })} /></Field>)}</div></Fold>}
      <Fold title={detail ? `${DETAIL[detail].title}, chữ đăng kèm` : 'Chữ đăng kèm bài'} sub={`Ai có sẵn thì viết luôn. ${detail ? DETAIL[detail].add : 'Content viết tiếp khi làm.'}`}>{detail && <Shots kind={detail} rows={f.shots} onChange={shots => set({ shots })} options={f.sources.map((s, i) => [i, srcName(s, i)])} />}<Caption value={f.caption} onChange={caption => set({ caption })} /></Fold>
      <Fold title="Các bước, hạn và người làm" force={plan.data?.late} sub={!plan.data ? plan.err || 'Đang xếp…' : plan.data.late ? 'Không đủ thời gian, xem bên dưới.' : names ? <span>{plan.data.steps.length} bước. <b className="kh-bad">{names} đang kín việc</b>, mở ra để {m.manage ? 'đổi người hoặc hạn' : 'xem'}.</span> : `${plan.data.steps.length} bước, bắt đầu ${dg(plan.data.start)}. ${m.manage ? 'Đổi khi cần.' : 'Lead đổi khi cần.'}`}><StepsTable plan={plan} edit={m.manage} /></Fold>
      <Fold title="Phân loại để báo cáo" sub="Trụ cột nội dung, giai đoạn khách. Content hoặc Lead điền."><div className="kh-g2"><Field label="Trụ cột nội dung"><select className="kh-in" value={f.pillar} onChange={e => set({ pillar: e.target.value })}><Opts empty="Chưa chọn" list={catalogOptions(pillars)} /></select></Field><Field label="Giai đoạn khách"><select className="kh-in" value={f.stage} onChange={e => set({ stage: e.target.value })}><Opts empty="Chưa chọn" list={catalogOptions(stages)} /></select></Field></div></Fold>
      {plan.err && plan.data && <div className="kh-err">{plan.err}</div>}
    </Modal>
  )
}

/** Sửa mọi thông tin đã nhập lúc tạo. Tư liệu, tham khảo, nội dung chi tiết sửa ngay ở khung chi tiết; người làm và hạn từng bước ở Giao người, đổi hạn. */
export function EditInfo({ t, onClose }) {
  if (t.need === undefined) return <EditLoad id={t.id} onClose={onClose} />
  return <EditForm t={t} onClose={onClose} />
}
function EditLoad({ id, onClose }) {
  const [t, setT] = useState(null)
  useEffect(() => { let on = true; getTask(id).then(r => on && setT(r.data)).catch(e => { showErr(e, 'Không tải được việc này.'); if (on) onClose() }); return () => { on = false } }, [id])
  return t && <EditForm t={t} onClose={onClose} />
}
function EditForm({ t, onClose }) {
  const { types, typeOf, channels, run, refresh, manage, team } = useMkt(), pillars = useCatalog('mkt_pillar'), stages = useCatalog('mkt_stage')
  const [f, setF] = useState(() => ({ ...Object.fromEntries(['title', 'program', 'due', 'type', 'channels', 'time', 'pillar', 'stage', 'medical', 'has_customer', 'urgent', ...PICK].map(k => [k, t[k]])), sized: true })), set = v => setF(o => ({ ...o, ...v })), detail = typeOf[f.type]?.data.detail || ''
  const sel = (k, list) => <select className="kh-in" value={f[k]} onChange={e => set({ [k]: e.target.value })}><Opts empty="Chưa chọn" list={catalogOptions(list, t[k])} /></select>
  const save = async () => {
    const { due, ...body } = Object.fromEntries(Object.entries({ ...f, title: f.title.trim() }).filter(([k, v]) => k !== 'sized' && JSON.stringify(v) !== JSON.stringify(t[k])))
    if ('time' in body) body.time = body.time || null
    if (Object.keys(body).length) await updateTask(t.id, body)
    if (due) await run(t, 'due', { due })
    if (due || Object.keys(body).length) { refresh(); toast.success('Đã lưu') }
  }
  return <Modal title="Sửa thông tin" width={780} ready={!!(f.title.trim() && f.channels.length && f.due && f.need.trim())} onClose={onClose} onSubmit={save}>
    <Field label="Tên việc" need><input autoFocus className="kh-in" maxLength={200} value={f.title} onChange={e => set({ title: e.target.value })} /></Field>
    <div className="kh-g2 w"><Field label="Loại việc"><select className="kh-in" disabled={!t.can_rebuild} value={f.type} onChange={e => set({ type: e.target.value })}><Opts list={catalogOptions(types, t.type)} /></select></Field>
      <Field label="Chương trình"><select className="kh-in" value={f.program ?? ''} onChange={e => set({ program: e.target.value ? +e.target.value : null })}><ProgramOptions value={t.program} /></select></Field>
      <Field label="Ngày đăng" help={manage ? 'Đổi ngày, giờ đăng thì hạn các bước chưa xong được xếp lại.' : 'Nhờ Lead đổi ngày đăng.'}><input type="date" className="kh-in" disabled={!manage} value={f.due} onChange={e => set({ due: e.target.value })} /></Field><Field label="Giờ đăng"><input type="time" className="kh-in" value={f.time} onChange={e => set({ time: e.target.value })} /></Field></div>
    <Chips label="Kênh đăng" need many options={picked(channels, t.channels)} value={f.channels} onChange={c => set({ channels: c })} />
    <div className="kh-f"><span>Ưu tiên</span><div><Seg label="Ưu tiên" value={f.urgent} onChange={urgent => set({ urgent })} options={[[false, 'Thường'], [true, 'Gấp']]} /></div></div>
    <NeedFields f={f} set={set} detail={detail} avoid={team.programs.find(p => p.id === f.program)?.avoid} />
    <Check disabled={!t.can_rebuild} checked={f.medical} onChange={v => set({ medical: v })}>Có nội dung chuyên môn, cần bác sĩ duyệt</Check>
    <Check disabled={!t.can_rebuild} checked={f.has_customer} onChange={v => set({ has_customer: v })}>Có ảnh hoặc video của khách, cần khách đồng ý dùng ảnh</Check>
    <div className="kh-g2"><Field label="Trụ cột nội dung">{sel('pillar', pillars)}</Field><Field label="Giai đoạn khách">{sel('stage', stages)}</Field></div>
    <div className="kh-mu kh-sm">{t.can_rebuild ? 'Đổi loại việc hoặc hai ô tích ở trên thì các bước được xếp lại.' : 'Loại việc và hai ô tích ở trên chỉ đổi được khi việc còn ở bước đầu.'} Tư liệu gốc, bài tham khảo, nội dung chi tiết sửa ngay trong khung chi tiết. Người làm và hạn từng bước ở Giao người, đổi hạn.</div>
  </Modal>
}
