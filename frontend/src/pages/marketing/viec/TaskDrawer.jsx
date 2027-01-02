import { useCallback, useEffect, useState } from 'react'
import { IconCopy, IconPaperclip } from '@tabler/icons-react'
import { getFreelancers, getTask, updateTask } from '../../../api/marketing2'
import { useCatalog, useSetting } from '../../../store/configStore'
import { Btn, Card, Check, Drawer, Field, Loading, Modal, Tag, dm, errText, showErr } from '../../../components/khung'
import toast from 'react-hot-toast'
import { ReasonModal } from './dialogs'
import { AssignModal, Rescue } from './han'
import { EditInfo } from './TaoViec'
import { dg, dur, useWork } from './gio'
import { Caption, DETAIL, Refs, Shots, Sources, packSources, shotSum, srcName, toForm } from './tulieu'
import TungKenh from './TungKenh'
import { HireActions, HireAsk } from '../doingu/CongTacVien'
import { Consent } from './khoChung'
import { ACCEPT, Channels, Clock, NextBtn, Person, StepTag, Urgent, dmt, isOpen, useMkt } from './shared'


export default function TaskDrawer({ id, onClose }) {
  const m = useMkt(), { stamp } = m
  const [t, setT] = useState(null), [err, setErr] = useState(''), [ask, setAsk] = useState(null)
  const load = useCallback(() => { setErr(''); return getTask(id).then(r => setT(r.data)).catch(e => setErr(e.response?.status === 404 ? 'Việc này không còn hoặc bạn không được xem.' : errText(e, 'Không tải được việc này.'))) }, [id])
  useEffect(() => { load() }, [load, stamp])
  const act = (action, data, msg) => m.run(t, action, data, msg).then(d => { setT(d); return true }).catch(e => { showErr(e); load() })
  const saved = d => { setT(d); m.refresh() }
  if (!t || t.id !== id) return <Drawer label="Chi tiết việc" onClose={onClose} head={<h2 style={{ flex: 1 }}>Chi tiết việc</h2>}>{err ? <div className="kh-emp"><b>{err}</b><Btn onClick={load}>Tải lại</Btn></div> : <Loading />}</Drawer>
  const canBack = t.can_act && t.status === 'lam' && t.steps.some((s, i) => i < t.current && s.kind === 'lam')
  return (
    <Drawer label={`Chi tiết ${t.title}`} onClose={onClose} head={<>
      <h2>{t.title}</h2><Tag plain>{t.code}</Tag><Urgent t={t} /><StepTag t={t} /><span className="kh-r kh-fx">
        {canBack && <Btn d onClick={() => m.back(t)}>Trả lại</Btn>}
        {m.manage && isOpen(t) && <Btn onClick={() => setAsk({ type: 'assign', task: t })}>Giao người, đổi hạn</Btn>}
        {m.manage && !isOpen(t) && <Btn onClick={() => setAsk({ type: 'reopen', task: t })}>{t.status === 'huy' ? 'Khôi phục' : 'Mở lại'}</Btn>}
        <NextBtn t={t} s={false} p /></span></>}>
      {t.status === 'huy' && <div className="kh-note wa" style={{ marginBottom: 9 }}>Đã huỷ: {t.cancel_reason}</div>}
      {t.tight && <Rescue t={t} act={act} />}
      <div className="kh-two">
        <div className="kh-stk"><Need t={t} act={act} onEdit={() => setAsk({ type: 'edit', task: t })} /><Refer t={t} onSaved={saved} /><Origin t={t} onSaved={setT} /><Detail t={t} onSaved={saved} /><Text t={t} onSaved={saved} /><Brief t={t} onSaved={saved} /><Versions t={t} act={act} /><Fixes t={t} act={act} /><Comments t={t} act={act} /></div>
        <div className="kh-stk"><Steps t={t} /><TungKenh key={t.id} t={t} /><Shoots t={t} /><Hires t={t} onDone={load} /><Card title="Lịch sử">{t.log.map(l => <div key={l.id} className="kh-row" style={{ alignItems: 'flex-start' }}><span className="kh-mu kh-sm" style={{ width: 82 }}>{dmt(l.at)}</span><span className="g" style={{ minWidth: 0 }}>{l.text}{l.reason && <div className="kh-mu kh-sm">{l.reason}</div>}<div className="kh-mu kh-sm">{l.by}</div></span></div>)}</Card></div>
      </div>
      {ask?.type === 'assign' && <AssignModal task={ask.task} onClose={() => setAsk(null)} />}
      {ask?.type === 'reopen' && <ReasonModal ask={ask} onClose={() => setAsk(null)} />}
      {ask?.type === 'edit' && <EditInfo t={ask.task} onClose={() => setAsk(null)} />}
    </Drawer>
  )
}

