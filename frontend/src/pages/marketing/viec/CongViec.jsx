import { useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { getTasks, updateTask } from '../../../api/marketing2'
import { Avatar, Bar, Body, Check, DataTable, Empty, Btn, Failed, Kanban, Loading, Menu, Pick, SavedViews, Search, Seg, Tag, dm, useUrlState } from '../../../components/khung'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { ReasonModal } from './dialogs'
import { AssignModal } from './han'
import { EditInfo } from './TaoViec'
import { dg, dur, stepMinutes, useWork } from './gio'
import { Channels, Clock, GROUPS, NextBtn, Person, StepTag, Urgent, curStep, groupOf, isOpen, taskMenu, useMkt } from './shared'

const TONES = ['bl', 'wa', '', 'bl', '', 'wa', 'wa', 'ok']
const BASE = { xem: 'kb', q: '', loai: '', ct: '', kenh: '', nguoi: '', tre: '', huy: '', day: '', an: 'creator,created', xep: '' }
const plain = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()

export function TaskCard({ t, drag, full, menu }) {
  const m = useMkt(), s = curStep(t)
  return <article className={`kh-kc${t.late ? ' late' : ''}${drag?.['data-drag'] ? ' drag' : ''}`} tabIndex={0} onClick={() => m.show(t.id)} onKeyDown={e => { if (e.key === 'Enter' && e.target === e.currentTarget) m.show(t.id) }} {...drag}>
    <Menu label={`Thao tác ${t.title}`} items={taskMenu(t, m, menu)} />
    <h4>{t.title}</h4>
    <div className="kh-fx" style={{ gap: 4 }}><Urgent t={t} /><Tag plain>{m.typeOf[t.type]?.name ?? t.type}</Tag><Channels codes={t.channels} /></div>
    <div className="kh-mu kh-sm">{t.program_name || 'Không thuộc chương trình'}</div>
    {t.has_customer && !t.consent && isOpen(t) && <div><Tag tone="rd">Thiếu đồng ý dùng ảnh</Tag></div>}
    {s && <div><b>{t.status === 'cho' ? 'Chờ đề bài' : s.name}</b>{t.status === 'cho' && t.brief_missing > 0 && <span className="kh-bad">, chưa đủ yêu cầu</span>}{t.back_count > 0 && <span className="kh-bad">, bị trả {t.back_count} lần</span>}{t.open_fixes > 0 && <span className="kh-bad">, còn {t.open_fixes} ghi chú sửa</span>}</div>}
    <Bar done={t.status === 'xong' ? 1 : t.current} total={t.status === 'xong' ? 1 : t.steps.length} />
    {full && <div className="kh-sm">{t.steps.map(x => <div key={x.id} style={{ display: 'flex', gap: 6, color: x.done_at ? 'var(--ok)' : undefined }}><span style={{ flex: 1 }}>{x.done_at ? '✓ ' : ''}{x.name}</span><span className="kh-mu">{x.assignee_name || 'Chưa giao'}, {dg(x.end)}</span></div>)}</div>}
    <div className="kh-kf"><Clock t={t} /><span className="kh-fx" style={{ gap: 6 }}><span className="kh-mu kh-sm" title="Ngày đăng">{t.status !== 'xong' && dm(t.due)}</span><Avatar name={(s ?? t.steps.at(-1))?.assignee_name} /></span></div>
  </article>
}

export default function CongViec({ onNew }) {
  const m = useMkt(), { stamp, run, next, back, manage } = m, { day } = useWork()
  const [f, set, apply] = useUrlState(BASE)
  const t = useTimeRange('mkt-viec', { def: 'mo' })
  const [data, setData] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [retry, setRetry] = useState(0)
  const { from, to } = t.params
  useEffect(() => {
    let on = true
    getTasks({ from, to, cancelled: f.huy || undefined }).then(r => { if (on) { setData(r.data); setFailed(false) } }).catch(() => on && setFailed(true))
    return () => { on = false }
  }, [from, to, f.huy, stamp, retry])

  const rows = useMemo(() => {
    const w = plain(f.q).split(/\s+/).filter(Boolean)
    return (data?.results ?? []).filter(x => (!f.loai || x.type === f.loai) && (!f.ct || String(x.program ?? 0) === f.ct) && (!f.kenh || x.channels.includes(f.kenh)) && (!f.nguoi || x.steps.some(s => s.assignee === +f.nguoi)) && (!f.tre || x.late > 0) && w.every(k => plain(`${x.code} ${x.title}`).includes(k)))
  }, [data, f.q, f.loai, f.ct, f.kenh, f.nguoi, f.tre])

  const type = m.typeOf[f.loai], flow = type?.data.steps
  // Chọn một loại việc: mỗi bước là một cột. Việc cũ có bước không còn trong quy trình thì thêm cột riêng để không bị mất.
  const cols = useMemo(() => {
    const huy = f.huy ? [{ key: 'huy', label: 'Đã huỷ', tone: 'rd' }] : []
    if (!flow) return [...GROUPS.map(([key, label, tone]) => ({ key, label, tone })), ...huy]
    const known = new Set(flow.map(s => s.key)), extra = new Map()
    rows.forEach(x => { const s = curStep(x); if (s && !known.has(s.key)) extra.set(s.key, s.name) })
    return [...flow.map((s, i) => ({ key: s.key, label: s.name, tone: TONES[i % 8], sub: `${m.depts[s.dept]?.name ?? s.dept}, ${dur(stepMinutes(s, day), day)}` })), ...[...extra].map(([key, label]) => ({ key, label, sub: 'Bước của quy trình cũ' })), { key: 'xong', label: 'Đã đăng', tone: 'vi' }, ...huy]
  }, [flow, rows, f.huy, m.depts, day])
  const colOf = x => (flow && curStep(x) ? curStep(x).key : groupOf(x))

  const drop = (x, key) => {
    if (key === 'huy') return manage ? setAsk({ type: 'cancel', task: x }) : toast.error('Chỉ Lead huỷ được việc.')
    if (!x.can_act) return toast.error(`Bước "${curStep(x).name}" của ${curStep(x).assignee_name || 'bộ phận khác'}, bạn không chuyển hộ được.`)
    const nx = x.steps[x.current + 1]
    if (x.status === 'cho') return key === 'lam' || (flow && nx?.key === key) ? next(x) : toast.error('Việc chưa bắt đầu. Bổ sung đề bài rồi bấm Bắt đầu.')
    if (flow) {
      const at = key === 'xong' ? x.steps.length : x.steps.findIndex(s => s.key === key)
      if (at === x.current + 1) return next(x)
      if (at >= 0 && at < x.current) return x.steps[at].kind === 'lam' ? back(x, x.steps[at].id) : toast.error('Chỉ trả về được bước Làm.')
      return toast.error(at < 0 ? 'Việc này không có bước đó.' : `Bước tiếp theo là "${nx?.name}". Không nhảy bước được.`)
    }
    const order = GROUPS.map(g => g[0]), now = groupOf(x)
    if (order.indexOf(key) < order.indexOf(now)) return x.steps.some((s, i) => i < x.current && s.kind === 'lam') ? back(x) : toast.error('Việc đang ở bước đầu, không lùi được.')
    if ((nx?.kind ?? 'xong') === key) return next(x)
    toast.error(`Bước tiếp theo là "${nx?.name ?? 'Đã đăng'}"${nx?.assignee_name ? ` (${nx.assignee_name})` : ''}. Bấm Chuyển bước để qua từng bước.`)
  }

  const editable = { can: x => manage && isOpen(x) }
  const columns = [
    { key: 'code', label: 'Mã', render: x => <span className="kh-mu" style={{ whiteSpace: 'nowrap' }}>{x.code}</span>, sort: x => x.id },
    { key: 'title', label: 'Việc', lock: true, min: 210, render: x => <><button type="button" className="kh-lnk" onClick={() => m.show(x.id)}>{x.title}</button> <Urgent t={x} /></>, sort: x => x.title },
    { key: 'type', label: 'Loại', render: x => <span style={{ whiteSpace: 'nowrap' }}>{m.typeOf[x.type]?.name ?? x.type}</span>, sort: x => m.typeOf[x.type]?.name },
    { key: 'channels', label: 'Kênh', min: 150, render: x => <span className="kh-fx" style={{ gap: 4 }}><Channels codes={x.channels} /></span> },
    { key: 'program', label: 'Chương trình', min: 130, render: x => x.program_name || <span className="kh-mu">—</span>, sort: x => x.program_name || null, edit: { can: x => x.can_info, value: x => x.program ?? '', type: x => [['', 'Không thuộc chương trình'], ...m.team.programs.filter(p => p.is_active || p.id === x.program).map(p => [p.id, p.name])], save: async (x, v) => { await updateTask(x.id, { program: v ? +v : null }); m.refresh(); toast.success('Đã lưu') } } },
    { key: 'step', label: 'Bước hiện tại', render: x => <StepTag t={x} />, sort: x => x.current },
    { key: 'who', label: 'Người làm', min: 150, render: x => <Person name={(curStep(x) ?? x.steps.at(-1))?.assignee_name} />, sort: x => (curStep(x) ?? x.steps.at(-1))?.assignee_name,
      edit: { ...editable, value: x => curStep(x).assignee ?? '', type: x => [['', 'Chưa giao'], ...options(m, curStep(x).dept)], save: (x, v) => run(x, 'assign', { step: curStep(x).id, person: v || null }, 'Đã giao') } },
    { key: 'sdue', label: 'Hạn bước', render: x => (isOpen(x) ? <span className={x.late ? 'kh-bad' : ''}>{dg(curStep(x).end)}</span> : '—'), min: 130, sort: x => (isOpen(x) ? new Date(curStep(x).end).getTime() : null) },
    { key: 'due', label: 'Hạn đăng', render: x => dm(x.due), sort: x => x.due, edit: { ...editable, value: x => x.due, type: 'date', save: (x, v) => run(x, 'due', { due: v }, 'Đã đổi hạn, các bước còn lại dời theo') } },
    { key: 'clock', label: 'Tình trạng', render: x => <Clock t={x} />, min: 130, sort: x => (isOpen(x) ? (x.late || -x.left) : null) },
    { key: 'back', label: 'Bị trả', num: true, render: x => x.back_count || '—', sort: x => x.back_count },
    { key: 'prog', label: 'Tiến độ', min: 100, render: x => { const n = x.status === 'xong' ? x.steps.length : x.current; return <>{n}/{x.steps.length}<Bar done={n} total={x.steps.length} /></> } },
    { key: 'creator', label: 'Người tạo', render: x => x.created_by_name || '—', sort: x => x.created_by_name },
    { key: 'created', label: 'Ngày tạo', render: x => dm(x.created_at), sort: x => x.created_at },
  ]
  const filtered = f.q || f.loai || f.ct || f.kenh || f.nguoi || f.tre

  return <Body>
    <div className="kh-fx">
      <Seg label="Cách xem" value={f.xem} onChange={xem => set({ xem })} options={[['kb', 'Kanban'], ['bang', 'Bảng chi tiết']]} />
      <Search value={f.q} onChange={q => set({ q })} placeholder="Tìm việc" />
      <Pick all="Mọi loại việc" value={f.loai} onChange={loai => set({ loai })} options={m.types.map(i => [i.code, i.name])} />
      <Pick all="Mọi chương trình" value={f.ct} onChange={ct => set({ ct })} options={[['0', 'Không thuộc chương trình'], ...m.team.programs.map(p => [String(p.id), p.name])]} />
      <Pick all="Mọi kênh" value={f.kenh} onChange={kenh => set({ kenh })} options={m.channels.map(i => [i.code, i.name])} />
      <Pick all="Mọi người" value={f.nguoi} onChange={nguoi => set({ nguoi })} options={m.people.map(p => [p.id, p.name])} />
      <TimeFilter t={t} />
      <Check checked={f.tre} onChange={v => set({ tre: v ? '1' : '' })}>Chỉ việc trễ</Check>
      {f.xem === 'kb' && <Check checked={f.day} onChange={v => set({ day: v ? '1' : '' })}>Thẻ đầy đủ</Check>}
      <Check checked={f.huy} onChange={v => set({ huy: v ? '1' : '' })}>Hiện đã huỷ</Check>
      <span className="kh-r"><SavedViews name="mkt_viec" state={f} onApply={apply} /></span>
    </div>
    {flow && f.xem === 'kb' && <div className="kh-note">Mỗi cột là một bước của quy trình {type.name}. Kéo thẻ sang cột kế tiếp là chuyển bước, kéo lùi là trả lại.{m.can('settings.update', 'mkt.settings') && <> <a className="kh-lnk" style={{ color: 'var(--c1)' }} href="/cai-dat?trang=mkt-quy-trinh">Sửa quy trình</a></>}</div>}
    {data?.more && <div className="kh-note wa">Khoảng này có hơn 1.000 việc, chỉ hiện 1.000 việc mới nhất. Thu hẹp thời gian để thấy đủ.</div>}
    {failed && !data ? <Failed onRetry={() => setRetry(n => n + 1)} /> : !data ? <Loading />
      : !data.results.length ? <Empty title="Chưa có việc nào trong khoảng này">{onNew && <Btn p onClick={onNew}>Tạo việc đầu tiên</Btn>}</Empty>
        : f.xem === 'bang' ? <DataTable columns={columns} rows={rows} hidden={f.an.split(',').filter(Boolean)} onHidden={h => set({ an: h.join(',') || '-' })} sort={f.xep} onSort={xep => set({ xep })} actions={x => <span style={{ display: 'inline-flex', gap: 4, alignItems: 'center' }}><NextBtn t={x} /><Menu label={`Thao tác ${x.title}`} items={taskMenu(x, m, setAsk)} /></span>} />
          : !rows.length && filtered ? <Empty title="Không có việc khớp bộ lọc"><Btn onClick={() => set({ q: '', loai: '', ct: '', kenh: '', nguoi: '', tre: '' })}>Bỏ lọc</Btn></Empty>
            : <Kanban columns={cols} items={rows} colOf={colOf} canDrag={x => isOpen(x)} onDrop={drop} card={(x, drag) => <TaskCard key={x.id} t={x} drag={drag} full={!!f.day} menu={setAsk} />} />}
    <Asks ask={ask} onClose={() => setAsk(null)} />
  </Body>
}
const options = (m, dept) => { const own = m.depts[dept]?.people ?? []; return [...own, ...m.people.filter(p => !own.some(o => o.id === p.id))].map(p => [p.id, p.name]) }
export const Asks = ({ ask, onClose }) => (!ask ? null : ask.type === 'assign' ? <AssignModal task={ask.task} onClose={onClose} /> : ask.type === 'edit' ? <EditInfo t={ask.task} onClose={onClose} /> : <ReasonModal ask={ask} onClose={onClose} />)
