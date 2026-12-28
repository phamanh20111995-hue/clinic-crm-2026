import { Fragment, useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconPlus } from '@tabler/icons-react'
import { actPlan, deleteProgram, getPrograms, updateProgram } from '../../../api/marketing2'
import { useCan, useSetting } from '../../../store/configStore'
import { Bar, Body, Btn, HeadActions, Check, Empty, Failed, Field, Loading, Menu, Modal, Seg, Tag, showErr, useUrlState } from '../../../components/khung'
import { Month, Per, Platform, monthName, nf, short, thisMonth, vnd } from '../ads'
import { useMkt } from '../viec/shared'
import { ProgramForm, SendPlan } from './ProgramForm'
import ProgramDrawer from './ProgramDrawer'
import GanKhach from './GanKhach'
import ChienDich, { QuyTacGom } from './ChienDich'
import BoMau from '../doluong/BoMau'
import './theodoi.css'

const HEALTH = { ok: 'Tốt', wa: 'Cần để ý', rd: 'Có vấn đề' }

/** Ba phần: chương trình, chiến dịch trên nền tảng, quy tắc gom. */
export default function ChuongTrinhPage(props) {
  const [f, set] = useUrlState({ phan: '' }), [n, setN] = useState(0)
  const tabs = <Seg label="Phần của màn Chương trình" value={f.phan} onChange={phan => set({ phan, gom: null, q: null, nt: null })} options={[['', 'Chương trình'], ['ads', n ? `Chiến dịch quảng cáo, ${n} chưa gom` : 'Chiến dịch quảng cáo'], ['quytac', 'Quy tắc gom']]} />, count = useCallback(l => setN(l.n), [])
  if (f.phan === 'ads') return <ChienDich tabs={tabs} onCount={count} />
  if (f.phan === 'quytac') return <QuyTacGom tabs={tabs} />
  return <ChuongTrinh {...props} tabs={tabs} onCount={count} />
}

