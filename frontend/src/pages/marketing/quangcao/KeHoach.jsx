import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { IconPlus, IconTrash } from '@tabler/icons-react'
import { actPlan, createPlan, deletePlan, getPlan, getPrograms, savePlan } from '../../../api/marketing2'
import { useCatalog } from '../../../store/configStore'
import { Body, Btn, HeadActions, Card, Empty, Failed, Field, Loading, Modal, Tag, dm, errText, showErr, useUrlState } from '../../../components/khung'
import { PeopleOptions } from '../viec/dialogs'
import { dmt, today } from '../viec/shared'
import { Month, NumIn, Platform, addMonth, cap, monthName, nf, thisMonth, usePlatforms, vnd } from '../ads'
import { ProgramForm, SendPlan } from './ProgramForm'

const ST = { draft: ['Đang soạn', ''], pending: ['Chờ duyệt', 'wa'], returned: ['Cần sửa', 'rd'], approved: ['Đã duyệt', 'ok'] }
const pickForm = p => ({ focus: p.focus, goal: p.goal, other: p.other, content: p.content, items: p.items })
/** Cùng cách tính với planning.totals ở máy chủ, để số nhảy ngay khi gõ. */
export function totalsOf(f) {
  const L = f.items.filter(i => i.on).flatMap(i => i.lines), add = (l, k) => l.reduce((s, x) => s + (x[k] || 0), 0)
  const ads = add(L, 'budget'), leads = add(L, 'leads'), other = add(f.other, 'amount'), arrive = Math.round(leads * (f.goal.arrive || 0) / 100), close = Math.round(arrive * (f.goal.close || 0) / 100), revenue = close * (f.goal.aov || 0)
  return { ads, other, all: ads + other, leads, arrive, close, revenue, cpl: leads ? ads / leads : null, cpa: arrive ? ads / arrive : null, roas: ads ? revenue / ads : null }
}

