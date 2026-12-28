import { useCallback, useEffect, useState } from 'react'
import { IconPaperclip } from '@tabler/icons-react'
import { getTask, updateTask } from '../../../api/marketing2'
import { catalogOptions, useCatalog, useSetting } from '../../../store/configStore'
import { Btn, Card, Check, Drawer, Field, Loading, Modal, Tag, dm, errText, showErr } from '../../../components/khung'
import toast from 'react-hot-toast'
import { AssignModal, ReasonModal } from './dialogs'
import { Channels, Clock, NextBtn, Person, StepTag, dmt, isOpen, useMkt } from './shared'

const ACCEPT = '.jpg,.jpeg,.png,.webp,.gif,.heic,.mp4,.mov,.webm,.mp3,.wav,.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.srt,.psd,.ai,.zip'

export default function TaskDrawer({ id, onClose }) {
  const m = useMkt(), { stamp } = m
  const [t, setT] = useState(null), [err, setErr] = useState(''), [ask, setAsk] = useState(null)
  const load = useCallback(() => { setErr(''); return getTask(id).then(r => setT(r.data)).catch(e => setErr(e.response?.status === 404 ? 'Việc này không còn hoặc bạn không được xem.' : errText(e, 'Không tải được việc này.'))) }, [id])
  useEffect(() => { load() }, [load, stamp])
  const act = (action, data, msg) => m.run(t, action, data, msg).then(d => { setT(d); return true }).catch(e => { showErr(e); load() })
  if (!t || t.id !== id) return <Drawer label="Chi tiết việc" onClose={onClose} head={<h2 style={{ flex: 1 }}>Chi tiết việc</h2>}>{err ? <div className="kh-emp"><b>{err}</b><Btn onClick={load}>Tải lại</Btn></div> : <Loading />}</Drawer>
  const canBack = t.can_act && t.status === 'lam' && t.steps.some((s, i) => i < t.current && s.kind === 'lam')
  return (
    <Drawer label={`Chi tiết ${t.title}`} onClose={onClose} head={<>
      <h2>{t.title}</h2><Tag plain>{t.code}</Tag><StepTag t={t} /><span className="kh-r kh-fx">
        {canBack && <Btn d onClick={() => m.back(t)}>Trả lại</Btn>}
        {m.manage && isOpen(t) && <Btn onClick={() => setAsk({ type: 'assign', task: t })}>Giao người, đổi hạn</Btn>}
        {m.manage && !isOpen(t) && <Btn onClick={() => setAsk({ type: 'reopen', task: t })}>{t.status === 'huy' ? 'Khôi phục' : 'Mở lại'}</Btn>}
        <NextBtn t={t} s={false} p /></span></>}>
      {t.status === 'huy' && <div className="kh-note wa" style={{ marginBottom: 9 }}>Đã huỷ: {t.cancel_reason}</div>}
      <div className="kh-two">
        <div className="kh-stk"><Brief t={t} act={act} onSaved={setT} onEdit={() => setAsk({ type: 'edit', task: t })} /><Versions t={t} act={act} /><Fixes t={t} act={act} /><Comments t={t} act={act} /></div>
        <div className="kh-stk"><Steps t={t} /><Links t={t} /><Card title="Lịch sử">{t.log.map(l => <div key={l.id} className="kh-row" style={{ alignItems: 'flex-start' }}><span className="kh-mu kh-sm" style={{ width: 82 }}>{dmt(l.at)}</span><span className="g" style={{ minWidth: 0 }}>{l.text}{l.reason && <div className="kh-mu kh-sm">{l.reason}</div>}<div className="kh-mu kh-sm">{l.by}</div></span></div>)}</Card></div>
      </div>
      {ask?.type === 'assign' && <AssignModal task={ask.task} onClose={() => setAsk(null)} />}
      {ask?.type === 'reopen' && <ReasonModal ask={ask} onClose={() => setAsk(null)} />}
      {ask?.type === 'edit' && <EditInfo t={ask.task} onSaved={d => { setT(d); m.refresh() }} onClose={() => setAsk(null)} />}
    </Drawer>
  )
}

