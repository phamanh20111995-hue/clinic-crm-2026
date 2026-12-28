import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconChevronLeft, IconChevronRight } from '@tabler/icons-react'
import { deleteDecision, deleteLesson, getMeeting, saveDecision, saveLesson } from '../../../api/marketing2'
import { Body, Btn, Card, Check, Failed, Field, Loading, Menu, Modal, Tag, dm, showErr, useUrlState } from '../../../components/khung'
import { nf, vnd } from '../ads'
import { Table } from '../quangcao/theodoi'
import '../quangcao/theodoi.css'
import { PeopleOptions } from '../viec/dialogs'
import { ProgramOptions, addDays, today, useMkt } from '../viec/shared'

/** Một việc chốt ở họp tuần. Người làm hoặc Lead tích xong. */
export function Decision({ x, onDone, onEdit, onDelete }) {
  const [busy, setBusy] = useState(false)
  const tick = async done => { setBusy(true); try { await saveDecision(x.id, { done }); toast.success(done ? 'Đã xong' : 'Đã mở lại'); await onDone() } catch (e) { showErr(e) } finally { setBusy(false) } }
  return <div className="kh-row"><span className="td-g"><Check checked={x.done} disabled={busy || !x.can_done} onChange={tick}><span style={{ textDecoration: x.done ? 'line-through' : undefined }}>{x.text}</span><br /><span className="kh-mu kh-sm">{x.user_name}, trước {dm(x.due)}</span></Check></span>{x.late && <Tag tone="rd">Quá hạn</Tag>}{onEdit && x.can_edit && <Menu label={`Thao tác ${x.text}`} items={[['Sửa', () => onEdit(x)], ['Xoá', () => onDelete(x)]]} />}</div>
}

function Change({ a, b, good }) {
  if (!b || a == null) return <span className="kh-mu">—</span>
  const p = Math.round((a / b - 1) * 100)
  return <span className={!good || !p ? 'kh-mu' : (p > 0) === (good > 0) ? 'kh-good td-b' : 'kh-bad td-b'}>{p > 0 ? '+' : p < 0 ? '−' : ''}{Math.abs(p)}%</span>
}