export default function KeHoach() {
  const [u, setU] = useUrlState({ thang: '', muc: '' }), month = u.thang || (new Date().getDate() >= 20 ? addMonth(thisMonth(), 1) : thisMonth())
  const [d, setD] = useState(null), [f, setF] = useState(null), [failed, setFailed] = useState(false), [save, setSave] = useState(''), [ask, setAsk] = useState(null), [busy, setBusy] = useState(false)
  const box = useRef({}).current                     // {id, stamp, want, sent, run, timer}: hàng đợi tự lưu, chạy lần lượt
  const plan = d?.plan, edit = !!d?.can.edit

  const take = useCallback(data => { setD(data); setF(data.plan && pickForm(data.plan)); clearTimeout(box.timer); Object.assign(box, { id: data.plan?.id, stamp: data.plan?.stamp, want: null }); setSave('') }, [box])
  const load = useCallback(() => getPlan(month).then(r => { take(r.data); setFailed(false) }).catch(() => setFailed(true)), [month, take])

  const flush = useCallback(() => {
    clearTimeout(box.timer)
    if (box.run) return box.run
    if (!box.want) return Promise.resolve(true)
    const body = box.want, id = box.id
    box.want = null
    box.run = savePlan(id, { ...body, stamp: box.stamp }).then(r => {
      if (box.id === id) { box.stamp = r.data.plan.stamp; setD(r.data); if (!box.want) setSave('Đã lưu') }
      return true
    }).catch(e => { if (box.id === id) setSave(errText(e)); return false }).finally(() => { box.run = null }).then(ok => (ok && box.want ? flush() : ok))
    return box.run
  }, [box])
  useEffect(() => { setD(null); setF(null); load(); return () => { flush() } }, [load, flush])
  useEffect(() => { const h = e => { if (box.want || box.run) e.preventDefault() }; window.addEventListener('beforeunload', h); return () => window.removeEventListener('beforeunload', h) }, [box])

  // bấm mục còn thiếu ở màn Chương trình thì cuộn tới đúng chỗ
  const ready = !!plan
  useEffect(() => { if (ready && u.muc) { const el = document.getElementById(`muc-${u.muc}`); el?.scrollIntoView({ block: 'start' }); el?.querySelector('input:not([type=checkbox]), textarea')?.focus({ preventScroll: true }); setU({ muc: '' }) } }, [ready, u.muc])

  const change = v => setF(old => {
    const next = { ...old, ...(typeof v === 'function' ? v(old) : v) }
    box.want = next; setSave('Đang lưu…'); clearTimeout(box.timer); box.timer = setTimeout(flush, 700)
    return next
  })
  const act = async (action, data, msg) => { if (!await flush()) throw Object.assign(new Error(), { response: { data: { detail: 'Chưa lưu được thay đổi, xem dòng báo đỏ.' } } }); const r = await actPlan(plan.id, action, data); take(r.data); if (msg) toast.success(msg) }
  const quick = fn => async () => { setBusy(true); try { await fn() } catch (e) { showErr(e) } finally { setBusy(false) } }

  const head = <div className="kh-fx"><Month value={month} onChange={thang => setU({ thang })} />{plan && <Tag tone={ST[plan.status][1]} plain={!ST[plan.status][1]}>{ST[plan.status][0]}</Tag>}{plan?.version > 1 && <span className="kh-mu">Bản {plan.version}</span>}
    {edit && save && <span className={save === 'Đã lưu' || save === 'Đang lưu…' ? 'kh-mu' : 'kh-bad'} role="status">{save}{!['Đã lưu', 'Đang lưu…'].includes(save) && <> <button type="button" className="kh-lnk" onClick={load}>Tải lại</button></>}</span>}
    <HeadActions>
      {edit && <Btn onClick={() => setAsk({ type: 'drop' })}>Bỏ bản nháp</Btn>}
      {edit && <Btn p disabled={busy || d.missing.length > 0 || save === 'Đang lưu…'} title={d.missing[0]} onClick={d.direct ? () => setAsk({ type: 'send' }) : quick(() => act('submit', {}, 'Đã gửi'))}>Gửi duyệt</Btn>}
      {d?.can.pull && <Btn disabled={busy} onClick={quick(() => act('pull', {}, 'Đã rút về sửa'))}>Rút về sửa</Btn>}
      {d?.can.approve && <><Btn d onClick={() => setAsk({ type: 'back' })}>Trả lại để sửa</Btn><Btn p disabled={Object.keys(plan.notes).length > 0} title={Object.keys(plan.notes).length ? 'Đang có góp ý: trả lại để sửa, hoặc xoá góp ý' : undefined} onClick={() => setAsk({ type: 'ok' })}>Duyệt cả kế hoạch</Btn></>}
      {d?.can.create && plan && <Btn disabled={busy} onClick={quick(async () => { take((await createPlan(month)).data); toast.success('Sửa chỗ cần đổi rồi gửi duyệt. Bản cũ vẫn chạy tới khi được duyệt.') })}>Đề xuất thay đổi</Btn>}
    </HeadActions></div>

  if (failed && !d) return <Body>{head}<Failed onRetry={load} /></Body>
  if (!d) return <Body>{head}<Loading /></Body>
  if (!plan) return <Body>{head}<Empty title={`Chưa có kế hoạch ${monthName(month)}`}>
    {d.live?.borrowed && <span>Chương trình lâu dài chạy tiếp theo ngân sách {monthName(d.live.month)} cho tới khi có kế hoạch mới.</span>}
    {d.can.create ? <Btn p disabled={busy} onClick={quick(async () => take((await createPlan(month)).data))}>{d.live ? `Lập kế hoạch, chép sẵn từ ${monthName(d.live.month)}` : 'Lập kế hoạch'}</Btn> : <span>Lead Marketing lập kế hoạch cho tháng này.</span>}</Empty></Body>

  const late = (edit && today() > d.due.submit && 'gửi') || (plan.status === 'pending' && today() > d.due.approve && 'duyệt')
  const stage = plan.status === 'approved' ? 3 : plan.status === 'pending' ? 2 : 1
  const Note = ({ k, label }) => (d.can.approve ? <Btn s onClick={() => setAsk({ type: 'note', k, label })}>{plan.notes[k] ? 'Sửa góp ý' : 'Góp ý'}</Btn> : null)
  const Said = ({ k }) => (plan.notes[k] ? <div className="kh-note wa kh-sm" style={{ marginTop: 6 }}><b>Góp ý:</b> {plan.notes[k]}</div> : null)
  const v = edit ? f : pickForm(plan)
  return <Body>{head}
    <div className="kh-note"><b>Kế hoạch tháng</b> là định làm gì trong tháng, để duyệt trước khi chạy. Đang chạy ra sao thì xem ở Chương trình.</div>
    {plan.back_note && edit && <div className="kh-note wa"><b>Người duyệt trả lại:</b> {plan.back_note}</div>}
    {edit && d.missing.length > 0 && <div className="kh-note">Còn thiếu thì chưa gửi được: {d.missing.slice(0, 4).join(' ')}{d.missing.length > 4 && ` Và ${d.missing.length - 4} mục khác.`}</div>}
    <Card><div className="kh-bd kh-fx" style={{ gap: 18, alignItems: 'flex-start' }}>{[['Lập kế hoạch', plan.submitted_at && !edit ? `${plan.by} gửi ${dmt(plan.submitted_at)}` : `Hạn gửi ${dm(d.due.submit)}`], [plan.steps.length ? plan.steps.map(s => s.label).join(', ') + ' duyệt' : 'Duyệt', plan.approved_at ? `Duyệt ${dmt(plan.approved_at)}` : `Hạn duyệt ${dm(d.due.approve)}`], ['Cả tháng chạy theo', 'Ngân sách, quà, người chạy, số bài']].map(([l, s], i) =>
      <div key={l} style={{ flex: 1, minWidth: 150, paddingTop: 7, borderTop: `4px solid ${i + 1 < stage || stage === 3 ? 'var(--ok)' : i + 1 === stage ? 'var(--c1)' : 'var(--ln)'}` }}><b>{i + 1}. {l}</b><div className="kh-mu kh-sm">{s}</div></div>)}{late && <Tag tone="rd">Trễ hạn {late}</Tag>}</div></Card>
    {d.base && <Card title={plan.version > 1 ? 'Thay đổi so với bản đang chạy' : `Khác gì so với ${monthName(d.base_month)}`} extra={<><Tag plain>{d.changes.length}</Tag><span className="kh-r kh-mu kh-sm">Người duyệt đọc phần này trước</span></>}><div className="kh-bd">{d.changes.length ? <ul style={{ margin: 0, paddingLeft: 18, listStyle: 'disc' }}>{d.changes.map(x => <li key={x}>{x}</li>)}</ul> : <span className="kh-mu">Chưa đổi gì.</span>}</div></Card>}
    <div id="muc-focus"><Card title="Trọng tâm tháng và lý do" extra={<span className="kh-r"><Note k="focus" label="Trọng tâm tháng" /></span>}><div className="kh-bd">{edit ? <textarea className="kh-in" rows={3} maxLength={3000} aria-label="Trọng tâm tháng" placeholder="Tháng này đẩy dịch vụ nào, vì sao, rút kinh nghiệm gì từ tháng trước" value={f.focus} onChange={e => change({ focus: e.target.value })} /> : <div style={{ whiteSpace: 'pre-wrap' }}>{plan.focus || '—'}</div>}<Said k="focus" /></div></Card></div>
    <div id="muc-items"><Items v={v} base={d.base} was0={plan.version > 1 ? 'Bản cũ' : `T${+(d.base_month ?? '').slice(5)}`} edit={edit} change={change} Note={Note} Said={Said} /></div>
    <div className="kh-two" id="muc-goal">
      <Goals v={v} base={d.base} baseMonth={d.base_month} edit={edit} change={change} extra={<Note k="goal" label="Mục tiêu" />} said={<Said k="goal" />} />
      <div className="kh-stk"><Other v={v} base={d.base} baseMonth={d.base_month} edit={edit} change={change} extra={<Note k="other" label="Chi phí khác" />} said={<Said k="other" />} /><Content v={v} base={d.base} baseMonth={d.base_month} made={d.made} edit={edit} change={change} extra={<Note k="content" label="Nội dung" />} said={<Said k="content" />} /></div>
    </div>
    <Card title="Lịch sử">{d.log.map(l => <div key={l.id} className="kh-row"><span className="kh-mu kh-sm" style={{ width: 90 }}>{dmt(l.at)}</span><span className="g"><b>{l.by}</b> {l.text}{l.reason && <span className="kh-mu">: {l.reason}</span>}</span></div>)}</Card>
    {ask?.type === 'note' && <NoteModal ask={ask} value={plan.notes[ask.k] ?? ''} onClose={() => setAsk(null)} onSave={text => act('note', { key: ask.k, text })} />}
    {ask?.type === 'back' && <NoteModal ask={{ back: Object.keys(plan.notes).length }} value="" onClose={() => setAsk(null)} onSave={note => act('back', { note }, 'Đã trả lại, báo người lập')} />}
    {ask?.type === 'ok' && <Modal title={`Duyệt kế hoạch ${monthName(month)}`} submitText="Duyệt" onClose={() => setAsk(null)} onSubmit={() => act('approve', {}, 'Đã duyệt')}><Summary t={plan.totals} /><div className="kh-note">Duyệt xong thì cả tháng chạy theo: ngân sách từng nền tảng, người chạy, bảng Nhập chi phí tự có đủ cột.</div></Modal>}
    {ask?.type === 'send' && <SendPlan month={month} budget={totalsOf(f).ads} leads={totalsOf(f).leads} onClose={() => setAsk(null)} onSend={() => act('submit', {}, 'Đã duyệt')} />}
    {ask?.type === 'drop' && <Modal title="Bỏ bản nháp?" submitText="Bỏ bản nháp" danger onClose={() => setAsk(null)} onSubmit={async () => { clearTimeout(box.timer); box.want = null; await box.run; take((await deletePlan(plan.id)).data); toast.success('Đã bỏ bản nháp') }}><div>Mọi thay đổi trong bản này mất hẳn. {plan.version > 1 ? 'Kế hoạch đang chạy không bị ảnh hưởng.' : ''}</div></Modal>}
  </Body>
}