const Empty = ({ children }) => <div className="kh-bd kh-mu">{children}</div>
const Lines = ({ children }) => <span style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{children}</span>

/** Yêu cầu và mọi thông tin nhập lúc tạo. */
function Need({ t, act, onEdit }) {
  const { typeOf } = useMkt(), pillars = useCatalog('mkt_pillar'), stages = useCatalog('mkt_stage'), sizes = useCatalog('mkt_size'), lengths = useCatalog('mkt_length'), wants = useCatalog('mkt_want')
  const name = (l, c) => l.find(i => i.code === c)?.name ?? c, detail = typeOf[t.type]?.data.detail
  const info = [detail && ['Kích thước', t.sizes.map(c => name(sizes, c)).join(', ')], detail === 'anh' && ['Số ảnh', t.pics], detail === 'canh' && ['Thời lượng', name(lengths, t.length)], ['Muốn khách', name(wants, t.want)], ['Bắt buộc có', t.must], ['Không được có', t.avoid], t.program_avoid && ['Chương trình dặn không nói', <Lines key="a">{t.program_avoid}</Lines>],
    ['Loại việc', typeOf[t.type]?.name ?? t.type], ['Chương trình', t.program_name || 'Không thuộc chương trình'], ['Kênh', <span key="k" className="kh-fx" style={{ gap: 4 }}><Channels codes={t.channels} /></span>], ['Ngày đăng', `${dm(t.due)}${t.time && `, ${t.time}`}`], ['Trụ cột', name(pillars, t.pillar)], ['Giai đoạn khách', name(stages, t.stage)], ['Người tạo', t.created_by_name], t.request && ['Yêu cầu', `${t.request.code}, ${t.request.by}`]].filter(Boolean)
  return <Card title="Yêu cầu" extra={<>{!t.need && <Tag tone="wa">Chưa có</Tag>}{t.can_info && <Btn s className="kh-r" onClick={onEdit}>Sửa thông tin</Btn>}</>}>
    <div className="kh-bd kh-stk">{t.need ? <Lines>{t.need}</Lines> : <span className="kh-mu">Chưa có yêu cầu nên việc chưa bắt đầu được.</span>}
      <div className="tv-i" style={{ borderTop: '1px solid var(--ln2)', paddingTop: 10 }}>{info.map(([l, v]) => [<span key={l} className="kh-mu">{l}</span>, <span key={`${l}1`}>{v || '—'}</span>])}</div>
      {t.has_customer && <Check checked={t.consent} disabled={!t.can_edit} onChange={ok => act('consent', { ok }, ok ? 'Đã xác nhận' : 'Đã bỏ xác nhận')}>Khách đã ký đồng ý cho dùng ảnh</Check>}
    </div></Card>
}

/** Hộp sửa một phần của việc rồi lưu ngay. */
const patch = async (t, body, onSaved) => { const r = await updateTask(t.id, body); onSaved(r.data); toast.success('Đã lưu') }

