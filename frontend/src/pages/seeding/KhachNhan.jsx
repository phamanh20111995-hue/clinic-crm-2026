import { useCallback, useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { IconCopy } from '@tabler/icons-react'
import { actSeedChat, checkSeedPhone, createSeedLead, deleteSeedChat, getSeedChats, saveSeedChat } from '../../api/marketing2'
import { useCatalog, useSetting } from '../../store/configStore'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Body, Btn, Card, DataTable, Drawer, Empty, Failed, Field, Kanban, Kpis, Loading, Menu, Modal, Pick, Search, Seg, Tag, dm, showErr, useUrlState } from '../../components/khung'
import { copy, digits, plain } from '../cai-dat/nhansu/chung'
import { ProgramSelect } from '../marketing/phanphoi/SeedForms'
import { addDays, dmt, today } from '../marketing/viec/shared'
import { nf, pct } from '../marketing/ads'
import { useSeed } from './ctx'

const STEPS = [['moi', 'Mới nhắn', 'rd'], ['noi', 'Đang nói chuyện', 'bl'], ['xin', 'Đã xin số, chờ khách', 'wa'], ['co', 'Đã có số', 'ok'], ['bo', 'Không tiềm năng', '']]
const isOpen = c => ['moi', 'noi', 'xin'].includes(c.step)
const ago = at => { const m = Math.max(0, Math.round((Date.now() - new Date(at)) / 6e4)); return m < 60 ? `${m} phút` : m < 1440 ? `${Math.floor(m / 60)} giờ` : `${Math.floor(m / 1440)} ngày` }
const StepTag = ({ s }) => { const x = STEPS.find(i => i[0] === s); return <Tag plain tone={x[2]}>{x[1]}</Tag> }
const due = c => c.remind_at && isOpen(c) && new Date(c.remind_at) <= new Date()
const Remind = ({ c }) => (c.remind_at && isOpen(c) ? <b className={due(c) ? 'kh-bad' : ''}>{due(c) ? 'Đến giờ nhắn lại' : 'Nhắn lại'} {dmt(c.remind_at)}</b> : null)