const Summary = ({ t }) => <div style={{ display: 'grid', gridTemplateColumns: '1fr auto', gap: '6px 14px' }}>{[['Tổng chi marketing', vnd(t.all)], ['Trong đó quảng cáo', vnd(t.ads)], ['SĐT', nf(t.leads)], ['Khách đến', nf(t.arrive)], ['Doanh thu dự kiến', vnd(t.revenue)]].map(([l, v]) => [<span key={l}>{l}</span>, <b key={l + 1} className="n">{v}</b>])}</div>

function NoteModal({ ask, value, onClose, onSave }) {
  const [t, setT] = useState(value), back = 'back' in ask
  return <Modal title={back ? 'Trả lại kế hoạch' : `Góp ý: ${ask.label}`} submitText={back ? 'Trả lại' : 'Lưu góp ý'} danger={back} ready={!back || ask.back > 0 || !!t.trim()} onClose={onClose} onSubmit={() => onSave(t.trim())}>
    {back && ask.back > 0 && <div>Kèm {ask.back} góp ý ở từng mục.</div>}<Field label={back ? (ask.back ? 'Ghi thêm' : 'Lý do') : 'Cần sửa gì'} need={back && !ask.back} help={back ? undefined : 'Để trống rồi lưu là bỏ góp ý này.'}><textarea autoFocus rows={3} maxLength={500} className="kh-in" value={t} onChange={e => setT(e.target.value)} /></Field></Modal>
}

