import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { actTask, getTeam } from '../../../api/marketing2'
import { useCan, useCatalog, useSetting } from '../../../store/configStore'
import { Avatar, Btn, Tag, dm, showErr } from '../../../components/khung'
import { BackModal, PublishModal } from './dialogs'
import { dg, dur, useWork } from './gio'

export const ACCEPT = '.jpg,.jpeg,.png,.webp,.gif,.heic,.mp4,.mov,.webm,.mp3,.wav,.pdf,.doc,.docx,.xls,.xlsx,.ppt,.pptx,.txt,.srt,.psd,.ai,.zip'
export const today = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}` }
export const addDays = (s, n) => { const [y, m, d] = s.split('-').map(Number), x = new Date(y, m - 1, d + n); return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}-${String(x.getDate()).padStart(2, '0')}` }
export const dmt = v => { const d = new Date(v), p = n => String(n).padStart(2, '0'); return `${p(d.getDate())}/${p(d.getMonth() + 1)} ${p(d.getHours())}:${p(d.getMinutes())}` }

export const curStep = t => (t.status === 'cho' || t.status === 'lam' ? t.steps[t.current] : null)
export const isOpen = t => t.status === 'cho' || t.status === 'lam'
/** Năm cột chung của mọi loại việc. */
export const GROUPS = [['cho', 'Chờ đề bài', ''], ['lam', 'Đang làm', 'bl'], ['duyet', 'Chờ duyệt', 'wa'], ['dang', 'Đã duyệt, chờ đăng', 'ok'], ['xong', 'Đã đăng', 'vi']]
export const groupOf = t => (t.status === 'lam' ? curStep(t).kind : t.status)
export const nextLabel = t => (t.status === 'cho' ? 'Bắt đầu' : { lam: 'Xong bước', duyet: 'Duyệt', dang: 'Đăng' }[curStep(t).kind])

const Ctx = createContext(null)
export const useMkt = () => useContext(Ctx)

/** Dữ liệu và thao tác dùng chung cho mọi màn việc của Marketing. */
export function MktProvider({ children }) {
  const [team, setTeam] = useState({ depts: [], mine: [], programs: [], counts: {} })
  const [stamp, setStamp] = useState(0)              // tăng mỗi khi có thay đổi, các danh sách tự tải lại
  const [params, setParams] = useSearchParams(), open = Number(params.get('viec')) || null      // việc đang mở nằm trên địa chỉ trang
  const [ask, setAsk] = useState(null)               // {type: 'back' | 'pub', task}
  const can = useCan()
  const types = useCatalog('mkt_type'), channels = useCatalog('mkt_channel'), briefs = useCatalog('mkt_brief')
  const refresh = useCallback(() => setStamp(n => n + 1), [])
  useEffect(() => { getTeam().then(r => setTeam(r.data)).catch(() => {}) }, [stamp])
  const show = useCallback(id => {
    const p = new URLSearchParams(window.location.search)
    if (id) p.set('viec', id); else p.delete('viec')
    setParams(p, { replace: true })
  }, [setParams])

  const depName = useRef({})
  useEffect(() => { depName.current = Object.fromEntries(team.depts.map(d => [d.code, d.name])) }, [team])

  const run = useCallback(async (t, action, data, msg) => { const r = await actTask(t.id, action, data); refresh(); if (msg) toast.success(typeof msg === 'function' ? msg(r.data) : msg); return r.data }, [refresh])
  /** Chuyển bước hiện tại. Bước Đăng mở hộp nhập link. */
  const next = useCallback(async t => {
    const s = curStep(t)
    if (t.status === 'lam' && s.kind === 'dang') { setAsk({ type: 'pub', task: t }); return }
    try {
      await run(t, 'next', { step: s.id }, d => { const n = curStep(d); return n ? `${t.status === 'cho' ? 'Đã bắt đầu' : `Đã chuyển sang "${n.name}"`}, báo ${n.assignee_name || depName.current[n.dept] || 'bộ phận'}` : 'Đã xong việc' })
    } catch (e) { showErr(e); refresh() }
  }, [run, refresh])
  const back = useCallback((t, to) => setAsk({ type: 'back', task: t, to }), [])

  const value = useMemo(() => {
    const by = l => Object.fromEntries(l.map(i => [i.code, i]))
    const depts = by(team.depts)
    return {
      team, depts, types, channels, briefs, typeOf: by(types), channelOf: by(channels), can, manage: can('mkt.manage'), stamp, refresh, run, next, back, show, openId: open,
      people: [...new Map(team.depts.flatMap(d => d.people).map(p => [p.id, p])).values()].sort((a, b) => a.name.localeCompare(b.name, 'vi')),
    }
  }, [team, types, channels, briefs, can, stamp, refresh, run, next, back, show, open])

  return <Ctx.Provider value={value}>{children}
    {ask?.type === 'back' && <BackModal task={ask.task} to={ask.to} onClose={() => setAsk(null)} />}
    {ask?.type === 'pub' && <PublishModal task={ask.task} onClose={() => setAsk(null)} />}
  </Ctx.Provider>
}