export default function HopTuan({ go }) {
  const m = useMkt(), [f, set] = useUrlState({ tuan: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [all, setAll] = useState(false)
  const blank = { text: '', user: '', due: addDays(today(), 3) }, [n, setN] = useState(blank), [busy, setBusy] = useState(false)
  const load = useCallback(() => getMeeting(f.tuan).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [f.tuan])
  useEffect(() => { load() }, [load, m.stamp])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const add = async () => { setBusy(true); try { await saveDecision(null, { ...n, user: +n.user }); toast.success('Đã thêm, báo người làm'); setN(blank); await load() } catch (e) { showErr(e) } finally { setBusy(false) } }
  const X = [['Chi phí', 'cost', vnd, 0], ['Tin nhắn', 'msg', nf, 1], ['SĐT mới', 'leads', nf, 1], ['Đặt lịch', 'booked', nf, 1], ['Chi phí / SĐT', 'cpl', vnd, -1]], shown = all ? d.lessons : d.lessons.slice(0, 6)
  const nothing = !d.programs.length && !d.ads.length && !d.late
  return <Body>
    <div className="kh-fx"><Btn s aria-label="7 ngày trước đó" onClick={() => set({ tuan: d.prev_end })}><IconChevronLeft size={16} /></Btn><b>{dm(d.start)} đến {dm(d.end)}</b><Btn s aria-label="7 ngày sau đó" disabled={d.latest} onClick={() => set({ tuan: addDays(d.end, 7) >= addDays(today(), -1) ? '' : addDays(d.end, 7) })}><IconChevronRight size={16} /></Btn>{f.tuan ? <Btn s onClick={() => set({ tuan: '' })}>Mới nhất</Btn> : <span className="kh-mu kh-sm">7 ngày gần nhất, tới hết hôm qua</span>}</div>
    <div className="kh-two">
      <div className="kh-stk">
        <Card title="1. Số trong tuần" extra={<span className="kh-mu kh-sm">So với {dm(d.prev_start)} đến {dm(d.prev_end)}</span>}><Table cols={[['Chỉ số'], ['Tuần này', 1], ['Tuần trước', 1], ['Thay đổi', 1]]}>{X.map(([l, k, fmt, good]) => <tr key={k}><td><b>{l}</b></td><td className="n">{d.now[k] == null ? '—' : fmt(d.now[k])}</td><td className="n">{d.prev[k] == null ? '—' : fmt(d.prev[k])}</td><td className="n"><Change a={d.now[k]} b={d.prev[k]} good={good} /></td></tr>)}</Table><div className="kh-pag kh-mu kh-sm">Khách từ quảng cáo, khớp với màn Quảng cáo.</div></Card>
        <Card title="2. Cần quyết" extra={<span className="kh-mu kh-sm">Tính tới hôm nay</span>}>
          {d.programs.map(p => <div key={p.name} className="kh-row"><Tag tone="rd">Chương trình</Tag><span className="td-g"><button type="button" className="kh-lnk" onClick={() => go({ tab: 'cd', ct: String(p.program) })}>{p.name}</button>: {p.text}</span></div>)}
          {d.ads.map(a => <div key={a.id} className="kh-row"><Tag tone={a.verdict[1]}>{a.verdict[0]}</Tag><span className="td-g"><button type="button" className="kh-lnk" onClick={() => go({ tab: 'mau' })}>{a.angle}</button>: {a.verdict[2][0].toLowerCase() + a.verdict[2].slice(1)}</span></div>)}
          {d.late && <div className="kh-row"><Tag tone="rd">Trễ</Tag><span className="td-g">{d.late.n} việc trễ, nhiều nhất ở bước {d.late.step}</span><Btn s onClick={() => go({ tab: 'viec', tre: '1' })}>Xem</Btn></div>}
          {nothing && <div className="kh-bd kh-mu">Không có gì đang báo đỏ.</div>}</Card>
      </div>
      <div className="kh-stk">
        <Card title="3. Quyết định">{d.decisions.map(x => <Decision key={x.id} x={x} onDone={load} onEdit={x => setAsk({ t: 'qd', x })} onDelete={x => setAsk({ t: 'xqd', x })} />)}{!d.decisions.length && <div className="kh-bd kh-mu">Chưa có việc nào chờ làm.</div>}
          {d.can_edit && <form className="kh-bd kh-fx" style={{ borderTop: '1px solid var(--ln2)' }} onSubmit={e => { e.preventDefault(); add() }}><input className="kh-in" style={{ flex: '1 1 180px', width: 'auto' }} maxLength={300} placeholder="Việc cần làm" aria-label="Việc cần làm" value={n.text} onChange={e => setN({ ...n, text: e.target.value })} /><select className="kh-in w0" aria-label="Người làm" value={n.user} onChange={e => setN({ ...n, user: e.target.value })}><PeopleOptions /></select><input type="date" className="kh-in w0" aria-label="Hạn làm" min={today()} value={n.due} onChange={e => setN({ ...n, due: e.target.value })} /><button className="kh-btn p" disabled={busy || !n.text.trim() || !n.user || !n.due}>Thêm</button></form>}</Card>
        <Card title="4. Bài học" extra={d.can_edit && <span className="kh-r"><Btn s onClick={() => setAsk({ t: 'bh' })}>Ghi bài học</Btn></span>}>{shown.map(x => <div key={x.id} className="kh-row"><span className="td-g" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{x.text}<br /><span className="kh-mu kh-sm">{[x.source, x.by, dm(x.at)].filter(Boolean).join(', ')}</span></span>{d.can_edit && <Menu label={`Thao tác bài học ${x.id}`} items={[['Sửa', () => setAsk({ t: 'bh', x })], ['Xoá', () => setAsk({ t: 'xbh', x })]]} />}</div>)}{!d.lessons.length && <div className="kh-bd kh-mu">Chưa có bài học nào. Ngưng một chương trình thì phần mềm hỏi bài học và lưu vào đây.</div>}
          {d.lessons.length > shown.length && <div className="kh-bd"><button type="button" className="kh-lnk" onClick={() => setAll(true)}>Xem cả {d.lessons.length} bài học</button></div>}</Card>
        <Card title="Hay bị trả lại vì" extra={<span className="kh-mu kh-sm">30 ngày qua</span>}><Table cols={[['Loại lỗi'], ['Số lần', 1]]}>{d.errors.map(e => <tr key={e.name}><td>{e.name}</td><td className="n">{e.n}</td></tr>)}{!d.errors.length && <tr><td colSpan={2} className="kh-mu">Chưa có bài nào bị trả.</td></tr>}</Table></Card>
      </div>
    </div>
    {ask?.t === 'qd' && <DecisionForm x={ask.x} onClose={() => setAsk(null)} onDone={load} />}
    {ask?.t === 'bh' && <LessonForm x={ask.x} onClose={() => setAsk(null)} onDone={load} />}
    {ask?.t[0] === 'x' && <Modal title={ask.t === 'xqd' ? 'Xoá việc này?' : 'Xoá bài học?'} danger submitText="Xoá" onClose={() => setAsk(null)} onSubmit={async () => { await (ask.t === 'xqd' ? deleteDecision : deleteLesson)(ask.x.id); toast.success('Đã xoá'); await load(); m.refresh() }}><div>{ask.x.text}</div></Modal>}
  </Body>
}

function DecisionForm({ x, onClose, onDone }) {
  const [f, setF] = useState({ text: x.text, user: x.user, due: x.due })
  return <Modal title="Sửa việc họp tuần" ready={!!(f.text.trim() && f.user && f.due)} onClose={onClose} onSubmit={async () => { await saveDecision(x.id, { ...f, user: +f.user }); toast.success('Đã lưu'); await onDone() }}>
    <Field label="Việc cần làm" need><textarea autoFocus rows={2} maxLength={300} className="kh-in" value={f.text} onChange={e => setF({ ...f, text: e.target.value })} /></Field>
    <div className="kh-g2"><Field label="Người làm" need help="Đổi người thì người mới được báo."><select className="kh-in" value={f.user} onChange={e => setF({ ...f, user: e.target.value })}><PeopleOptions /></select></Field><Field label="Trước ngày" need><input type="date" className="kh-in" value={f.due} onChange={e => setF({ ...f, due: e.target.value })} /></Field></div></Modal>
}

function LessonForm({ x, onClose, onDone }) {
  const [f, setF] = useState({ text: x?.text ?? '', program: x?.program ?? null, source: x && !x.program ? x.source : '' })
  return <Modal title={x ? 'Sửa bài học' : 'Ghi bài học'} ready={!!f.text.trim()} onClose={onClose} onSubmit={async () => { await saveLesson(x?.id, f); toast.success('Đã lưu bài học'); await onDone() }}>
    <Field label="Bài học" need><textarea autoFocus rows={3} maxLength={1000} className="kh-in" placeholder="Ví dụ: Video có bác sĩ ra khách rẻ hơn ảnh tĩnh" value={f.text} onChange={e => setF({ ...f, text: e.target.value })} /></Field>
    <div className="kh-g2"><Field label="Chương trình"><select className="kh-in" value={f.program ?? ''} onChange={e => setF({ ...f, program: e.target.value ? +e.target.value : null })}><ProgramOptions value={x?.program} /></select></Field>{!f.program && <Field label="Rút ra từ đâu"><input className="kh-in" maxLength={100} placeholder="Ví dụ: Kênh TikTok" value={f.source} onChange={e => setF({ ...f, source: e.target.value })} /></Field>}</div></Modal>
}