function Items({ v, base, was0, edit, change, Note, Said }) {
  const pf = usePlatforms(), [programs, setPrograms] = useState([]), [adding, setAdding] = useState(null)
  useEffect(() => { if (edit) getPrograms(thisMonth()).then(r => setPrograms(r.data.results)).catch(() => {}) }, [edit])
  const was = useMemo(() => Object.fromEntries((base?.items ?? []).filter(i => i.on).map(i => [i.program, i])), [base]), t = totalsOf(v)
  const setItem = (id, x) => change(o => ({ items: o.items.map(i => (i.program === id ? { ...i, ...(typeof x === 'function' ? x(i) : x) } : i)) }))
  const setLine = (id, n, x) => setItem(id, i => ({ lines: i.lines.map((l, k) => (k === n ? { ...l, ...x } : l)) }))
  const free = i => pf.active.filter(p => !i.lines.some(l => l.platform === p.code)), left = programs.filter(p => p.is_active && !v.items.some(i => i.program === p.id))
  const add = p => change(o => ({ items: [...o.items, { program: p.id, name: p.name, long_term: p.long_term, on: true, offer: '', condition: '', lines: pf.active[0] ? [{ platform: pf.active[0].code, runner: null, budget: 0, leads: 0 }] : [] }] }))
  const cpl = (b, l) => (l ? vnd(b / l) : '—'), rows = v.items.filter(i => edit || i.on), s = (l, k) => l.reduce((a, x) => a + (x[k] || 0), 0)
  return <div className="kh-lst" style={{ flex: 'none' }}>
    <div className="kh-hd"><h3>Chương trình, ưu đãi, ngân sách quảng cáo</h3>{edit && <span className="kh-r kh-fx">{left.length > 0 && <select className="kh-in" style={{ width: 230 }} value="" aria-label="Thêm chương trình có sẵn" onChange={e => add(left.find(p => p.id === +e.target.value))}><option value="">Thêm chương trình có sẵn</option>{left.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>}<Btn onClick={() => setAdding({})}><IconPlus size={15} />Chương trình mới</Btn></span>}</div>
    {!rows.length ? <Empty title="Chưa có chương trình nào trong kế hoạch" /> : <div className="kh-tw"><table><thead><tr>{edit && <th>Chạy</th>}<th>Chương trình, nền tảng</th><th>Ưu đãi, quà tặng</th><th>Điều kiện</th><th className="n">Ngân sách</th><th className="n">SĐT</th><th className="n">Chi phí / SĐT</th><th aria-label="Thao tác" /></tr></thead>
      <tbody>{rows.map(i => { const o = was[i.program], b = s(i.lines, 'budget'), l = s(i.lines, 'leads'); return [
        <tr key={i.program} style={{ background: '#fafbfd', opacity: i.on ? 1 : .55 }}>{edit && <td><input type="checkbox" aria-label={`Chạy ${i.name}`} checked={i.on} onChange={e => setItem(i.program, { on: e.target.checked })} /></td>}
          <td style={{ minWidth: 170 }}>{edit && programs.some(p => p.id === i.program) ? <button type="button" className="kh-lnk" title="Sửa thông tin chương trình" onClick={() => setAdding(programs.find(p => p.id === i.program))}>{i.name}</button> : <b>{i.name}</b>} {base && !o && <Tag tone="ok" plain>Mới</Tag>}<div className="kh-mu kh-sm">{i.long_term ? 'Lâu dài' : 'Theo mùa'}</div></td>
          <td style={{ minWidth: 210 }}>{edit ? <input className="kh-in" maxLength={200} aria-label={`Ưu đãi ${i.name}`} value={i.offer} onChange={e => setItem(i.program, { offer: e.target.value })} /> : i.offer || '—'}{o && <div className="kh-mu kh-sm">{was0}: {o.offer || 'không có'}</div>}<Said k={`p${i.program}`} /></td>
          <td style={{ minWidth: 160 }}>{edit ? <input className="kh-in" maxLength={200} aria-label={`Điều kiện ${i.name}`} value={i.condition} onChange={e => setItem(i.program, { condition: e.target.value })} /> : i.condition || '—'}</td>
          <td className="n"><b>{vnd(b)}</b>{o && <div className="kh-mu kh-sm">{was0}: {vnd(s(o.lines, 'budget'))}</div>}</td><td className="n"><b>{l}</b>{o && <div className="kh-mu kh-sm">{was0}: {s(o.lines, 'leads')}</div>}</td><td className="n">{cpl(b, l)}</td><td className="n"><Note k={`p${i.program}`} label={i.name} />{edit && <button type="button" className="kh-ic" aria-label={`Bỏ ${i.name} khỏi kế hoạch`} onClick={() => change(x => ({ items: x.items.filter(y => y.program !== i.program) }))}><IconTrash size={16} /></button>}</td></tr>,
        ...(i.on ? i.lines.map((x, n) => <tr key={`${i.program}-${x.platform}`}>{edit && <td />}
          <td style={{ paddingLeft: 26 }}>{edit ? <select className="kh-in" style={{ height: 30 }} aria-label={`Nền tảng ${i.name}`} value={x.platform} onChange={e => setLine(i.program, n, { platform: e.target.value })}>{[pf.of[x.platform] ?? { code: x.platform, name: x.platform }, ...free(i)].map(p => <option key={p.code} value={p.code}>{p.name}{p.is_active === false ? ' (đã ngưng)' : ''}</option>)}</select> : <Platform code={x.platform} />}</td>
          <td colSpan={2}><span className="kh-fx" style={{ gap: 7, flexWrap: 'nowrap' }}><span className="kh-mu kh-sm">Người chạy</span>{edit ? <select className="kh-in" style={{ height: 30, width: 165 }} aria-label={`Người chạy ${i.name} ${pf.name(x.platform)}`} value={x.runner ?? ''} onChange={e => setLine(i.program, n, { runner: e.target.value ? +e.target.value : null })}><PeopleOptions dept="ads" /></select> : x.runner_name || <span className="kh-bad">Chưa giao</span>}</span></td>
          <td className="n">{edit ? <NumIn label={`Ngân sách ${i.name} ${pf.name(x.platform)}`} value={x.budget} onChange={budget => setLine(i.program, n, { budget })} /> : vnd(x.budget)}</td><td className="n">{edit ? <NumIn width={70} max={100000} label={`SĐT ${i.name} ${pf.name(x.platform)}`} value={x.leads} onChange={leads => setLine(i.program, n, { leads })} /> : x.leads}</td><td className="n">{cpl(x.budget, x.leads)}</td>
          <td className="n">{edit && i.lines.length > 1 && <button type="button" className="kh-ic" aria-label={`Bỏ ${pf.name(x.platform)} khỏi ${i.name}`} onClick={() => setItem(i.program, y => ({ lines: y.lines.filter((_, k) => k !== n) }))}><IconTrash size={16} /></button>}</td></tr>) : []),
        edit && i.on && free(i).length > 0 && <tr key={`${i.program}+`}><td /><td colSpan={7} style={{ paddingLeft: 26 }}><button type="button" className="kh-lnk" onClick={() => setItem(i.program, y => ({ lines: [...y.lines, { platform: free(y)[0].code, runner: null, budget: 0, leads: 0 }] }))}>+ Thêm nền tảng cho {i.name}</button></td></tr>] })}</tbody>
      <tfoot><tr>{edit && <td />}<td><b>Cộng</b></td><td /><td /><td className="n"><b>{vnd(t.ads)}</b></td><td className="n"><b>{t.leads}</b></td><td className="n"><b>{t.cpl ? vnd(t.cpl) : '—'}</b></td><td /></tr></tfoot></table></div>}
    <div className="kh-pag kh-mu kh-sm">Giá dịch vụ lấy từ bảng giá, không sửa ở đây. Thiếu nền tảng thì thêm ở Cài đặt, Marketing.</div>
    {adding && <ProgramForm row={adding.id ? adding : undefined} inPlan onClose={() => setAdding(null)} onDone={p => { setPrograms(l => [...l.filter(x => x.id !== p.id), p]); if (adding.id) setItem(p.id, { name: p.name, long_term: p.long_term }); else add(p) }} />}
  </div>
}

const Table = ({ head, children }) => <table style={{ width: '100%', borderCollapse: 'collapse' }}><thead><tr>{head.map((h, i) => <th key={h} style={{ textAlign: i ? 'right' : 'left', fontWeight: 500, color: '#4a566e', padding: '8px 16px', background: '#f6f8fb' }}>{h}</th>)}</tr></thead><tbody>{children}</tbody></table>
const Tr = ({ cells, big }) => <tr style={{ borderTop: '1px solid var(--ln2)', background: big ? '#fafbfd' : undefined }}>{cells.map((c, i) => <td key={i} style={{ padding: '8px 16px', textAlign: i ? 'right' : 'left', fontWeight: big ? 600 : 400, fontVariantNumeric: 'tabular-nums' }}>{c}</td>)}</tr>

const RATE = { msg: 'Tỷ lệ nhắn tin thì để lại số', book: 'Tỷ lệ có số thì đặt lịch', arrive: 'Tỷ lệ có số thì đến', close: 'Tỷ lệ đến thì mua' }
/** good: 1 tăng là tốt, -1 giảm là tốt, 0 không khen chê. */
const Diff = ({ a, b, good }) => { if (a == null || b == null || !a) return <span className="kh-mu">—</span>; const p = Math.round((b / a - 1) * 100); return p ? <span className={good ? (p * good > 0 ? 'kh-good' : 'kh-bad') : 'kh-mu'}>{p > 0 ? '+' : '−'}{Math.abs(p)}%</span> : <span className="kh-mu">như cũ</span> }
function Goals({ v, base, baseMonth, edit, change, extra, said }) {
  const t = totalsOf(v), o = base && totalsOf(pickForm(base)), set = k => n => change(x => ({ goal: { ...x.goal, [k]: n } }))
  const pct = k => (edit ? <span className="kh-fx" style={{ justifyContent: 'flex-end', gap: 5 }}><NumIn width={66} max={100} label={RATE[k]} value={v.goal[k]} onChange={set(k)} />%</span> : `${v.goal[k] || 0}%`)
  const rows = [['Ngân sách quảng cáo', x => vnd(x.ads), 0, null, x => x.ads, 0], ['Chi phí khác', x => vnd(x.other), 0, null, x => x.other, 0], ['Tổng chi marketing', x => vnd(x.all), 1, null, x => x.all, 0], ['SĐT', x => nf(x.leads), 0, null, x => x.leads, 1],
    ['Nhắn tin thì để lại số', (_, g) => (g.msg ? `${g.msg}%` : '—'), 0, edit && pct('msg'), (_, g) => g.msg, 1], ['Có số thì đặt lịch', (_, g) => (g.book ? `${g.book}%` : '—'), 0, edit && pct('book'), (_, g) => g.book, 1],
    ['Có số thì đến', (_, g) => `${g.arrive || 0}%`, 0, pct('arrive'), (_, g) => g.arrive, 1], ['Khách đến', x => nf(x.arrive), 1, null, x => x.arrive, 1], ['Đến thì mua', (_, g) => `${g.close || 0}%`, 0, pct('close'), (_, g) => g.close, 1],
    ['Trung bình mỗi đơn', (_, g) => vnd(g.aov), 0, edit && <NumIn label="Trung bình mỗi đơn" value={v.goal.aov} onChange={set('aov')} />, (_, g) => g.aov, 1], ['Doanh thu dự kiến', x => vnd(x.revenue), 1, null, x => x.revenue, 1],
    ['Chi phí / SĐT', x => (x.cpl ? vnd(x.cpl) : '—'), 0, null, x => x.cpl, -1], ['Chi phí / khách đến', x => (x.cpa ? vnd(x.cpa) : '—'), 0, null, x => x.cpa, -1], ['Thu trên chi phí quảng cáo', x => (x.roas ? `${x.roas.toFixed(2).replace('.', ',')} lần` : '—'), 0, null, x => x.roas, 1]]
  return <Card title="Mục tiêu tháng" extra={<><span className="kh-mu kh-sm">Máy tự nhân từ ngân sách và SĐT</span><span className="kh-r">{extra}</span></>}><Table head={['Chỉ số', ...(o ? [cap(monthName(baseMonth))] : []), 'Kế hoạch này', ...(o ? ['So sánh'] : [])]}>{rows.map(([l, fn, big, input, num, good]) => <Tr key={l} big={big} cells={[l, ...(o ? [<span key="o" className="kh-mu">{fn(o, base.goal)}</span>] : []), input || fn(t, v.goal), ...(o ? [<Diff key="d" a={num(o, base.goal)} b={num(t, v.goal)} good={good} />] : [])]} />)}</Table>{edit && <div className="kh-bd kh-mu kh-sm">Hai dòng để lại số, đặt lịch không bắt buộc. Điền thì màn Phễu chỉ được điểm nghẽn ở từng bước.</div>}{said && <div style={{ padding: '0 16px' }}>{said}</div>}</Card>
}
function Other({ v, base, baseMonth, edit, change, extra, said }) {
  const kinds = useCatalog('mkt_other_cost').filter(k => k.is_active).map(k => k.name), names = [...new Set([...v.other.map(x => x.name), ...(base?.other ?? []).filter(x => x.amount).map(x => x.name), ...(edit ? kinds : [])])], of = n => v.other.find(x => x.name === n)?.amount ?? 0, prev = n => base?.other.find(x => x.name === n)?.amount ?? 0
  const set = (n, amount) => change(o => ({ other: [...o.other.filter(x => x.name !== n), { name: n, amount }].sort((a, b) => names.indexOf(a.name) - names.indexOf(b.name)) }))
  return <Card title="Chi phí ngoài quảng cáo" extra={<span className="kh-r">{extra}</span>}><Table head={['Khoản', ...(base ? [cap(monthName(baseMonth))] : []), 'Kế hoạch này']}>{names.filter(n => edit || of(n) || prev(n)).map(n => <Tr key={n} cells={[n, ...(base ? [<span key="p" className="kh-mu">{vnd(prev(n))}</span>] : []), edit ? <NumIn key="i" label={n} value={of(n)} onChange={x => set(n, x)} /> : vnd(of(n))]} />)}</Table>{!edit && !v.other.some(x => x.amount) && <div className="kh-bd kh-mu">Không có khoản nào.</div>}{said && <div style={{ padding: '0 16px' }}>{said}</div>}</Card>
}
function Content({ v, base, baseMonth, made, edit, change, extra, said }) {
  const types = useCatalog('mkt_type').filter(k => k.is_active || v.content[k.code])
  return <Card title="Nội dung cần làm" extra={<span className="kh-r">{extra}</span>}><Table head={['Loại việc', ...(base ? [cap(monthName(baseMonth))] : []), 'Cần', 'Đã tạo việc']}>{types.filter(k => edit || v.content[k.code] || base?.content[k.code]).map(k => <Tr key={k.code} cells={[k.name, ...(base ? [<span key="p" className="kh-mu">{base.content[k.code] ?? 0}</span>] : []), edit ? <NumIn key="i" width={66} max={999} label={`Số ${k.name}`} value={v.content[k.code] ?? 0} onChange={n => change(o => ({ content: { ...o.content, [k.code]: n } }))} /> : v.content[k.code] ?? 0, made[k.code] ?? 0]} />)}</Table>{!edit && !Object.keys(v.content).length && <div className="kh-bd kh-mu">Chưa đặt.</div>}{said && <div style={{ padding: '0 16px' }}>{said}</div>}</Card>
}