function Refer({ t, onSaved }) {
  const [f, setF] = useState(null)
  if (!t.refs.length && !t.can_edit) return null
  return <Card title="Bài tham khảo" extra={t.can_edit && <Btn s className="kh-r" onClick={() => setF(t.refs.length ? t.refs : [{ url: '', note: '' }])}>Sửa</Btn>}>
    {t.refs.map((r, i) => <div key={i} className="kh-row"><span className="g" style={{ minWidth: 0, overflowWrap: 'anywhere' }}><a className="kh-lnk" href={r.url} target="_blank" rel="noreferrer">{r.url}</a>{r.note && <div>{r.note}</div>}</span></div>)}
    {!t.refs.length && <Empty>Chưa có bài tham khảo.</Empty>}
    {f && <Modal title="Sửa bài tham khảo" onClose={() => setF(null)} onSubmit={() => patch(t, { refs: f.filter(r => r.url.trim()) }, onSaved)}><Refs rows={f} onChange={setF} /></Modal>}</Card>
}

/** Tư liệu gốc. Bước có bật "Cần tư liệu gốc" thì chưa có là chưa chuyển sang được. */
function Origin({ t, onSaved }) {
  const { run } = useMkt(), kinds = useCatalog('mkt_asset'), [f, setF] = useState(null), kind = c => kinds.find(k => k.code === c)?.name ?? c, gate = t.steps.find((s, i) => s.src && i > t.current), made = t.assets.filter(a => !t.sources.some(s => s.asset?.id === a.id))
  if (!t.sources.length && !made.length && !t.can_edit) return null
  const start = () => { const rows = t.sources.map(s => ({ id: s.id, kind: s.kind, link: s.link, note: s.note, name: s.kind === 'link' ? '' : s.name, asset: s.asset?.id })); setF({ rows: rows.length ? rows : [{ link: '', note: '' }], drop: [] }) }
  const save = async () => {
    const { items, files } = packSources(f.rows)
    onSaved(await run(t, 'sources', toForm({ items, drop: f.drop }, files), 'Đã lưu tư liệu gốc'))
  }
  return <Card title="Tư liệu gốc" extra={<>{t.sources.length ? <Tag tone="ok">{t.sources.length} nguồn</Tag> : <Tag tone="wa">Chưa có</Tag>}{t.can_edit && <Btn s className="kh-r" onClick={start}>Sửa</Btn>}</>}>
    {t.sources.map((s, i) => <div key={s.id} className="kh-row" style={{ alignItems: 'flex-start' }}><span className="g" style={{ minWidth: 0, overflowWrap: 'anywhere' }}><a className="kh-lnk" href={s.asset ? `/marketing?tab=kho&tl=${s.asset.id}` : s.url} target="_blank" rel="noreferrer">{srcName(s, i)}</a> {s.kind !== 'link' && <Tag plain tone="vi">{s.asset ? `Kho, ${kind(s.asset.kind)}` : 'File tải lên'}</Tag>}
      {s.note && <div>{s.note}</div>}{s.asset && <div className="kh-sm"><Consent a={s.asset} />{s.asset.mail && <div className="kh-mu">Drive, {s.asset.mail}</div>}{s.asset.block && !s.asset.consent && <div className="kh-bad">{s.asset.block}</div>}</div>}<div className="kh-mu kh-sm">{[s.by, dmt(s.at)].filter(Boolean).join(', ')}</div></span>{s.kind !== 'link' && s.url && <a className="kh-btn s" href={s.url} target="_blank" rel="noreferrer">Mở file</a>}</div>)}
    {made.map(a => <div key={a.id} className="kh-row"><Tag plain>Bản đăng</Tag><a className="kh-lnk" href={`/marketing?tab=kho&tl=${a.id}`} target="_blank" rel="noreferrer">{a.name}</a></div>)}
    {!t.sources.length && <Empty>Chưa có tư liệu gốc.{gate && ` Bước ${gate.name} chỉ nhận việc khi đã có.`}</Empty>}
    {f && <Modal title="Sửa tư liệu gốc" width={660} onClose={() => setF(null)} onSubmit={save}><Sources title={t.title} due={t.due} rows={f.rows} onChange={rows => setF({ ...f, rows })} onRemove={i => setF({ rows: f.rows.filter((_, k) => k !== i), drop: f.rows[i].id ? [...f.drop, f.rows[i].id] : f.drop })} /></Modal>}</Card>
}

