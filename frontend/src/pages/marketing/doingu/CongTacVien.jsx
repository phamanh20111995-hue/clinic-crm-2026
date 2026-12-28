import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconPlus } from '@tabler/icons-react'
import { actHire, deleteFreelancer, getFreelancers, saveFreelancer, saveHire } from '../../../api/marketing2'
import { Body, Btn, Card, Check, Failed, Field, HeadActions, Loading, Menu, Modal, Tag, dm, showErr, useUrlState } from '../../../components/khung'
import { NumIn, vnd } from '../ads'
import { Table } from '../quangcao/theodoi'
import { addDays, today, useMkt } from '../viec/shared'
import '../quangcao/theodoi.css'

const rate = p => (p.rate ? `${vnd(p.rate)}${p.unit && ` ${p.unit}`}` : p.unit || '—')

export default function CongTacVien() {
  const m = useMkt(), [f, set] = useUrlState({ huy: '', ngung: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null)
  const load = useCallback(() => getFreelancers().then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [])
  useEffect(() => { load() }, [load, m.stamp])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const done = msg => { toast.success(msg); m.refresh(); return load() }, close = () => setAsk(null), edit = d.can_edit
  const people = d.people.filter(p => f.ngung || p.is_active), hires = d.hires.filter(h => f.huy || h.status !== 'huy'), off = d.people.length - d.people.filter(p => p.is_active).length, cancelled = d.hires.some(h => h.status === 'huy')
  return <Body>
    {edit && <HeadActions><Btn onClick={() => setAsk({ type: 'person' })}><IconPlus size={16} />Thêm cộng tác viên</Btn><Btn p disabled={!d.people.some(p => p.is_active)} title={d.people.some(p => p.is_active) ? undefined : 'Thêm cộng tác viên trước'} onClick={() => setAsk({ type: 'hire' })}><IconPlus size={16} />Giao việc</Btn></HeadActions>}
    <Card title="Cộng tác viên" extra={off > 0 && <span className="kh-r"><Check checked={f.ngung} onChange={v => set({ ngung: v ? '1' : '' })}>Hiện người đã ngừng</Check></span>}>
      <Table cols={[['Tên'], ['Chuyên môn'], edit && ['Đơn giá'], ['Việc đang làm'], edit && ['']]}>{people.map(p => <tr key={p.id} style={p.is_active ? undefined : { opacity: .55 }}><td><b>{p.name}</b>{p.phone && <div className="kh-mu kh-sm">{p.phone}</div>}</td><td>{p.skills || '—'}</td>{edit && <td>{rate(p)}</td>}
        <td>{p.jobs.length ? p.jobs.map(j => <div key={j.id}>{j.task ? <button type="button" className="kh-lnk" onClick={() => m.show(j.task)}>{j.title}</button> : j.title}</div>) : '—'}</td>
        {edit && <td className="n"><Menu label={`Thao tác ${p.name}`} items={[p.is_active && ['Giao việc', () => setAsk({ type: 'hire', person: p.id })], ['Sửa', () => setAsk({ type: 'person', p })], p.contract && ['Mở hợp đồng', () => window.open(p.contract, '_blank', 'noopener')], [p.is_active ? 'Ngừng dùng' : 'Dùng lại', () => saveFreelancer(p.id, { is_active: !p.is_active }).then(() => done(p.is_active ? 'Đã ngừng dùng' : 'Đã dùng lại')).catch(showErr)], !p.used && ['Xoá', () => setAsk({ type: 'del', p })]]} /></td>}</tr>)}
        {!people.length && <tr><td colSpan={5} className="kh-mu">Chưa có cộng tác viên nào.</td></tr>}</Table></Card>
    <Card title="Tiền công" extra={cancelled && <span className="kh-r"><Check checked={f.huy} onChange={v => set({ huy: v ? '1' : '' })}>Hiện việc đã huỷ</Check></span>}>
      <Table cols={[['Người'], ['Việc'], ['Hạn nộp'], edit && ['Số tiền', 1], ['Trạng thái'], edit && ['']]}>{hires.map(h => <tr key={h.id}><td>{h.name}</td><td style={{ minWidth: 200 }}>{h.task ? <button type="button" className="kh-lnk" onClick={() => m.show(h.task)}>{h.title}</button> : h.title}{h.link && <div className="kh-sm"><a href={h.link} target="_blank" rel="noreferrer" className="kh-lnk" style={{ color: 'var(--c1)' }}>Xem sản phẩm</a></div>}{h.note && <div className="kh-mu kh-sm">{h.note}</div>}</td><td>{dm(h.due)}</td>{edit && <td className="n">{vnd(h.amount)}</td>}
        <td><Tag tone={h.tone}>{h.label}</Tag>{h.expense && <div className="kh-mu kh-sm">{h.expense}</div>}</td>
        {edit && <td className="n" style={{ whiteSpace: 'nowrap' }}><HireActions h={h} open={setAsk} /></td>}</tr>)}{!hires.length && <tr><td colSpan={6} className="kh-mu">Chưa giao việc nào cho cộng tác viên.</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">Nghiệm thu xong tự tạo đề xuất chi loại Marketing, đi theo Luồng duyệt chung rồi kế toán chi.</div></Card>
    {ask?.type === 'person' && <PersonForm p={ask.p} onClose={close} onDone={done} />}
    {ask?.type === 'del' && <Modal title={`Xoá "${ask.p.name}"?`} submitText="Xoá" danger onClose={close} onSubmit={async () => { await deleteFreelancer(ask.p.id); await done('Đã xoá') }}><div>Xoá hẳn khỏi danh sách, không lấy lại được.</div></Modal>}
    <HireAsk ask={ask} d={d} onClose={close} onDone={done} />
  </Body>
}

export function HireActions({ h, open }) {
  const main = h.status === 'lam' ? ['Đã nộp', 'sent'] : h.status === 'nop' ? ['Nghiệm thu, tạo đề xuất chi', 'accept'] : h.unpaid ? ['Tạo lại đề xuất chi', 'expense'] : null
  return <span style={{ display: 'inline-flex', gap: 4, alignItems: 'center' }}>{main && <Btn s onClick={() => open({ type: main[1], h })}>{main[0]}</Btn>}
    {['lam', 'nop'].includes(h.status) && <Menu label={`Thao tác ${h.title}`} items={[['Sửa', () => open({ type: 'hire', h })], h.status === 'nop' && ['Yêu cầu làm lại', () => open({ type: 'redo', h })], ['Huỷ việc', () => open({ type: 'cancel', h })]]} />}</span>
}

/** Mọi hộp thoại của việc thuê ngoài, dùng ở màn Freelancer và trong chi tiết việc. */
export function HireAsk({ ask, d, onClose, onDone }) {
  if (ask?.type === 'hire') return <HireForm h={ask.h} person={ask.person} task={ask.task} d={d} onClose={onClose} onDone={onDone} />
  return ['sent', 'accept', 'expense', 'redo', 'cancel'].includes(ask?.type) ? <Step key={ask.type} type={ask.type} h={ask.h} onClose={onClose} onDone={onDone} /> : null
}

const STEP = { sent: ['Đã nộp', 'Đã nộp', 'Đã ghi nhận, chờ nghiệm thu'], accept: ['Nghiệm thu', 'Nghiệm thu, tạo đề xuất chi', 'Đã nghiệm thu, tạo đề xuất chi'], expense: ['Tạo lại đề xuất chi', 'Tạo đề xuất chi', 'Đã tạo đề xuất chi'], redo: ['Yêu cầu làm lại', 'Yêu cầu làm lại', 'Đã chuyển về Đang làm'], cancel: ['Huỷ việc', 'Huỷ việc', 'Đã huỷ việc'] }
function Step({ type, h, onClose, onDone }) {
  const [link, setLink] = useState(h.link), [amount, setAmount] = useState(h.amount), [note, setNote] = useState(''), [title, btn, msg] = STEP[type], why = ['redo', 'cancel'].includes(type)
  return <Modal title={`${title}: ${h.title}`} submitText={btn} danger={type === 'cancel'} ready={why ? !!note.trim() : type !== 'accept' || amount > 0} onClose={onClose} onSubmit={async () => { await actHire(h.id, type, type === 'sent' ? { link } : type === 'accept' ? { amount, note: note.trim() } : why ? { note: note.trim() } : {}); await onDone(msg) }}>
    {type === 'sent' && <Field label="Link sản phẩm" help="Có thể để trống nếu đã nộp trong việc nội dung."><input autoFocus className="kh-in" type="url" placeholder="https://drive.google.com/..." value={link} onChange={e => setLink(e.target.value)} /></Field>}
    {type === 'accept' && <><div>{h.name}, hạn nộp {dm(h.due)}.{h.link && <> <a href={h.link} target="_blank" rel="noreferrer" className="kh-lnk" style={{ color: 'var(--c1)' }}>Xem sản phẩm</a></>}</div><Field label="Tiền công" need help={amount !== h.amount ? `Lúc giao ghi ${vnd(h.amount)}` : undefined}><NumIn label="Tiền công" width="100%" value={amount} onChange={setAmount} /></Field><Field label="Ghi chú"><input className="kh-in" maxLength={300} value={note} onChange={e => setNote(e.target.value)} /></Field><div className="kh-note">Bấm xong thì có đề xuất chi, đi theo Luồng duyệt chung. Không sửa lại được số tiền.</div></>}
    {type === 'expense' && <div>Đề xuất cũ đã bị từ chối hoặc đã xoá. Tạo đề xuất mới {vnd(h.amount)} cho {h.name}?</div>}
    {why && <Field label={type === 'redo' ? 'Cần sửa gì' : 'Lý do'} need><textarea autoFocus rows={3} className="kh-in" maxLength={300} value={note} onChange={e => setNote(e.target.value)} /></Field>}
  </Modal>
}

function HireForm({ h, person, task, d, onClose, onDone }) {
  const [f, setF] = useState(() => { const p = d.people.find(x => x.id === person), t = d.tasks.find(x => x.id === task); return { freelancer: h?.freelancer ?? person ?? null, task: h?.task ?? task ?? null, title: h?.title ?? t?.title ?? '', amount: h?.amount ?? p?.rate ?? 0, due: h?.due ?? t?.due ?? addDays(today(), 7), note: h?.note ?? '' } })
  const set = v => setF(o => ({ ...o, ...v })), who = d.people.find(p => p.id === f.freelancer), list = d.people.filter(p => p.is_active || p.id === f.freelancer)
  return <Modal title={h ? 'Sửa việc cộng tác viên' : 'Giao việc cho cộng tác viên'} width={640} submitText={h ? 'Lưu' : 'Giao việc'} ready={!!(f.freelancer && f.title.trim() && f.amount > 0 && f.due)} onClose={onClose} onSubmit={async () => { await saveHire(h?.id, { ...f, title: f.title.trim() }); await onDone(h ? 'Đã lưu' : 'Đã giao việc') }}>
    <Field label="Cộng tác viên" need><select className="kh-in" value={f.freelancer ?? ''} onChange={e => { const p = d.people.find(x => x.id === +e.target.value); set({ freelancer: p?.id ?? null, ...(p && (!f.amount || f.amount === who?.rate) && { amount: p.rate }) }) }}><option value="">Chọn người</option>{list.map(p => <option key={p.id} value={p.id}>{p.name}{p.skills && `, ${p.skills}`}</option>)}</select></Field>
    <Field label="Thuộc việc nội dung" help="Chọn thì việc này hiện trong chi tiết của bài."><select className="kh-in" value={f.task ?? ''} onChange={e => { const t = d.tasks.find(x => x.id === +e.target.value); set({ task: t?.id ?? null, ...(t && !f.title.trim() && { title: t.title }) }) }}><option value="">Không thuộc việc nào</option>{h?.task && !d.tasks.some(t => t.id === h.task) && <option value={h.task}>{h.task_title}</option>}{d.tasks.map(t => <option key={t.id} value={t.id}>{t.title}</option>)}</select></Field>
    <Field label="Việc cần làm" need><input className="kh-in" maxLength={200} placeholder="Ví dụ: dựng video 60 giây" value={f.title} onChange={e => set({ title: e.target.value })} /></Field>
    <div className="kh-g2"><Field label="Tiền công" need help={who?.rate ? `Đơn giá: ${rate(who)}` : undefined}><NumIn label="Tiền công" width="100%" value={f.amount} onChange={amount => set({ amount })} /></Field><Field label="Hạn nộp" need><input type="date" className="kh-in" value={f.due} onChange={e => set({ due: e.target.value })} /></Field></div>
    <Field label="Ghi chú"><textarea rows={2} className="kh-in" maxLength={300} value={f.note} onChange={e => set({ note: e.target.value })} /></Field>
  </Modal>
}

function PersonForm({ p, onClose, onDone }) {
  const [f, setF] = useState(Object.fromEntries(['name', 'phone', 'skills', 'unit', 'payee_name', 'payee_account', 'payee_bank', 'contract', 'note'].map(k => [k, p?.[k] ?? '']).concat([['rate', p?.rate ?? 0]])))
  const set = v => setF(o => ({ ...o, ...v })), box = (k, label, max, rest) => <Field label={label} help={rest?.help}><input className="kh-in" maxLength={max} placeholder={rest?.ph} value={f[k]} onChange={e => set({ [k]: e.target.value })} /></Field>
  return <Modal title={p ? `Sửa: ${p.name}` : 'Thêm cộng tác viên'} width={680} ready={!!f.name.trim()} onClose={onClose} onSubmit={async () => { await saveFreelancer(p?.id, f); await onDone(p ? 'Đã lưu' : 'Đã thêm cộng tác viên') }}>
    <div className="kh-g2 w"><Field label="Tên" need><input autoFocus className="kh-in" maxLength={100} value={f.name} onChange={e => set({ name: e.target.value })} /></Field>{box('phone', 'Điện thoại', 20)}</div>
    {box('skills', 'Chuyên môn', 200, { ph: 'Ví dụ: quay phim, dựng phim' })}
    <div className="kh-g2 w"><Field label="Đơn giá"><NumIn label="Đơn giá" width="100%" value={f.rate} onChange={v => set({ rate: v })} /></Field>{box('unit', 'Tính theo', 40, { ph: 'Ví dụ: mỗi video, mỗi bài' })}</div>
    <div className="kh-stk"><div><b>Nhận tiền</b> <span className="kh-mu kh-sm">Tự điền vào đề xuất chi. Trống số tài khoản thì chi tiền mặt.</span></div><div className="kh-g2 w">{box('payee_name', 'Người nhận', 200, { ph: 'Trống là chính người này' })}{box('payee_bank', 'Ngân hàng', 120)}{box('payee_account', 'Số tài khoản', 50)}{box('contract', 'Link hợp đồng', 500, { ph: 'https://' })}</div></div>
    {box('note', 'Ghi chú', 300)}
  </Modal>
}
