import { useCallback, useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { getRescue, previewSteps } from '../../../api/marketing2'
import { Btn, Field, Modal, Tag, dm, errText, showErr } from '../../../components/khung'
import { today, useMkt } from './shared'
import { Dur, EndInput, dg, dur, useWork } from './gio'
import './taoviec.css'

const now = () => new Date().toISOString()
export function PeopleOptions({ dept }) {
  const { depts, people } = useMkt(), own = depts[dept]?.people ?? [], rest = people.filter(p => !own.some(o => o.id === p.id))
  return <><option value="">Chưa giao</option>{own.length > 0 && <optgroup label={depts[dept].name}>{own.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</optgroup>}{rest.length > 0 && <optgroup label="Bộ phận khác">{rest.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</optgroup>}</>
}

/** Các bước, hạn, người làm do máy chủ xếp. args: {type, medical, due, time} hoặc {task, due, time}. Người và thời gian đã sửa tay giữ riêng, đổi loại việc thì bỏ. */
export function usePlan(args) {
  const [data, setData] = useState(null), [err, setErr] = useState(''), [who, setWho] = useState({}), [mins, setMins] = useState({}), [busy, setBusy] = useState(false)
  const turn = useRef(0), key = JSON.stringify(args), scope = args.task ?? args.type, last = useRef(scope)
  const send = useCallback(async (w, m, pin) => {
    const a = JSON.parse(key), n = ++turn.current
    if (!a.due || (!a.task && !a.type)) { setBusy(false); return null }
    setBusy(true)
    try { const r = await previewSteps({ ...a, who: w, minutes: m, pin }); if (n === turn.current) { setData(r.data); setErr('') } return r.data } catch (e) { if (n === turn.current && !pin) setErr(errText(e, 'Không xem trước được các bước.')); if (pin) throw e; return null } finally { if (n === turn.current) setBusy(false) }
  }, [key])
  useEffect(() => {
    if (last.current !== scope) { last.current = scope; if (Object.keys(who).length || Object.keys(mins).length) { setWho({}); setMins({}); return } }
    setBusy(true)                       // chưa xếp xong thì chưa cho lưu
    const t = setTimeout(() => send(who, mins), 220)
    return () => clearTimeout(t)
  }, [send, who, mins, scope])
  const pin = async (k, end, undo) => {
    try { const d = await send(who, mins, { key: k, end }); if (d) { setMins(Object.fromEntries(d.steps.filter(s => s.minutes !== s.base).map(s => [s.key, s.minutes]))); if (new Date(d.steps.find(s => s.key === k).end).getTime() !== new Date(end).getTime()) toast('Ngoài giờ làm việc nên đã đưa về cuối buổi trước.') } } catch (e) { undo(); showErr(e) }
  }
  return { data, err, busy, who, mins, setWho: (k, v) => setWho(w => ({ ...w, [k]: v })), setMin: (k, v) => setMins(m => ({ ...m, [k]: v })), pin, reset: () => setMins({}) }
}

export function StepsTable({ plan, edit, done = [] }) {
  const { depts } = useMkt(), work = useWork(), { data } = plan, t0 = now()
  if (!data) return <div className="kh-mu">{plan.err || 'Đang xếp các bước…'}</div>
  const changed = data.steps.some(s => s.minutes !== s.base), late = data.late
  return <><div className="kh-fx"><span className="kh-mu kh-sm">{!done.length && `Bắt đầu ${dg(data.start)}, `}đăng {dg(data.end)}</span>{edit && changed && <span className="kh-r"><Btn s onClick={plan.reset}>{done.length || data.task ? 'Bỏ sửa thời gian' : 'Về mặc định'}</Btn></span>}</div>
    <div className="tv-s hd"><span>Bước</span><span>Thời gian làm</span><span>Phải xong trước</span><span>Người làm</span></div>
    {done.map(s => <div key={s.id} className="tv-s kh-mu"><span>✓ {s.name}</span><span>Đã xong</span><span /><span>{s.assignee_name}</span></div>)}
    {data.steps.map((s, i) => { const id = (s.key in plan.who ? plan.who[s.key] : s.assignee) ?? '', bad = new Date(s.end) < new Date(t0); return <div key={s.key} className="tv-w"><div className="tv-s">
      <span>{s.name} {s.src && <Tag plain tone="vi">cần tư liệu gốc</Tag>}</span>
      {edit ? <Dur label={s.name} value={plan.mins[s.key] ?? s.minutes} changed={s.minutes !== s.base} onChange={v => plan.setMin(s.key, v)} /> : <span>{dur(s.minutes, work.day)}</span>}
      {edit ? <EndInput label={s.name} value={s.end} late={bad} disabled={i === data.steps.length - 1} title={i === data.steps.length - 1 ? 'Bước cuối theo ngày, giờ đăng' : undefined} onChange={(v, undo) => plan.pin(s.key, v, undo)} /> : <span className={bad ? 'kh-bad' : ''}>{dg(s.end)}</span>}
      {edit ? <select className="kh-in" aria-label={`Người làm ${s.name}`} value={id} onChange={e => plan.setWho(s.key, e.target.value ? +e.target.value : null)}><PeopleOptions dept={s.dept} /></select> : <span>{s.assignee_name || depts[s.dept]?.name}</span>}</div>
      {s.clash && <div className="tv-k"><span><b>{s.assignee_name} kín việc:</b> {s.clash.items.map(x => `${x.title}, tới ${dg(x.end)}`).join('; ')}{s.clash.more > 0 && ` và ${s.clash.more} việc khác`}. Trùng {dur(s.clash.minutes, work.day)} trên {dur(s.minutes, work.day)} cần làm.</span>{edit && (s.clash.free ? <Btn s onClick={() => plan.setWho(s.key, s.clash.free.id)}>Đổi sang {s.clash.free.name}</Btn> : <span className="kh-sm">Cùng bộ phận không ai rảnh.</span>)}</div>}
    </div> })}
    {late && <div className="kh-note wa">{done.length ? 'Có bước đã quá hạn.' : `Không đủ thời gian: phải bắt đầu từ ${dg(data.start)}, đã qua.`} Bớt giờ ở vài bước hoặc lùi giờ đăng.</div>}
    <div className="kh-mu kh-sm">Chỉ tính giờ làm việc: {work.text}. 1 ngày là {dur(work.day, 1e9)}. {edit && 'Đổi ở đây chỉ áp dụng cho việc này.'}</div></>
}
export const clashNames = d => [...new Set((d?.steps ?? []).filter(s => s.clash).map(s => s.assignee_name))].join(', ')

export function AssignModal({ task, onClose }) {
  const { run } = useMkt(), [f, setF] = useState({ due: task.due, time: task.time || '' }), plan = usePlan({ task: task.id, ...f }), { data } = plan
  const moved = f.due !== task.due || f.time !== (task.time || ''), left = task.steps.filter((_, i) => i >= task.current)
  const dirty = moved || left.some(s => (s.key in plan.who && plan.who[s.key] !== s.assignee) || (s.key in plan.mins && plan.mins[s.key] !== s.minutes))
  return <Modal title={`Giao người, đổi hạn: ${task.title}`} width={760} ready={!!(f.due && data && !plan.busy && dirty)} onClose={onClose} onSubmit={() => run(task, 'plan', { ...f, steps: data.steps.map(s => ({ key: s.key, minutes: s.minutes, person: s.assignee })) }, 'Đã lưu, báo người có thay đổi')}>
    <div className="kh-g2"><Field label="Ngày đăng" need><input type="date" className="kh-in" min={task.due < today() ? undefined : today()} value={f.due} onChange={e => setF({ ...f, due: e.target.value })} /></Field><Field label="Giờ đăng"><input type="time" className="kh-in" value={f.time} onChange={e => setF({ ...f, time: e.target.value })} /></Field></div>
    <div className="tv-x"><StepsTable plan={plan} edit done={task.steps.slice(0, task.current)} /></div>
    {plan.err && data && <div className="kh-err">{plan.err}</div>}
  </Modal>
}

/** Bước đang làm bị trễ: Lead chọn giữ giờ đăng và rút giờ các bước sau, hoặc lùi ngày đăng. Phần mềm không tự đổi hạn. */
export function Rescue({ t, act }) {
  const { day } = useWork(), [need, setNeed] = useState(120), [d, setD] = useState(null), [busy, setBusy] = useState(false), cur = t.steps[t.current]
  useEffect(() => { let on = true; const k = setTimeout(() => getRescue(t.id, Math.max(1, need)).then(r => on && setD(r.data)).catch(() => on && setD(null)), 250); return () => { on = false; clearTimeout(k) } }, [t, need])
  const go = async (how, msg) => { setBusy(true); await act('rescue', { need: Math.max(1, need), how }, msg); setBusy(false) }
  const hours = m => dur(m, 1e9)
  return <section className="kh-card tv-l"><div><b>{t.late ? `${cur.name} đang trễ${t.late > 1 ? ` ${dur(t.late, day)}` : ''}` : `${cur.name} không còn đủ giờ cho các bước sau`}</b><div className="kh-mu">Chọn một cách. Phần mềm không tự đổi hạn.</div></div>
    <div className="kh-fx">{cur.assignee_name || 'Bước này'} cần thêm <Dur label="cần thêm" value={need} onChange={setNeed} /> để xong{d && `, tức ${dg(d.done)}`}</div>
    {d && <div className="kh-g2 w"><div className="tv-x"><b>Giữ giờ đăng {dg(t.steps.at(-1).end)}</b>{d.ok ? <>{d.rate >= 1 ? <div>Các bước sau vẫn đủ giờ.</div> : <><div>Các bước sau cần {hours(d.want)}, chỉ còn {hours(d.have)}, nên rút lại:</div><div>{d.steps.map(s => <div key={s.name}>{s.name}: {hours(s.from)} còn {hours(s.to)}</div>)}</div></>}{d.rate < .5 && <div className="kh-bad">Rút hơn một nửa, dễ làm ẩu.</div>}<div><Btn p disabled={busy} onClick={() => go('keep', 'Đã xếp lại hạn, báo người làm')}>{d.rate >= 1 ? 'Xếp lại hạn' : 'Rút giờ các bước sau'}</Btn></div></> : <div className="kh-bad">Không còn đủ giờ cho các bước sau.</div>}</div>
      <div className="tv-x"><b>Lùi ngày đăng</b>{d.moved ? <><div>Đăng {dm(d.due)}{t.time && ` lúc ${t.time}`}. Các bước sau giữ đủ giờ.</div><div><Btn p={!d.ok || d.rate < .5} disabled={busy} onClick={() => go('move', `Đã lùi ngày đăng tới ${dm(d.due)}, báo người làm`)}>Lùi tới {dm(d.due)}</Btn></div></> : <div>Chưa cần lùi, giờ đăng cũ vẫn kịp.</div>}</div></div>}
  </section>
}