/** Storyboard từng cảnh hoặc nội dung từng ảnh, tuỳ loại việc. */
function Detail({ t, onSaved }) {
  const { typeOf } = useMkt(), [f, setF] = useState(null), kind = typeOf[t.type]?.data.detail || (t.shots.length ? 'anh' : ''), k = DETAIL[kind], name = id => { const i = t.sources.findIndex(s => s.id === id); return i < 0 ? '' : srcName(t.sources[i], i) }
  if (!k || (!t.shots.length && !t.can_edit)) return null
  return <Card title={k.title} extra={<>{t.shots.length ? <Tag plain tone="vi">{shotSum(t.shots, kind)}</Tag> : <Tag tone="wa">Chưa có</Tag>}{t.can_edit && <Btn s className="kh-r" onClick={() => setF(t.shots.length ? t.shots : [{ sec: null, pic: '', text: '', src: null }])}>Sửa</Btn>}</>}>
    {t.shots.map((s, i) => { const text = s.text && <div><Lines>{kind === 'canh' ? `“${s.text}”` : <b>{s.text}</b>}</Lines></div>, pic = s.pic && <div><Lines>{s.pic}</Lines></div>; return <div key={i} className="kh-row" style={{ alignItems: 'flex-start' }}><b style={{ width: 52 }}>{k.one} {i + 1}</b><span className="g" style={{ minWidth: 0 }}>{kind === 'canh' ? <>{pic}{text}</> : <>{text}{pic}</>}<div className="kh-mu kh-sm" style={{ overflowWrap: 'anywhere' }}>{kind === 'canh' && `${s.sec ?? 0} giây, `}{name(s.src) ? `dùng ${name(s.src)}` : 'chưa chọn tư liệu'}</div></span></div> })}
    {!t.shots.length && <Empty>{k.add}</Empty>}
    {f && <Modal title={`Sửa ${k.title.toLowerCase()}`} width={980} onClose={() => setF(null)} onSubmit={() => patch(t, { shots: f }, onSaved)}><Shots kind={kind} rows={f} onChange={setF} options={t.sources.map((s, i) => [s.id, srcName(s, i)])} /></Modal>}</Card>
}

function Text({ t, onSaved }) {
  const [f, setF] = useState(null)
  if (!t.caption && !t.can_edit) return null
  const copy = () => navigator.clipboard.writeText(t.caption).then(() => toast.success('Đã chép'), () => toast.error('Trình duyệt không cho chép.'))
  return <Card title="Chữ đăng kèm bài" extra={<span className="kh-r kh-fx">{t.caption && <Btn s onClick={copy}><IconCopy size={14} />Chép</Btn>}{t.can_edit && <Btn s onClick={() => setF(t.caption)}>Sửa</Btn>}</span>}>
    <div className="kh-bd">{t.caption ? <Lines>{t.caption}</Lines> : <span className="kh-mu">Chưa viết.</span>}</div>
    {f !== null && <Modal title="Sửa chữ đăng kèm bài" onClose={() => setF(null)} onSubmit={() => patch(t, { caption: f }, onSaved)}><Caption rows={9} value={f} onChange={setF} /></Modal>}</Card>
}