function Brief({ t, act, onSaved, onEdit }) {
  const { briefs, typeOf } = useMkt(), min = useSetting('mkt.brief_min', 4), pillars = useCatalog('mkt_pillar'), stages = useCatalog('mkt_stage')
  const live = briefs.filter(b => b.is_active || t.brief[b.code]), total = briefs.filter(b => b.is_active).length
  const [d, setD] = useState({}), [busy, setBusy] = useState(false)
  const dirty = Object.keys(d).some(k => d[k] !== (t.brief[k] ?? '')), name = (l, c) => l.find(i => i.code === c)?.name ?? '—'
  const save = async () => { setBusy(true); try { const r = await updateTask(t.id, { brief: d }); setD({}); onSaved(r.data); toast.success('Đã lưu đề bài') } catch (e) { showErr(e) } finally { setBusy(false) } }
  const info = [['Loại việc', typeOf[t.type]?.name ?? t.type], ['Kênh', <span key="k" className="kh-fx" style={{ gap: 4 }}><Channels codes={t.channels} /></span>], ['Ngày đăng', `${dm(t.due)}${t.time && `, ${t.time}`}`], ['Trụ cột', name(pillars, t.pillar)], ['Giai đoạn khách', name(stages, t.stage)], ['Người tạo', t.created_by_name || '—'], t.request && ['Yêu cầu', `${t.request.code}, ${t.request.by}`]].filter(Boolean)
  return <Card title="Đề bài" extra={<><Tag tone={t.brief_have >= Math.min(min, total) ? 'ok' : 'wa'}>{t.brief_have}/{total} mục</Tag>{(t.can_edit && isOpen(t)) && <Btn s className="kh-r" onClick={onEdit}>Sửa thông tin</Btn>}</>}>
    <div className="kh-bd kh-stk">
      {live.map(b => t.can_edit ? <Field key={b.code} label={b.name}><textarea rows={2} maxLength={1000} className="kh-in" value={d[b.code] ?? t.brief[b.code] ?? ''} onChange={e => setD({ ...d, [b.code]: e.target.value })} /></Field>
        : <div key={b.code}><b>{b.name}</b><div style={{ whiteSpace: 'pre-wrap' }}>{t.brief[b.code] || <span className="kh-mu">Chưa có</span>}</div></div>)}
      {dirty && <div className="kh-fx"><Btn p s disabled={busy} onClick={save}>Lưu đề bài</Btn><Btn s onClick={() => setD({})}>Bỏ</Btn></div>}
      <div style={{ display: 'grid', gridTemplateColumns: '120px 1fr', gap: '7px 12px', borderTop: '1px solid var(--ln2)', paddingTop: 10 }}>{info.map(([l, v]) => [<span key={l} className="kh-mu">{l}</span>, <span key={l + 1}>{v}</span>])}</div>
      {t.has_customer && <Check checked={t.consent} disabled={!t.can_edit} onChange={ok => act('consent', { ok }, ok ? 'Đã xác nhận' : 'Đã bỏ xác nhận')}>Khách đã ký đồng ý cho dùng ảnh</Check>}
    </div></Card>
}