export default function KhachNhan({ noNick, onNew }) {
  const { base, stamp, refresh, go } = useSeed(), t = useTimeRange('seed-nhan', { def: 'mo' }), { from, to } = t.params, wait = useSetting('mkt.seed_wait', 30)
  const [f, set] = useUrlState({ xem: 'kb', q: '', nick: '', ai: '', mo: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null)
  const load = useCallback(() => getSeedChats({ from, to }).then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [from, to])
  useEffect(() => { load(); const h = setInterval(load, 60000); return () => clearInterval(h) }, [load, stamp])
  const rows = useMemo(() => { const w = plain(f.q).split(' ').filter(Boolean); return (d?.results ?? []).filter(c => (!f.nick || c.account === +f.nick) && (!f.ai || c.user === +f.ai) && w.every(k => plain(`${c.name} ${c.text}`).includes(k))) }, [d, f.q, f.nick, f.ai])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const act = async (c, action, data, msg) => { await actSeedChat(c.id, action, data); toast.success(msg); refresh() }
  const quick = (c, action, msg) => act(c, action, {}, msg).catch(e => { showErr(e); refresh() }), open = type => c => () => setAsk({ type, c })
  const menu = c => !c.can_edit ? [['Xem chi tiết', () => set({ mo: String(c.id) })]] : [
    ['Xem chi tiết', () => set({ mo: String(c.id) })],
    c.step === 'moi' && ['Đã trả lời', () => quick(c, 'reply', 'Đã chuyển sang Đang nói chuyện')],
    isOpen(c) && ['Khách cho số, tạo khách', open('khach')(c)],
    isOpen(c) && c.step !== 'xin' && ['Đã xin số, chờ khách', open('asked')(c)],
    isOpen(c) && ['Hẹn nhắn lại', open('remind')(c)],
    isOpen(c) && base.doctors.length > 0 && ['Hỏi bác sĩ', open('ask')(c)],
    c.step !== 'co' && base.manage && ['Giao cho người khác', open('assign')(c)],
    c.step !== 'co' && ['Sửa', open('form')(c)],
    isOpen(c) && ['Không tiềm năng', open('drop')(c)],
    c.step === 'bo' && ['Mở lại', () => quick(c, 'reopen', 'Đã mở lại')],
    c.step !== 'co' && ['Xoá', open('del')(c)],
  ]
  const main = c => c.can_edit && isOpen(c) && (c.step === 'moi' ? <Btn s onClick={e => { e.stopPropagation(); quick(c, 'reply', 'Đã chuyển sang Đang nói chuyện') }}>Đã trả lời</Btn> : <Btn s p onClick={e => { e.stopPropagation(); setAsk({ type: 'khach', c }) }}>Có số, tạo khách</Btn>)
  const drop = (c, key) => {
    if (c.step === 'co') return toast.error('Khách đã sang Tele, không kéo lại được.')
    if (key === 'co') return isOpen(c) ? setAsk({ type: 'khach', c }) : toast.error('Mở lại trước rồi mới tạo khách.')
    if (key === 'bo') return setAsk({ type: 'drop', c })
    if (key === 'xin') return isOpen(c) ? setAsk({ type: 'asked', c }) : toast.error('Mở lại trước.')
    if (key === 'noi') return c.step === 'bo' ? quick(c, 'reopen', 'Đã mở lại') : c.step === 'moi' ? quick(c, 'reply', 'Đã chuyển sang Đang nói chuyện') : toast.error('Khách đã được xin số, không lùi lại.')
    toast.error('Khách đã trả lời rồi thì không về Mới nhắn được.')
  }
  const columns = [
    { key: 'name', label: 'Khách', lock: true, min: 140, render: c => <button type="button" className="kh-lnk" onClick={() => set({ mo: String(c.id) })}>{c.name}</button>, sort: c => c.name },
    { key: 'nick', label: 'Nick khách nhắn vào', min: 150, render: c => c.account_name, sort: c => c.account_name },
    { key: 'post', label: 'Từ bài', min: 170, render: c => c.post_title || <span className="kh-mu">Chưa rõ</span>, sort: c => c.post_title || null },
    { key: 'text', label: 'Khách hỏi', min: 200, render: c => c.text || '—' },
    { key: 'step', label: 'Bước', render: c => <StepTag s={c.step} />, sort: c => STEPS.findIndex(s => s[0] === c.step) },
    { key: 'remind', label: 'Nhắn lại', min: 150, render: c => (c.remind_at && isOpen(c) ? <Remind c={c} /> : '—'), sort: c => c.remind_at },
    base.all && { key: 'user', label: 'Người lo', min: 110, render: c => c.user_name || <span className="kh-bad">Chưa giao</span>, sort: c => c.user_name },
    { key: 'at', label: 'Ngày nhắn', render: c => dm(c.created_at), sort: c => c.created_at },
  ].filter(Boolean)
  const s = d.stats, cur = d.results.find(c => c.id === +f.mo)
  return <Body>
    <Kpis items={[{ label: 'Chưa trả lời', value: nf(s.new), tone: s.new ? 'rd' : '', sub: s.late > 0 && `${s.late} người chờ quá ${wait} phút` }, { label: 'Đang nói chuyện', value: nf(s.talk), tone: 'bl' }, { label: 'Cần nhắn lại hôm nay', value: nf(s.remind), tone: s.remind ? 'wa' : '' }, { label: 'Đã có số', value: nf(s.got), tone: 'ok' }, { label: 'Tỷ lệ xin được số', value: s.came ? `${pct(s.got, s.came)}%` : '—', sub: `Trên ${nf(s.came)} người nhắn` }]} />
    <div className="kh-fx">
      <Seg label="Cách xem" value={f.xem} onChange={xem => set({ xem })} options={[['kb', 'Kanban'], ['bang', 'Bảng chi tiết']]} />
      <Search value={f.q} onChange={q => set({ q })} placeholder="Tìm khách, nội dung" />
      {base.all && <Pick all="Mọi người" value={f.ai} onChange={ai => set({ ai })} options={base.people.map(p => [String(p.id), p.name])} />}
      <Pick all="Mọi nick" value={f.nick} onChange={nick => set({ nick })} options={base.accounts.filter(a => a.mine).map(a => [String(a.id), a.name])} />
      <TimeFilter t={t} />
    </div>
    {!d.results.length ? <Empty title={noNick ? 'Chưa có nick nào' : 'Chưa có khách nhắn trong khoảng này'}>{noNick ? (base.manage ? <Btn p onClick={() => go('nick')}>Thêm nick đầu tiên</Btn> : <span className="kh-mu">Nhờ Lead Seeding thêm nick và giao cho bạn.</span>) : base.work && <Btn p onClick={onNew}>Thêm khách nhắn</Btn>}</Empty>
      : f.xem === 'bang' ? <DataTable columns={columns} rows={rows} actions={c => <span style={{ display: 'inline-flex', gap: 4, alignItems: 'center' }}>{main(c)}<Menu label={`Thao tác ${c.name}`} items={menu(c)} /></span>} />
        : <Kanban columns={STEPS.map(([key, label, tone]) => ({ key, label, tone }))} items={rows} colOf={c => c.step} canDrag={c => c.can_edit && c.step !== 'co'} onDrop={drop} card={(c, drag) => {
          const old = c.step === 'moi' && (Date.now() - new Date(c.step_at)) / 6e4 > wait
          return <article key={c.id} className={`kh-kc${old || due(c) ? ' late' : ''}${drag['data-drag'] ? ' drag' : ''}`} tabIndex={0} onClick={() => set({ mo: String(c.id) })} onKeyDown={e => { if (e.key === 'Enter' && e.target === e.currentTarget) set({ mo: String(c.id) }) }} {...drag}>
            <Menu label={`Thao tác ${c.name}`} items={menu(c)} />
            <h4>{c.name}</h4><div><Tag plain tone="vi">{c.account_name}</Tag></div>
            {c.text && <div className="kh-sm" style={{ overflowWrap: 'anywhere' }}>{c.text}</div>}
            <div className="kh-mu kh-sm">{c.post_title ? `Từ bài: ${c.post_title}` : 'Chưa rõ từ bài nào'}</div>
            {c.asking && <div><Tag tone="wa">Đang chờ bác sĩ trả lời</Tag></div>}{!c.asking && isOpen(c) && c.asks.length > 0 && <div><Tag tone="ok">Bác sĩ đã trả lời</Tag></div>}
            {c.reason && <div className="kh-sm">{c.reason}</div>}{isOpen(c) && c.remind_at && <div className="kh-sm"><Remind c={c} /></div>}
            <div className="kh-kf">{c.step === 'moi' ? <Tag tone={old ? 'rd' : 'wa'}>Chờ {ago(c.step_at)}</Tag> : <span className="kh-mu kh-sm">{ago(c.step_at)} trước</span>}{base.all && <span className="kh-mu kh-sm">{c.user_name || <span className="kh-bad">Chưa giao</span>}</span>}</div>
            {main(c) && <div>{main(c)}</div>}
          </article> }} />}
    {cur && <ChatDrawer c={cur} actions={menu(cur).slice(1)} onClose={() => set({ mo: '' })} />}
    {ask?.type === 'khach' && <LeadForm chat={ask.c} onClose={() => setAsk(null)} />}
    {ask?.type === 'form' && <ChatForm c={ask.c} onClose={() => setAsk(null)} />}
    {['asked', 'remind', 'drop', 'assign', 'ask'].includes(ask?.type) && <Step key={ask.type} type={ask.type} c={ask.c} act={act} onClose={() => setAsk(null)} />}
    {ask?.type === 'del' && <Modal title={`Xoá "${ask.c.name}"?`} submitText="Xoá" danger onClose={() => setAsk(null)} onSubmit={async () => { await deleteSeedChat(ask.c.id); toast.success('Đã xoá'); set({ mo: '' }); refresh() }}><div>Chỉ xoá khi nhập nhầm. Khách không mua thì chọn Không tiềm năng để còn tính tỷ lệ.</div></Modal>}
  </Body>
}

function ChatDrawer({ c, actions, onClose }) {
  const rows = [['Nick', c.account_name], ['Từ bài', c.post_title || 'Chưa rõ'], ['Người lo', c.user_name || 'Chưa giao'], ['Ngày nhắn', dmt(c.created_at)], c.remind_at && isOpen(c) && ['Nhắn lại', <Remind key="r" c={c} />], c.reason && ['Lý do', c.reason], c.link && ['Hội thoại', <a key="l" href={c.link} target="_blank" rel="noreferrer" className="kh-lnk" style={{ color: 'var(--c1)', overflowWrap: 'anywhere' }}>Mở hội thoại</a>]].filter(Boolean)
  return <Drawer label={`Chi tiết ${c.name}`} onClose={onClose} head={<><h2>{c.name}</h2><StepTag s={c.step} /><span className="kh-r" /></>}>
    <div className="kh-stk">
      <div className="kh-fx">{actions.filter(Boolean).map(([l, fn]) => <Btn key={l} p={/tạo khách/.test(l)} d={['Xoá', 'Không tiềm năng'].includes(l)} onClick={fn}>{l}</Btn>)}</div>
      <Card title="Khách hỏi"><div className="kh-bd" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{c.text || <span className="kh-mu">Chưa ghi.</span>}</div></Card>
      {c.asks.length > 0 && <Card title="Hỏi bác sĩ">{c.asks.map(a => <div key={a.id} className="kh-row" style={{ alignItems: 'flex-start' }}><span className="g" style={{ minWidth: 0 }}><b style={{ overflowWrap: 'anywhere' }}>{a.text}</b><div style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{a.answer || <span className="kh-mu">{a.doctor} chưa trả lời</span>}</div><div className="kh-mu kh-sm">{a.doctor}, {dmt(a.answered_at ?? a.at)}</div></span>{a.answer && <Btn s onClick={() => copy(a.answer, 'Đã chép câu trả lời')}><IconCopy size={15} />Chép</Btn>}</div>)}</Card>}
      <Card title="Thông tin"><div className="kh-bd" style={{ display: 'grid', gridTemplateColumns: '110px 1fr', gap: '7px 12px' }}>{rows.map(([l, v]) => [<span key={l} className="kh-mu">{l}</span>, <span key={`${l}v`} style={{ minWidth: 0 }}>{v}</span>])}</div></Card>
    </div>
  </Drawer>
}

const SAY = { asked: ['Đã xin số', 'Đã xin số, chờ khách'], remind: ['Hẹn nhắn lại', 'Đã hẹn nhắn lại'], drop: ['Không tiềm năng', 'Đã chuyển sang Không tiềm năng'], assign: ['Giao cho người khác', 'Đã giao, báo người nhận'], ask: ['Hỏi bác sĩ', 'Đã gửi, bác sĩ trả lời thì chuông báo bạn'] }
function Step({ type, c, act, onClose }) {
  const { base } = useSeed(), after = useSetting('mkt.seed_follow', 2), reasons = useCatalog('mkt_seed_drop').filter(i => i.is_active)
  const [f, setF] = useState({ day: addDays(today(), after), time: '09:00', reason: '', user: c.user ?? '', doctor: base.doctors.length === 1 ? base.doctors[0].id : '', text: c.text }), set = v => setF(o => ({ ...o, ...v }))
  const time = ['asked', 'remind'].includes(type), at = time && f.day && f.time ? new Date(`${f.day}T${f.time}:00`) : null
  const ready = time ? !!at && at > new Date() : type === 'drop' ? !!f.reason : type === 'assign' ? !!f.user && +f.user !== c.user : !!(f.doctor && f.text.trim())
  const body = time ? { at: at?.toISOString() } : type === 'drop' ? { reason: f.reason } : type === 'assign' ? { user: +f.user } : { doctor: +f.doctor, text: f.text.trim() }
  return <Modal title={`${SAY[type][0]}: ${c.name}`} submitText={type === 'ask' ? 'Gửi bác sĩ' : type === 'assign' ? 'Giao' : 'Lưu'} danger={type === 'drop'} ready={ready} onClose={onClose} onSubmit={() => act(c, type, body, SAY[type][1])}>
    {time && <><div className="kh-g2"><Field label="Nhắn lại ngày" need><input type="date" className="kh-in" min={today()} value={f.day} onChange={e => set({ day: e.target.value })} /></Field><Field label="Giờ" need><input type="time" className="kh-in" value={f.time} onChange={e => set({ time: e.target.value })} /></Field></div><div className="kh-mu kh-sm">Tới giờ thì thẻ có vạch đỏ và số ở tab Khách nhắn tăng lên.</div></>}
    {type === 'drop' && <Field label="Lý do" need><select autoFocus className="kh-in" value={f.reason} onChange={e => set({ reason: e.target.value })}><option value="">Chọn lý do</option>{reasons.map(r => <option key={r.code} value={r.code}>{r.name}</option>)}</select></Field>}
    {type === 'assign' && <Field label="Người lo" need><select autoFocus className="kh-in" value={f.user} onChange={e => set({ user: e.target.value })}><option value="">Chọn người</option>{base.people.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field>}
    {type === 'ask' && <><Field label="Bác sĩ" need><select className="kh-in" value={f.doctor} onChange={e => set({ doctor: e.target.value })}><option value="">Chọn bác sĩ</option>{base.doctors.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></Field><Field label="Câu hỏi của khách" need><textarea rows={3} className="kh-in" maxLength={500} value={f.text} onChange={e => set({ text: e.target.value })} /></Field><div className="kh-note">Câu về bệnh, thuốc, liệu trình riêng của khách thì để bác sĩ trả lời, vì khách tin là đang nói chuyện với bác sĩ.</div></>}
  </Modal>
}

const NickSelect = ({ value, onChange, keep }) => { const { base } = useSeed(), list = base.accounts.filter(a => (a.is_active || a.id === keep) && (a.mine || a.id === keep || !base.accounts.some(x => x.mine && x.is_active))); return <select className="kh-in" value={value ?? ''} onChange={e => onChange(e.target.value ? +e.target.value : null)}><option value="">Chọn nick</option>{list.map(a => <option key={a.id} value={a.id}>{a.name}</option>)}</select> }
const PostSelect = ({ value, name, onChange }) => { const { base } = useSeed(); return <select className="kh-in" value={value ?? ''} onChange={e => onChange(e.target.value ? +e.target.value : null)}><option value="">Chưa rõ</option>{value && !base.posts.some(p => p.id === value) && <option value={value}>{name}</option>}{base.posts.map(p => <option key={p.id} value={p.id}>{p.title}, {p.group}</option>)}</select> }
const firstNick = base => { const m = base.accounts.filter(a => a.mine && a.is_active); return m.length === 1 ? m[0].id : null }

export function ChatForm({ c, onClose }) {
  const { base, refresh } = useSeed(), [f, setF] = useState({ name: c?.name ?? '', account: c?.account ?? firstNick(base), post: c?.post ?? null, text: c?.text ?? '', link: c?.link ?? '' }), set = v => setF(o => ({ ...o, ...v }))
  return <Modal title={c ? `Sửa: ${c.name}` : 'Thêm khách nhắn'} width={620} ready={!!(f.name.trim() && f.account)} onClose={onClose} onSubmit={async () => { await saveSeedChat(c?.id, f); toast.success(c ? 'Đã lưu' : 'Đã thêm khách nhắn'); refresh() }}>
    <div className="kh-g2"><Field label="Tên khách trên nick" need><input autoFocus className="kh-in" maxLength={100} value={f.name} onChange={e => set({ name: e.target.value })} /></Field><Field label="Nhắn vào nick" need><NickSelect value={f.account} keep={c?.account} onChange={account => set({ account })} /></Field></div>
    <Field label="Từ bài seeding" help="Không rõ thì để vậy, vẫn tính cho nick."><PostSelect value={f.post} name={c?.post_title} onChange={post => set({ post })} /></Field>
    <Field label="Khách hỏi gì"><textarea rows={3} className="kh-in" maxLength={500} value={f.text} onChange={e => set({ text: e.target.value })} /></Field>
    <Field label="Link hội thoại"><input className="kh-in" type="url" placeholder="https://" value={f.link} onChange={e => set({ link: e.target.value })} /></Field>
  </Modal>
}

export function LeadForm({ chat, onClose }) {
  const { base, refresh } = useSeed(), photo = useSetting('mkt.seed_photo', true)
  const [f, setF] = useState({ name: chat?.name ?? '', phone: '', account: chat?.account ?? firstNick(base), post: chat?.post ?? null, service: '', program: null, note: chat?.text ?? '' }), [files, setFiles] = useState([]), [old, setOld] = useState(null)
  const set = v => setF(o => ({ ...o, ...v })), raw = digits(f.phone), phone = raw.length === 11 && raw.startsWith('84') ? `0${raw.slice(2)}` : raw, good = /^0\d{9}$/.test(phone)
  useEffect(() => { setOld(null); if (!good) return; let on = true; checkSeedPhone(phone).then(r => on && setOld(r.data.exists ? r.data : null)).catch(() => {}); return () => { on = false } }, [phone, good])
  const save = async () => {
    const d = new FormData()
    Object.entries({ ...f, name: f.name.trim(), phone, chat: chat?.id }).forEach(([k, v]) => v && d.append(k, v)); files.forEach(x => d.append('images', x))
    const { data: r } = await createSeedLead(d)
    toast.success(r.new ? 'Đã tạo khách, vào hàng chờ của Tele' : r.counted ? 'Số đã có, từ nay tính cho seeding' : `Số đã có, đã ghi thêm lần nhắn này. Khách vẫn tính cho ${r.where}`)
    refresh()
  }
  return <Modal title={chat ? `Tạo khách: ${chat.name}` : 'Tạo khách'} width={700} submitText={old ? 'Ghi vào hồ sơ' : 'Lưu, giao Tele'} ready={!!(f.name.trim() && good && f.account)} onClose={onClose} onSubmit={save}>
    <div className="kh-g2 w"><Field label="Họ tên" need><input className="kh-in" maxLength={200} value={f.name} onChange={e => set({ name: e.target.value })} /></Field><Field label="Số điện thoại" need help={f.phone && !good ? 'Đủ 10 số, bắt đầu bằng 0.' : undefined}><input autoFocus className="kh-in" inputMode="tel" value={f.phone} onChange={e => set({ phone: e.target.value })} /></Field></div>
    {old && <div className="kh-note wa"><b>Số này đã có:</b> {old.name}, tạo ngày {dm(old.at)}, {old.status.toLowerCase()}{old.tele && `, Tele ${old.tele}`}, tính cho {old.where}. {old.credit ? `Số cũ quá ${old.days} ngày nên từ nay tính cho seeding.` : 'Khách vẫn tính cho nơi đó, lần này chỉ ghi thêm vào hồ sơ.'}</div>}
    <div className="kh-g2 w"><Field label="Nick khách nhắn vào" need><NickSelect value={f.account} keep={chat?.account} onChange={account => set({ account })} /></Field><Field label="Từ bài seeding"><PostSelect value={f.post} name={chat?.post_title} onChange={post => set({ post })} /></Field>
      <Field label="Dịch vụ quan tâm"><select className="kh-in" value={f.service} onChange={e => set({ service: e.target.value })}><option value="">Chưa rõ</option>{base.services.map(s => <option key={s.id} value={s.id}>{s.name}</option>)}</select></Field>
      <Field label="Chương trình" help="Để Tele nói đúng ưu đãi. Khách vẫn tính cho seeding."><ProgramSelect value={f.program} onChange={program => set({ program })} /></Field></div>
    <Field label="Ảnh tình trạng da" help={photo && !files.length ? 'Chưa có ảnh. Có ảnh thì Tele tư vấn dễ hơn, chưa có vẫn lưu được.' : 'Tối đa 6 ảnh.'}><input type="file" accept=".jpg,.jpeg,.png,.webp" multiple onChange={e => setFiles([...e.target.files])} /></Field>
    <Field label="Ghi chú cho Tele"><textarea rows={3} className="kh-in" maxLength={1000} value={f.note} onChange={e => set({ note: e.target.value })} /></Field>
  </Modal>
}