/** Mục đề bài thêm, chỉ hiện ở loại việc có dùng hoặc việc cũ đã điền. */
function Brief({ t, onSaved }) {
  const { briefs, typeOf } = useMkt(), min = useSetting('mkt.brief_min', 0), used = !!typeOf[t.type]?.data.brief
  const live = briefs.filter(b => (used && b.is_active) || t.brief[b.code]), [d, setD] = useState({}), [busy, setBusy] = useState(false), dirty = Object.keys(d).some(k => d[k] !== (t.brief[k] ?? ''))
  if (!live.length) return null
  const save = async () => { setBusy(true); try { await patch(t, { brief: d }, onSaved); setD({}) } catch (e) { showErr(e) } finally { setBusy(false) } }
  return <Card title="Mục đề bài" extra={used && min > 0 && <Tag tone={t.brief_have >= Math.min(min, live.length) ? 'ok' : 'wa'}>{t.brief_have}/{live.length} mục</Tag>}><div className="kh-bd kh-stk">
    {live.map(b => t.can_edit ? <Field key={b.code} label={b.name}><textarea rows={2} maxLength={1000} className="kh-in" value={d[b.code] ?? t.brief[b.code] ?? ''} onChange={e => setD({ ...d, [b.code]: e.target.value })} /></Field> : <div key={b.code}><b>{b.name}</b><div><Lines>{t.brief[b.code] || '—'}</Lines></div></div>)}
    {dirty && <div className="kh-fx"><Btn p s disabled={busy} onClick={save}>Lưu đề bài</Btn><Btn s onClick={() => setD({})}>Bỏ</Btn></div>}</div></Card>
}

function Steps({ t }) {
  const { day } = useWork()
  return <Card title="Các bước">{t.steps.map((s, i) => { const on = isOpen(t) && i === t.current; return <div key={s.id} className="kh-row" style={{ background: on ? 'var(--c1s)' : undefined }}>
    <span className="kh-av" style={s.done_at ? { background: 'var(--okb)', color: 'var(--ok)' } : on ? { background: 'var(--c1)', color: '#fff' } : { background: 'var(--grb)', color: 'var(--mu)' }}>{s.done_at ? '✓' : i + 1}</span>
    <span className="g" style={{ minWidth: 120 }}><b>{s.name}</b><div className="kh-mu kh-sm">{s.done_at ? <>Xong {dmt(s.done_at)}{s.worked !== null && <>, làm {dur(s.worked, day)}, dự kiến {dur(s.minutes, day)}{s.worked > s.minutes * 1.2 && <b className="kh-bad"> lâu hơn</b>}</>}</> : `Xong trước ${dg(s.end)}, làm ${dur(s.minutes, day)}${s.src ? ', cần tư liệu gốc' : ''}`}</div></span><Person name={s.assignee_name} />{on && <Clock t={t} />}</div> })}</Card>
}

function Shoots({ t }) {
  return t.shoots.length > 0 && <Card title="Lịch quay">{t.shoots.map(s => <div key={s.id} className="kh-row"><b>{dmt(s.start)}</b><span>{s.place}</span></div>)}</Card>
}

function Hires({ t, onDone }) {
  const { can, refresh } = useMkt(), [ask, setAsk] = useState(null), [d, setD] = useState(null), edit = can('mkt.hire')
  if (!t.hires.length && !(edit && isOpen(t))) return null
  const open = a => (a.type === 'hire' ? getFreelancers().then(r => { if (!r.data.people.some(p => p.is_active)) return toast.error('Chưa có cộng tác viên nào. Thêm ở Đội ngũ, Freelancer.'); setD(r.data); setAsk(a) }).catch(showErr) : setAsk(a))
  return <Card title="Cộng tác viên" extra={edit && isOpen(t) && <Btn s className="kh-r" onClick={() => open({ type: 'hire', task: t.id })}>Thuê ngoài</Btn>}>
    {t.hires.map(h => <div key={h.id} className="kh-row"><span className="g" style={{ minWidth: 0 }}><b>{h.name}</b>: {h.title}<div className="kh-mu kh-sm">{h.amount ? `${h.amount.toLocaleString('vi-VN')}đ, ` : ''}hạn {dm(h.due)}</div></span><Tag tone={h.tone}>{h.label}</Tag>{edit && <HireActions h={h} open={open} />}</div>)}
    {!t.hires.length && <div className="kh-bd kh-mu">Bài này không thuê ngoài.</div>}
    <HireAsk ask={ask} d={d} onClose={() => setAsk(null)} onDone={async msg => { toast.success(msg); refresh(); await onDone() }} /></Card>
}