function EditInfo({ t, onSaved, onClose }) {
  const { types, channels } = useMkt(), pillars = useCatalog('mkt_pillar'), stages = useCatalog('mkt_stage')
  const [f, setF] = useState({ title: t.title, type: t.type, channels: t.channels, time: t.time, pillar: t.pillar, stage: t.stage, medical: t.medical, has_customer: t.has_customer }), set = v => setF({ ...f, ...v })
  const sel = (k, list) => <select className="kh-in" value={f[k]} onChange={e => set({ [k]: e.target.value })}><option value="">Chưa chọn</option>{catalogOptions(list, t[k]).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
  return <Modal title="Sửa thông tin" ready={!!(f.title.trim() && f.channels.length)} onClose={onClose} onSubmit={async () => { const body = Object.fromEntries(Object.entries({ ...f, title: f.title.trim() }).filter(([k, v]) => JSON.stringify(v) !== JSON.stringify(t[k]))); if ('time' in body) body.time = body.time || null; if (Object.keys(body).length) { onSaved((await updateTask(t.id, body)).data); toast.success('Đã lưu') } }}>
    <Field label="Tên việc" need><input autoFocus className="kh-in" maxLength={200} value={f.title} onChange={e => set({ title: e.target.value })} /></Field>
    <div className="kh-f"><span>Kênh đăng<em> *</em></span><div className="kh-fx">{channels.filter(c => c.is_active || t.channels.includes(c.code)).map(c => { const on = f.channels.includes(c.code); return <button type="button" key={c.code} aria-pressed={on} className={`kh-btn s${on ? ' p' : ''}`} onClick={() => set({ channels: on ? f.channels.filter(x => x !== c.code) : [...f.channels, c.code] })}>{c.name}</button> })}</div></div>
    <div className="kh-g2"><Field label="Giờ đăng"><input type="time" className="kh-in" value={f.time} onChange={e => set({ time: e.target.value })} /></Field><Field label="Trụ cột nội dung">{sel('pillar', pillars)}</Field><Field label="Giai đoạn khách">{sel('stage', stages)}</Field>
      <Field label="Loại việc"><select className="kh-in" disabled={!t.can_rebuild} value={f.type} onChange={e => set({ type: e.target.value })}>{catalogOptions(types, t.type).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></Field></div>
    <Check disabled={!t.can_rebuild} checked={f.medical} onChange={v => set({ medical: v })}>Có nội dung chuyên môn, cần bác sĩ duyệt</Check>
    <Check disabled={!t.can_rebuild} checked={f.has_customer} onChange={v => set({ has_customer: v })}>Có ảnh hoặc video của khách</Check>
    <div className="kh-mu kh-sm">{t.can_rebuild ? 'Đổi loại việc hoặc hai mục trên thì các bước được xếp lại.' : 'Loại việc và hai mục trên chỉ đổi được khi việc còn ở bước đầu.'}</div>
  </Modal>
}

function Steps({ t }) {
  return <Card title="Các bước">{t.steps.map((s, i) => { const on = isOpen(t) && i === t.current; return <div key={s.id} className="kh-row" style={{ background: on ? 'var(--c1s)' : undefined }}>
    <span className="kh-av" style={s.done_at ? { background: 'var(--okb)', color: 'var(--ok)' } : on ? { background: 'var(--c1)', color: '#fff' } : { background: 'var(--grb)', color: 'var(--mu)' }}>{s.done_at ? '✓' : i + 1}</span>
    <span className="g" style={{ minWidth: 120 }}><b>{s.name}</b><div className="kh-mu kh-sm">{s.done_at ? `Xong ${dmt(s.done_at)}` : `Hạn ${dm(s.due)}`}</div></span><Person name={s.assignee_name} />{on && <Clock t={t} />}</div> })}</Card>
}

function Links({ t }) {
  const { channelOf } = useMkt(), list = Object.entries(t.links)
  if (!list.length) return null
  return <Card title="Bài đã đăng">{list.map(([c, u]) => <div key={c} className="kh-row"><Tag color={channelOf[c]?.color}>{channelOf[c]?.name ?? c}</Tag><a className="kh-lnk" style={{ minWidth: 0, overflowWrap: 'anywhere', color: 'var(--c1)' }} href={u} target="_blank" rel="noreferrer">{u}</a></div>)}
    {t.checks.length > 0 && <div className="kh-bd kh-mu kh-sm">Đã xác nhận: {t.checks.join('; ')}.</div>}</Card>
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
