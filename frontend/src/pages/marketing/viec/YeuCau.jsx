import { useCallback, useEffect, useMemo, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { getRequests, updateRequest } from '../../../api/marketing2'
import { useCan, useSetting } from '../../../store/configStore'
import { Body, Btn, Check, DataTable, Empty, Failed, Field, Kanban, Loading, Menu, Modal, Search, Seg, Tag, dm, showErr, useUrlState } from '../../../components/khung'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { NhoForm } from '../../schedule/don/Forms'

const ST = { moi: ['Mới gửi', 'bl'], sau: ['Để sau', 'wa'], nhan: ['Đang làm', 'bl'], xong: ['Đã xong', 'ok'], tu_choi: ['Từ chối', 'rd'], rut: ['Đã rút', ''] }
const COLS = [['moi', 'Mới gửi', ''], ['sau', 'Để sau', 'wa'], ['nhan', 'Đang làm', 'bl'], ['xong', 'Đã xong', 'ok'], ['tu_choi', 'Từ chối', 'rd']]
const LV = [[1, '1, rất thấp'], [2, '2'], [3, '3, vừa'], [4, '4'], [5, '5, rất cao']], num = v => String(v).replace('.', ',')
const Level = ({ label, value, onChange }) => <Field label={label}><select className="kh-in" value={value ?? ''} onChange={e => onChange(+e.target.value)}>{value == null && <option value="">Chưa chấm</option>}{LV.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></Field>

/** Yêu cầu của mình đưa vào form Nhờ bộ phận khác để sửa. */
const asAsk = r => ({ id: r.id, code: r.code, form: { dept: 'mkt', kind: r.kind, title: r.title, why: r.why, need_by: r.need_by, hurry: r.urgent >= 5, clinic_id: r.clinic_id, docs: r.docs } })

/** Loại việc, cơ sở, file đính kèm người gửi chọn ở Nhờ bộ phận khác. */
export const Extra = ({ r }) => (r.kind || r.docs?.length > 0) && <div className="kh-fx kh-sm" style={{ marginTop: 4 }}>{r.kind && <Tag plain>{r.kind}</Tag>}{r.clinic && <Tag plain>{r.clinic}</Tag>}{r.docs?.map(d => <a key={d.path} href={d.url} target="_blank" rel="noreferrer" style={{ color: 'var(--c1)' }}>{d.name}</a>)}</div>

function Review({ row, ask0, onClose, onDone, onAccept }) {
  const [f, setF] = useState({ impact: row.impact, urgent: row.urgent, effort: row.effort }), [no, setNo] = useState(ask0 ?? null), [why, setWhy] = useState('')
  const wi = useSetting('mkt.w_impact', 2), wu = useSetting('mkt.w_urgent', 1), set = v => setF({ ...f, ...v }), send = async (body, msg) => { await updateRequest(row.id, body); toast.success(msg); onDone() }
  const score = f.effort ? Math.round((f.impact * wi + f.urgent * wu) / (f.effort + 1) * 10) / 10 : null, same = ['impact', 'urgent', 'effort'].every(k => f[k] === row[k])
  if (no) return <Modal title={no === 'reject' ? `Từ chối ${row.code}` : `Để sau ${row.code}`} submitText={no === 'reject' ? 'Từ chối' : 'Để sau'} danger={no === 'reject'} ready={no === 'later' || !!why.trim()} onClose={onClose} onSubmit={() => send({ action: no, answer: why }, 'Đã trả lời, báo người gửi')}>
    <Field label={no === 'reject' ? 'Lý do' : 'Nhắn người gửi'} need={no === 'reject'}><textarea autoFocus rows={3} maxLength={300} className="kh-in" value={why} onChange={e => setWhy(e.target.value)} /></Field></Modal>
  return <Modal title={`${row.code}: ${row.title}`} submitText="Lưu điểm" ready={!!f.effort && !same} onClose={onClose} onSubmit={() => send({ action: 'score', ...f }, 'Đã chấm điểm')} extra={<span className="kh-fx" style={{ marginRight: 'auto' }}><Btn d onClick={() => setNo('reject')}>Từ chối</Btn>{row.status === 'moi' && <Btn onClick={() => setNo('later')}>Để sau</Btn>}<Btn p onClick={() => { onClose(); onAccept(row) }}>Nhận, tạo việc</Btn></span>}>
    <div><b>{row.by}</b> <span className="kh-mu">{row.by_role}, gửi {dm(row.created_at)}, cần trước {dm(row.need_by)}</span><div style={{ whiteSpace: 'pre-wrap', marginTop: 4 }}>{row.why}</div><Extra r={row} /></div>
    <div className="kh-g2" style={{ gridTemplateColumns: 'repeat(3, minmax(0, 1fr))' }}><Level label="Tác động" value={f.impact} onChange={impact => set({ impact })} /><Level label="Độ gấp" value={f.urgent} onChange={urgent => set({ urgent })} /><Level label="Công sức" value={f.effort} onChange={effort => set({ effort })} /></div>
    <div className="kh-note">Điểm ưu tiên: <b>{score == null ? 'chấm công sức để ra điểm' : num(score)}</b>. Tác động nhân {wi}, độ gấp nhân {wu}, chia cho công sức cộng 1.</div>
  </Modal>
}

/** creating: đang mở form nhờ Marketing (người bộ phận khác). */
export default function YeuCau({ stamp, onOpenTask, onAccept, onChanged, creating, setCreating }) {
  const can = useCan(), manage = can('mkt.manage')
  const [f, set] = useUrlState({ yc: 'kb', yq: '', rut: '', ycx: '' })
  const t = useTimeRange('mkt-yc', { def: 'qu' }), { from, to } = t.params
  const [rows, setRows] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null)
  const load = useCallback(() => getRequests({ from, to }).then(r => { setRows(r.data); setFailed(false) }).catch(() => setFailed(true)), [from, to])
  useEffect(() => { load() }, [load, stamp])
  // mở từ Lịch & Đề xuất: ?nhan=<id> thì mở luôn form tạo việc của yêu cầu đó, chỉ một lần
  const [params, setParams] = useSearchParams(), take = params.get('nhan')
  useEffect(() => {
    if (!take || !rows || !onAccept) return
    const r = rows.find(x => String(x.id) === take)
    setParams(p => { p.delete('nhan'); return p }, { replace: true })
    if (r && manage && ['moi', 'sau'].includes(r.status)) onAccept(r)
    else toast.error('Yêu cầu này đã được xử lý.')
  }, [take, rows]) // eslint-disable-line react-hooks/exhaustive-deps
  const done = () => { load(); onChanged?.() }
  const list = useMemo(() => (rows ?? []).filter(r => (f.rut || r.status !== 'rut') && `${r.code} ${r.title} ${r.by}`.toLowerCase().includes(f.yq.trim().toLowerCase())).sort((a, b) => (b.score ?? 99) - (a.score ?? 99)), [rows, f.rut, f.yq])
  const quick = (r, action, msg) => updateRequest(r.id, { action }).then(() => { toast.success(msg); done() }).catch(showErr)
  const waiting = r => r.status === 'moi' || r.status === 'sau'
  const items = r => [manage && waiting(r) && ['Chấm điểm, trả lời', () => setAsk({ type: 'review', row: r })], manage && waiting(r) && ['Nhận, tạo việc', () => onAccept(r)], manage && (r.status === 'sau' || r.status === 'tu_choi') && ['Đưa lại vào chờ xét', () => quick(r, 'new', 'Đã đưa lại vào chờ xét')],
    r.task && onOpenTask && [`Mở việc ${r.task.code}`, () => onOpenTask(r.task.id)], r.mine && waiting(r) && ['Sửa', () => setAsk({ type: 'edit', row: r })], r.mine && waiting(r) && ['Rút yêu cầu', () => quick(r, 'withdraw', 'Đã rút yêu cầu')]].filter(Boolean)
  const main = r => (manage && waiting(r) ? () => setAsk({ type: 'review', row: r }) : r.task && onOpenTask ? () => onOpenTask(r.task.id) : r.mine && waiting(r) ? () => setAsk({ type: 'edit', row: r }) : undefined)
  const Status = ({ r }) => <span><Tag tone={ST[r.status][1]}>{ST[r.status][0]}</Tag>{r.status === 'nhan' && r.task && <div className="kh-mu kh-sm">{r.task.code}: {r.task.step}</div>}{r.answer && ['sau', 'tu_choi'].includes(r.status) && <div className="kh-mu kh-sm" style={{ maxWidth: 260, whiteSpace: 'normal' }}>{r.answer}</div>}</span>
  const more = r => { const l = items(r); return l.length ? <Menu label={`Thao tác ${r.code}`} items={l} /> : null }
  const drop = (r, key) => {
    if (!manage) return toast.error('Lead Marketing xét yêu cầu.')
    if (key === 'nhan' && waiting(r)) return onAccept(r)
    if (key === 'moi' && ['sau', 'tu_choi'].includes(r.status)) return quick(r, 'new', 'Đã đưa lại vào chờ xét')
    if ((key === 'sau' && r.status === 'moi') || (key === 'tu_choi' && waiting(r))) return setAsk({ type: 'review', row: r })
    toast.error(key === 'xong' ? 'Việc đăng xong thì yêu cầu tự sang Đã xong.' : 'Yêu cầu này đã được xử lý.')
  }
  const cols = [
    { key: 'code', label: 'Mã', render: r => <span className="kh-mu" style={{ whiteSpace: 'nowrap' }}>{r.code}</span>, sort: r => r.id },
    { key: 'title', label: 'Yêu cầu', min: 220, render: r => { const go = main(r); return go ? <button type="button" className="kh-lnk" onClick={go}>{r.title}</button> : <b>{r.title}</b> }, sort: r => r.title },
    { key: 'by', label: 'Người gửi', render: r => <span style={{ whiteSpace: 'nowrap' }}>{r.by}<div className="kh-mu kh-sm">{r.by_role}</div></span>, sort: r => r.by },
    { key: 'why', label: 'Vì sao cần', min: 220, render: r => r.why },
    { key: 'need', label: 'Cần trước', render: r => dm(r.need_by), sort: r => r.need_by },
    ...[['impact', 'Tác động'], ['urgent', 'Gấp'], ['effort', 'Công sức'], ['score', 'Điểm']].map(([key, label]) => ({ key, label, num: true, render: r => (r[key] == null ? '—' : key === 'score' ? <b>{num(r[key])}</b> : r[key]), sort: r => r[key] })),
    { key: 'status', label: 'Trạng thái', render: r => <Status r={r} />, sort: r => Object.keys(ST).indexOf(r.status) },
    { key: 'at', label: 'Ngày gửi', render: r => dm(r.created_at), sort: r => r.created_at },
  ]
  return <Body>
    <div className="kh-fx">
      <Seg label="Cách xem" value={f.yc} onChange={yc => set({ yc })} options={[['kb', 'Kanban'], ['bang', 'Bảng chi tiết']]} />
      <Search value={f.yq} onChange={yq => set({ yq })} placeholder="Tìm yêu cầu" /><TimeFilter t={t} />
      <Check checked={f.rut} onChange={v => set({ rut: v ? '1' : '' })}>Hiện đã rút</Check>
    </div>
    {failed && !rows ? <Failed onRetry={load} /> : !rows ? <Loading />
      : !list.length ? <Empty title={f.yq ? 'Không có yêu cầu nào khớp' : 'Chưa có yêu cầu nào'}>{!f.yq && <span>Mọi bộ phận gửi vào một chỗ, Lead chấm điểm rồi mới giao.</span>}</Empty>
        : f.yc === 'kb' ? <Kanban columns={[...COLS, ...(f.rut ? [['rut', 'Đã rút', '']] : [])].map(([key, label, tone]) => ({ key, label, tone }))} items={list} colOf={r => r.status} canDrag={r => manage && !['nhan', 'xong', 'rut'].includes(r.status)} onDrop={drop}
          card={(r, drag) => <article key={r.id} className={`kh-kc${drag['data-drag'] ? ' drag' : ''}`} tabIndex={0} onClick={main(r)} onKeyDown={e => { if (e.key === 'Enter' && e.target === e.currentTarget) main(r)?.() }} {...drag}>{more(r)}<h4>{r.title}</h4><div className="kh-mu kh-sm">{r.why}</div>{r.kind && <div className="kh-sm">{r.kind}{r.docs?.length > 0 && `, ${r.docs.length} file`}</div>}{r.answer && <div className="kh-sm"><b>Trả lời:</b> {r.answer}</div>}{r.task && <div className="kh-sm"><b>{r.task.code}</b>: {r.task.step}</div>}
            <div className="kh-kf"><span className="kh-sm">{r.by}, {r.by_role}<br /><span className="kh-mu">cần trước {dm(r.need_by)}</span></span><Tag plain tone={r.score == null ? '' : 'vi'}>{r.score == null ? 'Chưa chấm' : `Điểm ưu tiên ${num(r.score)}`}</Tag></div>
            {manage && waiting(r) && <div className="kh-fx yc-b" style={{ gap: 4, marginTop: 7 }} onClick={e => e.stopPropagation()}><Btn s p onClick={() => onAccept(r)}>Nhận làm</Btn>{r.status === 'moi' && <Btn s onClick={() => setAsk({ type: 'review', row: r, no: 'later' })}>Để sau</Btn>}<Btn s onClick={() => setAsk({ type: 'review', row: r, no: 'reject' })}>Từ chối</Btn></div>}</article>} />
          : <DataTable columns={cols} rows={list} sort={f.ycx} onSort={ycx => set({ ycx })} actions={more} />}
    {creating && <NhoForm row={{ form: { dept: 'mkt' } }} onClose={() => setCreating(false)} onDone={done} />}
    {ask?.type === 'edit' && <NhoForm row={asAsk(ask.row)} onClose={() => setAsk(null)} onDone={done} />}
    {ask?.type === 'review' && <Review row={ask.row} ask0={ask.no} onClose={() => setAsk(null)} onDone={done} onAccept={onAccept} />}
  </Body>
}