function Versions({ t, act }) {
  const [link, setLink] = useState(''), [note, setNote] = useState(''), [file, setFile] = useState(null), [busy, setBusy] = useState(false), [on, setOn] = useState(false)
  const send = async e => { e.preventDefault(); const d = new FormData(); if (file) d.append('file', file); if (link.trim()) d.append('link', link.trim()); d.append('note', note); setBusy(true); const ok = await act('version', d, 'Đã nộp bản mới, bản cũ vẫn giữ'); setBusy(false); if (ok) { setFile(null); setLink(''); setNote(''); setOn(false) } }
  return <Card title="Phiên bản" extra={t.can_edit && !on && <Btn s className="kh-r" onClick={() => setOn(true)}>Nộp bản mới</Btn>}>
    {on && <form className="kh-bd kh-stk" onSubmit={send}><Field label="File" help="Ảnh, video, tài liệu, tối đa 50 MB. Lớn hơn thì dán link."><input type="file" accept={ACCEPT} onChange={e => setFile(e.target.files[0] ?? null)} /></Field><Field label="Hoặc link"><input className="kh-in" placeholder="https://drive.google.com/..." value={link} onChange={e => setLink(e.target.value)} /></Field><Field label="Ghi chú"><input className="kh-in" maxLength={300} value={note} onChange={e => setNote(e.target.value)} /></Field>
      <div className="kh-fx"><button className="kh-btn p s" disabled={busy || (!file && !link.trim())}>{busy ? 'Đang nộp…' : 'Nộp'}</button><Btn s onClick={() => setOn(false)}>Bỏ</Btn></div></form>}
    {t.versions.map((v, i) => <div key={v.id} className="kh-row"><Tag plain tone={i ? '' : 'vi'}>Bản {v.no}</Tag><span className="g" style={{ minWidth: 0 }}><a href={v.url} target="_blank" rel="noreferrer" className="kh-lnk" style={{ color: 'var(--c1)', overflowWrap: 'anywhere' }}><IconPaperclip size={14} style={{ display: 'inline', verticalAlign: -2 }} /> {v.name}</a>{v.note && <div>{v.note}</div>}<div className="kh-mu kh-sm">{v.by}, {dmt(v.at)}</div></span></div>)}
    {!t.versions.length && !on && <div className="kh-bd kh-mu">Chưa nộp bản nào.</div>}</Card>
}

function Fixes({ t, act }) {
  const errors = useCatalog('mkt_error')
  if (!t.fixes.length) return null
  return <Card title="Ghi chú sửa" extra={<span className="kh-mu kh-sm">{t.fixes.filter(f => f.is_done).length}/{t.fixes.length} đã xong</span>}><div className="kh-bd kh-stk">{t.fixes.map(f => <Check key={f.id} checked={f.is_done} disabled={!isOpen(t) || !t.can_edit} onChange={ok => act('fix', { fix: f.id, ok })}><span style={{ opacity: f.is_done ? .6 : 1 }}><b>{errors.find(e => e.code === f.error)?.name ?? f.error}{f.at && `, ${f.at}`}:</b> {f.text}<span className="kh-mu kh-sm"> ({f.by}, từ bước {f.from_step})</span></span></Check>)}</div></Card>
}

function Comments({ t, act }) {
  const [v, setV] = useState('')
  return <Card title="Trao đổi">{t.comments.map(c => <div key={c.id} className="kh-row" style={{ alignItems: 'flex-start' }}><span className="g" style={{ minWidth: 0 }}><b>{c.by}</b> <span className="kh-mu kh-sm">{dmt(c.at)}</span><div style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{c.text}</div></span></div>)}
    <form className="kh-bd" style={{ display: 'flex', gap: 8 }} onSubmit={e => { e.preventDefault(); if (v.trim()) { act('comment', { text: v }); setV('') } }}><input className="kh-in" maxLength={2000} placeholder="Viết cho người đang làm" aria-label="Trao đổi" value={v} onChange={e => setV(e.target.value)} /><button className="kh-btn" disabled={!v.trim()}>Gửi</button></form></Card>
}