function ChuongTrinh({ adding, setAdding, goPlan, tabs, onCount }) {
  const can = useCan(), { refresh } = useMkt(), manage = can('mkt.manage'), over = useSetting('mkt.over_pct', 100), dear = useSetting('mkt.cpl_over_pct', 10)
  const [f, set] = useUrlState({ thang: thisMonth(), het: '', ct: '', gan: '', phan: '', gom: '' })
  const [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [del, setDel] = useState(null), [stop, setStop] = useState(null), [mau, setMau] = useState(null), [stamp, setStamp] = useState(0)
  const load = useCallback(() => getPrograms(f.thang).then(r => { setD(r.data); setFailed(false); onCount(r.data.loose) }).catch(() => setFailed(true)), [f.thang, onCount])
  useEffect(() => { load() }, [load])
  const done = () => { setStamp(n => n + 1); refresh(); return load() }
  const [sending, setSending] = useState(false), act2 = fn => fn().catch(showErr)
  const act = (fn, msg) => fn().then(() => { toast.success(msg); done() }).catch(showErr)
  const rows = (d?.results ?? []).filter(p => p.lines.length || f.het || p.is_active)
  const sum = (p, k) => p.lines.reduce((s, x) => s + (x[k] || 0), 0), all = rows.reduce((s, p) => ({ budget: s.budget + sum(p, 'budget'), cost: s.cost + sum(p, 'cost'), leads: s.leads + sum(p, 'leads'), got: s.got + sum(p, 'got'), arrived: s.arrived + sum(p, 'arrived') }), { budget: 0, cost: 0, leads: 0, got: 0, arrived: 0 })
  // mức cho phép: ngân sách chia SĐT trong kế hoạch, cộng phần trăm cho phép; khách đến chia tiếp cho tỷ lệ đến
  const cap = x => (x.leads ? x.budget / x.leads * (1 + dear / 100) : 0), capA = x => (d?.arrive ? cap(x) / (d.arrive / 100) : 0)
  const Nums = ({ x, b: B = 'span', note }) => <><td className="n"><B>{nf(x.got)}</B>{x.leads > 0 && <span className="kh-mu"> / {nf(x.leads)}</span>}{note}</td><td className="n"><Per cost={x.cost} n={x.got} max={cap(x)} /></td><td className="n"><B>{nf(x.arrived)}</B></td><td className="n"><Per cost={x.cost} n={x.arrived} max={capA(x)} /></td></>
  const whole = p => Object.fromEntries(['cost', 'budget', 'leads', 'got', 'arrived'].map(k => [k, sum(p, k)]))
  // bản nháp: chỉ hiện chỗ khác với số đang chạy
  const dl = p => (p.draft_lines ?? []).reduce((s, x) => ({ budget: s.budget + x.budget, leads: s.leads + x.leads }), { budget: 0, leads: 0 }), plan = d?.plan_draft, draftName = plan?.status === 'pending' ? 'Chờ duyệt' : 'Bản nháp'
  const Faint = ({ show, children }) => (show ? <div className="kh-mu kh-sm ct-nh">{draftName}: {children}</div> : null)
  const live = p => p.lines.some(x => x.on), diff = (p, a, b) => !!p.draft && (!live(p) || a !== b)
  const send = async () => { await actPlan(plan.id, 'submit'); toast.success(d.direct ? `Kế hoạch ${monthName(f.thang)} đã được duyệt` : `Đã gửi kế hoạch ${monthName(f.thang)}`); done() }
  const Money = ({ cost, budget }) => { const bad = budget > 0 && cost > budget * over / 100; return <div style={{ minWidth: 150, whiteSpace: 'nowrap' }} title={`${vnd(cost)} trên ${vnd(budget)}`}><span className={bad ? 'kh-bad' : ''}>{vnd(cost)}</span> {budget > 0 && <span className="kh-mu">/ {short(budget)}</span>}{budget > 0 && <Bar done={cost} total={budget} />}</div> }
  return <Body>
    <HeadActions>{manage && <Btn p={!can('mkt.plan')} onClick={() => setAdding(true)}><IconPlus size={16} />Thêm chương trình</Btn>}{can('mkt.plan') && <Btn p onClick={() => goPlan(f.thang)}>Kế hoạch {monthName(f.thang)}</Btn>}</HeadActions>
    <div className="kh-fx">{tabs}<Month value={f.thang} onChange={thang => set({ thang })} /><Check checked={f.het} onChange={v => set({ het: v ? '1' : '' })}>Hiện chương trình đã ngưng</Check></div>
    <div className="kh-note"><b>Chương trình</b> là đang chạy ra sao: đã chi bao nhiêu, ra bao nhiêu khách. Định làm gì trong tháng thì đặt ở <b>Kế hoạch tháng</b> rồi gửi duyệt, hoặc điền luôn trong form Thêm, Sửa chương trình. Bấm tên để xem chi tiết.</div>
    {plan && plan.status === 'pending' && <div className="kh-note kh-fx"><span><b>Kế hoạch {monthName(f.thang)} đang chờ duyệt.</b> Chữ mờ là số trong bản chờ duyệt, duyệt xong mới chạy.</span>{can('mkt.plan') && <span className="kh-r"><Btn s onClick={() => goPlan(f.thang)}>Xem kế hoạch</Btn></span>}</div>}
    {plan && plan.status !== 'pending' && <div className="kh-note wa kh-fx"><span style={{ flex: '1 1 300px' }}><b>Kế hoạch {monthName(f.thang)} {plan.status === 'returned' ? 'bị trả lại, cần sửa' : 'còn là bản nháp'}.</b> Chữ mờ là số trong bản này, duyệt xong mới chạy.{plan.gaps.length > 0 && <> Còn thiếu: {plan.gaps.slice(0, 4).map((x, i) => <Fragment key={x.text}>{i > 0 && ' '}<button type="button" className="kh-lnk" onClick={() => goPlan(f.thang, x.at)}>{x.text}</button></Fragment>)}{plan.gaps.length > 4 && ` và ${plan.gaps.length - 4} mục khác.`}</>}</span>{can('mkt.plan') && <span className="kh-r"><Btn s p disabled={plan.gaps.length > 0} title={plan.gaps[0]?.text} onClick={() => (d.direct ? setSending(true) : act2(send))}>Gửi duyệt</Btn></span>}</div>}
    {d?.borrowed && <div className="kh-note wa">{monthName(f.thang)[0].toUpperCase() + monthName(f.thang).slice(1)} chưa có kế hoạch được duyệt. Chương trình lâu dài đang chạy tiếp ngân sách {monthName(d.from)}, không có quà. {can('mkt.plan') && <button type="button" className="kh-lnk" onClick={() => goPlan(f.thang)}>Mở kế hoạch</button>}</div>}
    {d?.loose.n > 0 && <div className="kh-note wa kh-fx"><span><b>{d.loose.n} chiến dịch chưa biết thuộc chương trình nào</b>, đã tiêu {vnd(d.loose.cost)} chưa tính vào đâu.</span><span className="kh-r"><Btn s onClick={() => set({ phan: 'ads', gom: '0' })}>Gom ngay</Btn></span></div>}
    {d?.unassigned > 0 && <div className="kh-note wa kh-fx"><span><b>{d.unassigned} khách từ quảng cáo chưa rõ chương trình.</b> Gắn vào thì số SĐT mới đủ.</span><span className="kh-r"><Btn s onClick={() => set({ gan: '1' })}>Gắn chương trình</Btn></span></div>}
    {failed && !d ? <Failed onRetry={load} /> : !d ? <Loading /> : !rows.length ? <Empty title="Chưa có chương trình nào">{manage && <Btn p onClick={() => setAdding(true)}>Thêm chương trình đầu tiên</Btn>}</Empty> :
      <div className="kh-lst" style={{ flex: 'none' }}><div className="kh-tw"><table><thead><tr><th>Chương trình</th><th>Ưu đãi {monthName(f.thang)}</th><th className="n">SĐT so với mục tiêu</th><th className="n">Chi phí / SĐT</th><th className="n">Khách đến</th><th className="n">Chi phí / khách đến</th><th>Đã chi trên ngân sách</th><th>Nội dung</th><th>Trạng thái</th>{manage && <th className="act" aria-label="Thao tác" />}</tr></thead>
        <tbody>{rows.map(p => { const on = p.lines.some(x => x.on); return <Fragment key={p.id}>
          <tr style={{ background: '#fafbfd' }}><td style={{ minWidth: 190 }}><button type="button" className="kh-lnk" onClick={() => set({ ct: String(p.id) })}>{p.name}</button><div className="kh-mu kh-sm">{[p.long_term ? 'Lâu dài' : 'Theo mùa', p.service_name, p.doctor_name, p.clinic_name].filter(Boolean).join(', ')}</div></td><td style={{ minWidth: 180 }}>{p.offer || '—'}{p.condition && <div className="kh-mu kh-sm">{p.condition}</div>}<Faint show={diff(p, p.offer + p.condition, (p.draft_offer ?? '') + (p.draft_condition ?? ''))}>{[p.draft_offer, p.draft_condition].filter(Boolean).join('. ') || 'chưa ghi ưu đãi'}</Faint></td><Nums x={whole(p)} b="b" note={<Faint show={diff(p, sum(p, 'leads'), dl(p).leads)}>{nf(dl(p).leads)}</Faint>} /><td>{p.lines.length ? <Money cost={sum(p, 'cost')} budget={sum(p, 'budget')} /> : '—'}<Faint show={diff(p, sum(p, 'budget'), dl(p).budget)}>{vnd(dl(p).budget)}</Faint></td><td style={{ whiteSpace: 'nowrap' }}>{p.tasks.n ? `${p.tasks.done}/${p.tasks.n} đã đăng` : '—'}</td>
            <td>{!p.is_active ? <Tag plain>Đã ngưng</Tag> : on ? (f.thang > thisMonth() ? <Tag tone="ok">Đã duyệt, chưa chạy</Tag> : <Tag tone="bl">Đang chạy</Tag>) : !p.draft && <Tag plain>Chưa có kế hoạch</Tag>} {p.is_active && p.draft && <Tag tone="wa">{p.draft === 'pending' ? 'Chờ duyệt' : 'Bản nháp'}</Tag>}</td>
            {manage && <td className="act"><Menu label={`Thao tác ${p.name}`} items={[['Sửa', () => setAsk(p)], p.is_active && can('mkt.create') && ['Tạo việc theo bộ mẫu', () => setMau(p)], p.is_active ? ['Ngưng, ghi bài học', () => setStop(p)] : ['Dùng lại', () => act(() => updateProgram(p.id, { is_active: true }), 'Đã dùng lại')], !p.used && ['Xoá', () => setDel(p)]]} /></td>}</tr>
          {p.lines.map(x => <tr key={x.platform}><td style={{ paddingLeft: 28 }}><Platform code={x.platform} /> {x.on && (x.runner_name ? <span className="kh-mu kh-sm">{x.runner_name}</span> : <span className="kh-bad kh-sm">Chưa giao người chạy</span>)}</td><td>{x.on ? x.health && <><Tag tone={x.health.level}>{HEALTH[x.health.level]}</Tag> <span className="kh-mu kh-sm">{x.health.text}</span></> : <span className="kh-mu">Không có trong kế hoạch tháng này</span>}</td><Nums x={x} /><td><Money cost={x.cost} budget={x.budget} /></td><td /><td />{manage && <td className="act" />}</tr>)}
          {p.draft && !on && p.draft_lines.map(x => <tr key={`n${x.platform}`} className="ct-nh"><td style={{ paddingLeft: 28 }}><Platform code={x.platform} /> <span className="kh-mu kh-sm">{x.runner_name || 'chưa giao người chạy'}</span></td><td className="kh-mu kh-sm">{draftName}, chưa chạy</td><td className="n kh-mu">{nf(x.leads)}</td><td className="n kh-mu">{x.leads ? vnd(x.budget / x.leads) : '—'}</td><td /><td /><td className="kh-mu">{vnd(x.budget)}</td><td /><td />{manage && <td className="act" />}</tr>)}
        </Fragment> })}</tbody>
        <tfoot><tr><td><b>Cộng</b></td><td /><Nums x={all} b="b" /><td><Money cost={all.cost} budget={all.budget} /></td><td /><td />{manage && <td className="act" />}</tr></tfoot></table></div></div>}
    {(adding || ask) && <ProgramForm row={ask ?? undefined} month={f.thang} onClose={() => { setAsk(null); setAdding(false) }} onDone={(_, thang) => { if (thang && thang !== f.thang) { set({ thang }); refresh() } else return done() }} />}
    {sending && <SendPlan month={f.thang} budget={plan.budget} leads={plan.leads} onClose={() => setSending(false)} onSend={send} />}
    {f.ct && <ProgramDrawer id={+f.ct} month={f.thang} stamp={stamp} onEdit={manage ? setAsk : undefined} goPlan={can('mkt.plan') ? goPlan : undefined} onClose={() => set({ ct: '' })} />}
    {f.gan && <GanKhach month={f.thang} onClose={() => set({ gan: '' })} onDone={done} />}
    {mau && <BoMau program={mau} onClose={() => setMau(null)} />}
    {stop && <StopForm p={stop} onClose={() => setStop(null)} onDone={done} />}
    {del && <Modal title="Xoá chương trình?" submitText="Xoá" danger onClose={() => setDel(null)} onSubmit={async () => { await deleteProgram(del.id); toast.success('Đã xoá'); done() }}><div>Xoá hẳn "{del.name}". Chương trình này chưa có trong kế hoạch nào và chưa có chi phí.</div></Modal>}
  </Body>
}

function StopForm({ p, onClose, onDone }) {
  const [f, setF] = useState({ reason: '', lesson: '' })
  return <Modal title={`Ngưng chương trình: ${p.name}`} submitText="Ngưng" ready={!!(f.reason.trim() && f.lesson.trim())} onClose={onClose} onSubmit={async () => { await updateProgram(p.id, { is_active: false, ...f }); toast.success('Đã ngưng, số cũ vẫn còn, bài học đã lưu'); await onDone() }}>
    <Field label="Lý do ngưng" need><input autoFocus className="kh-in" maxLength={300} placeholder="Ví dụ: Hết mùa, chuyển ngân sách sang trị nám" value={f.reason} onChange={e => setF({ ...f, reason: e.target.value })} /></Field>
    <Field label="Bài học rút ra" need help="Lưu ở Đo lường, Họp tuần, để chương trình sau dùng lại."><textarea rows={3} maxLength={1000} className="kh-in" placeholder="Điều gì ra khách tốt, điều gì lần sau không làm nữa" value={f.lesson} onChange={e => setF({ ...f, lesson: e.target.value })} /></Field></Modal>
}