/* ---- mảnh hiển thị ---- */
export const Channels = ({ codes }) => { const { channelOf } = useMkt(); return codes.map(c => <Tag key={c} color={channelOf[c]?.color ?? '#475569'}>{channelOf[c]?.name ?? c}</Tag>) }
export function Clock({ t }) {
  const { day } = useWork(), soon = useSetting('mkt.remind', 2) * 60
  if (t.status === 'xong') return <Tag tone="ok">Đăng {dm(t.due)}</Tag>
  if (t.status === 'huy') return <Tag tone="rd">Đã huỷ</Tag>
  if (t.late) return <Tag tone="rd" title={`Hạn ${dg(curStep(t).end)}`}>{t.late > 1 ? `Trễ ${dur(t.late, day)}` : 'Quá hạn'}</Tag>
  return <Tag plain tone={t.left <= soon ? 'wa' : ''} title={`Hạn ${dg(curStep(t).end)}`}>Còn {dur(t.left, day)}</Tag>
}
export const Urgent = ({ t }) => t.urgent && isOpen(t) && <Tag tone="rd">Gấp</Tag>
export const StepTag = ({ t }) => { const { depts } = useMkt(), s = curStep(t); return t.status === 'xong' ? <Tag tone="ok">Đã đăng</Tag> : t.status === 'huy' ? <Tag tone="rd">Đã huỷ</Tag> : t.status === 'cho' ? <Tag plain>Chờ đề bài</Tag> : <Tag color={depts[s.dept]?.color ?? '#475569'}>{s.name}</Tag> }
/** Ô chọn chương trình: chỉ chương trình đang dùng, cộng cái đang gắn. */
export const ProgramOptions = ({ value }) => { const { team } = useMkt(); return <><option value="">Không thuộc chương trình</option>{team.programs.filter(p => p.is_active || p.id === value).map(p => <option key={p.id} value={p.id}>{p.name}{!p.is_active && ' (đã ngưng)'}</option>)}</> }
export const Person = ({ name }) => (name ? <span style={{ display: 'inline-flex', gap: 7, alignItems: 'center', whiteSpace: 'nowrap' }}><Avatar name={name} />{name}</span> : <span className="kh-bad">Chưa giao</span>)
export function NextBtn({ t, s = true, p }) {
  const { next } = useMkt(), [busy, setBusy] = useState(false)
  if (!t.can_act) return null
  return <Btn s={s} p={p} disabled={busy} onClick={async e => { e.stopPropagation(); setBusy(true); await next(t); setBusy(false) }}>{nextLabel(t)}</Btn>
}
export const taskMenu = (t, m, open) => [
  ['Xem chi tiết', () => m.show(t.id)],
  t.can_info && ['Sửa', () => open({ type: 'edit', task: t })],
  t.can_act && [t.status === 'cho' ? 'Bắt đầu làm' : 'Chuyển bước tiếp theo', () => m.next(t)],
  t.can_act && t.status === 'lam' && t.steps.some((s, i) => i < t.current && s.kind === 'lam') && ['Trả lại bước trước', () => m.back(t)],
  m.manage && isOpen(t) && ['Giao người, đổi hạn', () => open({ type: 'assign', task: t })],
  m.manage && isOpen(t) && ['Huỷ việc', () => open({ type: 'cancel', task: t })],
  m.manage && !isOpen(t) && [t.status === 'huy' ? 'Khôi phục' : 'Mở lại', () => open({ type: 'reopen', task: t })],
]
