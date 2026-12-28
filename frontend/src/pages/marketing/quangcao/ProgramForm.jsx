import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconTrash } from '@tabler/icons-react'
import { createProgram, getProgram, getPrograms, updateProgram } from '../../../api/marketing2'
import { getClinics } from '../../../api/clinics'
import { getServices } from '../../../api/letan'
import { useCan, useCatalog } from '../../../store/configStore'
import { Btn, Field, Modal, Seg, showErr } from '../../../components/khung'
import { EMPTY, TemplatePick, useTemplateTasks } from '../doluong/BoMau'
import { PeopleOptions } from '../viec/dialogs'
import { useMkt } from '../viec/shared'
import { NumIn, addMonth, monthName, nf, thisMonth, usePlatforms, vnd } from '../ads'

const H = ({ children, sub }) => <div style={{ borderTop: '1px solid var(--ln)', paddingTop: 14 }}><h3 style={{ fontWeight: 600, fontSize: 15 }}>{children}</h3>{sub && <div className="kh-mu kh-sm">{sub}</div>}</div>
const list = r => r.data.results ?? r.data

/** Thêm, sửa chương trình. inPlan: mở từ Kế hoạch tháng, phần theo tháng đã nằm ở bảng bên dưới nên bỏ. */
export function ProgramForm({ row, month, inPlan, onClose, onDone }) {
  const { depts, people, refresh } = useMkt(), items = useCatalog('mkt_program_info').filter(i => i.is_active || row?.info?.[i.code]), pf = usePlatforms()
  const [services, setServices] = useState([]), [clinics, setClinics] = useState([])
  const [f, setF] = useState(() => (row ? Object.fromEntries(['name', 'clinic', 'service', 'doctor', 'long_term', 'start', 'end', 'info'].map(k => [k, row[k]])) : { name: '', clinic: null, service: null, doctor: null, long_term: true, start: null, end: null, info: {} })), set = v => setF({ ...f, ...v })
  const now = thisMonth(), months = [0, 1, 2].map(n => addMonth(now, n)), [m, setM] = useState(month && months.includes(month) ? month : now)
  const first = pf.active[0]?.code, blank = { offer: '', condition: '', lines: first ? [{ platform: first, runner: null, budget: 0, leads: 0 }] : [] }
  const [run, setRun] = useState(null), [server, setServer] = useState(null)      // run: phần đã sửa tay, null là chưa động tới
  useEffect(() => { getServices().then(r => setServices(list(r))).catch(() => {}); getClinics().then(r => setClinics(list(r))) }, [])
  useEffect(() => { if (row && !inPlan) { setServer(null); getProgram(row.id, m).then(r => setServer(r.data)).catch(showErr) } }, [row, inPlan, m])
  // phần chung của cả tháng: trọng tâm, tỷ lệ. base là số đang có, com là phần sửa tay
  const [base, setBase] = useState(null), [com, setCom] = useState(null)
  useEffect(() => { if (inPlan) return undefined; let on = true; setBase(null); setCom(null); getPrograms(m).then(r => on && setBase(r.data.common ?? { focus: '', goal: {} })).catch(showErr); return () => { on = false } }, [inPlan, m])
  const all = com ?? { focus: base?.focus ?? '', goal: base?.goal ?? {} }, goal = k => v => setCom({ ...all, goal: { ...all.goal, [k]: v } })
  const cur = run ?? server?.run ?? blank, edit = v => setRun({ ...cur, ...v }), line = (n, v) => edit({ lines: cur.lines.map((l, k) => (k === n ? { ...l, ...v } : l)) })
  const free = pf.active.filter(p => !cur.lines.some(l => l.platform === p.code)), locked = server?.plan === 'pending' || !!base?.locked
  const doctors = depts.bs?.people ?? [], docs = row?.doctor && !doctors.some(d => d.id === row.doctor) ? [...doctors, people.find(p => p.id === row.doctor) ?? { id: row.doctor, name: row.doctor_name }] : doctors
  const lack = [!f.name.trim() && 'tên', !f.long_term && !(f.start && f.end) && 'ngày bắt đầu, kết thúc', f.start && f.end && f.end < f.start && 'ngày kết thúc sau ngày bắt đầu', ...items.filter(i => i.is_active && i.data.need && !f.info[i.code]?.trim()).map(i => i.name.toLowerCase())].filter(Boolean)
  const pick = (k, all, opts) => <select className="kh-in" value={f[k] ?? ''} onChange={e => set({ [k]: e.target.value ? +e.target.value : null })}><option value="">{all}</option>{opts.map(o => <option key={o.id} value={o.id}>{o.name}{o.unit_price ? ` (${vnd(o.unit_price)})` : ''}</option>)}</select>
  // việc nội dung tạo sẵn theo bộ mẫu
  const make = useCan()('mkt.create') && (!row || row.is_active), [mau, setMau] = useState(EMPTY), tasks = useTemplateTasks(mau, services.find(s => s.id === f.service)?.name || f.name.trim())
  const submit = async () => {
    const body = { ...f, ...(tasks.picked.length > 0 && { tasks: tasks.body }), end: f.long_term ? null : f.end, ...((run || com) && !locked && { run: { month: m, ...cur, ...(com && { common: com }) } }) }
    const r = await (row ? updateProgram(row.id, body) : createProgram(body))
    toast.success(`${row ? 'Đã lưu' : `Đã thêm "${r.data.name}"`}${body.run ? `, phần theo tháng nằm trong bản nháp kế hoạch ${monthName(m)}` : ''}${r.data.made ? `, tạo ${r.data.made} việc nội dung` : ''}`)
    refresh()                                            // ô chọn chương trình ở form việc có ngay
    await onDone(r.data, body.run && m)
  }
  return <Modal width={820} title={row ? 'Sửa chương trình' : 'Thêm chương trình'} submitText={row ? 'Lưu' : 'Thêm'} ready={!lack.length && tasks.ok} extra={lack.length > 0 && <span className="kh-mu kh-sm" style={{ marginRight: 'auto' }}>Còn thiếu: {lack.join(', ')}</span>} onClose={onClose} onSubmit={submit}>
    <Field label="Tên chương trình" need><input autoFocus className="kh-in" maxLength={100} placeholder="Ví dụ: Sẹo BS Kiên" value={f.name} onChange={e => set({ name: e.target.value })} /></Field>
    <div className="kh-g2">
      <Field label="Dịch vụ">{pick('service', 'Không gắn', services)}</Field>
      <Field label="Bác sĩ">{pick('doctor', 'Không gắn', docs)}</Field>
      <Field label="Cơ sở">{pick('clinic', 'Mọi cơ sở', clinics)}</Field>
    </div>
    <div className="kh-g2">
      <div className="kh-f"><span>Kiểu chạy</span><Seg label="Kiểu chạy" value={f.long_term ? 'dai' : 'mua'} onChange={v => set({ long_term: v === 'dai' })} options={[['dai', 'Lâu dài'], ['mua', 'Theo mùa']]} /><small>{f.long_term ? 'Tháng sau tự chép sang kế hoạch mới.' : 'Hết ngày là dừng, không chép sang tháng sau.'}</small></div>
      <Field label="Từ ngày" need={!f.long_term}><input type="date" className="kh-in" value={f.start ?? ''} onChange={e => set({ start: e.target.value || null })} /></Field>
      {!f.long_term && <Field label="Đến ngày" need><input type="date" className="kh-in" min={f.start ?? undefined} value={f.end ?? ''} onChange={e => set({ end: e.target.value || null })} /></Field>}
    </div>
    {items.length > 0 && <><H sub="Để Content, Tele, Sale nói giống nhau. Thêm, bớt mục trong Cài đặt.">Thông tin chương trình</H>
      <div className="kh-g2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))' }}>{items.map(i => <Field key={i.code} label={i.name} need={i.data.need}><textarea rows={2} maxLength={2000} className="kh-in" value={f.info[i.code] ?? ''} onChange={e => set({ info: { ...f.info, [i.code]: e.target.value } })} /></Field>)}</div></>}
    {!inPlan && (!row || row.is_active) && <><H sub={locked ? undefined : `Lưu thì ghi vào bản nháp kế hoạch ${monthName(m)}, duyệt xong mới chạy. Chưa chạy thì để nguyên.`}>Ưu đãi, ngân sách theo tháng</H>
      <Field label="Tháng"><select className="kh-in" style={{ width: 180 }} value={m} onChange={e => setM(e.target.value)}>{months.map(x => <option key={x} value={x}>{monthName(x)[0].toUpperCase() + monthName(x).slice(1)}</option>)}</select></Field>
      {row && !(server && base) ? <div className="kh-mu">Đang tải…</div> : locked ? <div className="kh-note wa">Kế hoạch {monthName(m)} đang chờ duyệt nên chưa sửa được phần này. Vào Kế hoạch tháng bấm Rút về sửa.</div> : <>
        <div className="kh-g2"><Field label="Ưu đãi, quà tặng"><input className="kh-in" maxLength={200} placeholder="Ví dụ: Tặng 1 buổi chiếu đèn" value={cur.offer} onChange={e => edit({ offer: e.target.value })} /></Field><Field label="Điều kiện"><input className="kh-in" maxLength={200} placeholder="Ví dụ: Đơn từ 10 buổi" value={cur.condition} onChange={e => edit({ condition: e.target.value })} /></Field></div>
        <div style={{ minWidth: 0 }}><div style={{ overflowX: 'auto', overflowY: 'hidden' }}><table style={{ width: '100%', minWidth: 560 }}><thead><tr style={{ textAlign: 'left' }}>{['Nền tảng', 'Người chạy', 'Ngân sách (đ)', 'Số SĐT cần ra', ''].map(h => <th key={h} style={{ fontWeight: 500, padding: '0 8px 6px 0' }}>{h}</th>)}</tr></thead><tbody>{cur.lines.map((l, n) => <tr key={l.platform}>
          <td style={{ padding: '0 8px 8px 0' }}><select className="kh-in" style={{ height: 30 }} aria-label={`Nền tảng ${n + 1}`} value={l.platform} onChange={e => line(n, { platform: e.target.value })}>{[{ code: l.platform, name: pf.name(l.platform) }, ...free].map(p => <option key={p.code} value={p.code}>{p.name}</option>)}</select></td>
          <td style={{ padding: '0 8px 8px 0' }}><select className="kh-in" style={{ height: 30 }} aria-label={`Người chạy ${pf.name(l.platform)}`} value={l.runner ?? ''} onChange={e => line(n, { runner: e.target.value ? +e.target.value : null })}><PeopleOptions dept="ads" /></select></td>
          <td style={{ padding: '0 8px 8px 0' }}><NumIn label={`Ngân sách ${pf.name(l.platform)}`} value={l.budget} onChange={budget => line(n, { budget })} /></td>
          <td style={{ padding: '0 8px 8px 0' }}><NumIn width={80} max={100000} label={`Số SĐT ${pf.name(l.platform)}`} value={l.leads} onChange={leads => line(n, { leads })} />{l.budget > 0 && l.leads > 0 && <span className="kh-mu kh-sm"> {nf(Math.round(l.budget / l.leads))}đ mỗi SĐT</span>}</td>
          <td style={{ paddingBottom: 8 }}>{cur.lines.length > 1 && <button type="button" className="kh-ic" aria-label={`Bỏ ${pf.name(l.platform)}`} onClick={() => edit({ lines: cur.lines.filter((_, k) => k !== n) })}><IconTrash size={16} /></button>}</td></tr>)}</tbody></table></div>
          {free.length > 0 && <Btn s onClick={() => edit({ lines: [...cur.lines, { platform: free[0].code, runner: null, budget: 0, leads: 0 }] })}>Thêm nền tảng</Btn>}</div>
        {base && <><H sub={`Dùng chung cho mọi chương trình của ${monthName(m)}, điền một lần. Đủ các ô có dấu sao thì mới gửi duyệt kế hoạch được.`}>Trọng tâm, mục tiêu cả tháng</H>
        <Field label="Trọng tâm tháng và lý do" need><textarea rows={2} maxLength={3000} className="kh-in" placeholder="Tháng này đẩy dịch vụ nào, vì sao" value={all.focus} onChange={e => setCom({ ...all, focus: e.target.value })} /></Field>
        <div className="kh-g2" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))' }}>
          {[['arrive', 'Có số thì đến (%)', 1], ['close', 'Đến thì mua (%)', 1], ['aov', 'Trung bình mỗi đơn (đ)', 1], ['msg', 'Nhắn tin thì để lại số (%)'], ['book', 'Có số thì đặt lịch (%)']].map(([k, l, need]) => <Field key={k} label={l} need={!!need}><NumIn width="100%" max={k === 'aov' ? undefined : 100} label={l} value={all.goal[k]} onChange={goal(k)} /></Field>)}</div></>}</>}</>}
    {make && tasks.tpls.length > 0 && <><H sub={row ? 'Tạo thêm việc cho chương trình này. Việc đã có giữ nguyên.' : 'Lưu xong thì các việc này nằm ở Sản xuất, Công việc. Không cần thì để Không tạo sẵn.'}>Việc nội dung theo bộ mẫu</H><TemplatePick v={mau} set={v => setMau({ ...mau, ...v })} t={tasks} /></>}
  </Modal>
}

/** Người lập cũng là người duyệt cuối: gửi là chạy luôn nên hỏi lại một lần. */
export const SendPlan = ({ month, budget, leads, onClose, onSend }) => <Modal title={`Duyệt kế hoạch ${monthName(month)}?`} submitText="Duyệt" onClose={onClose} onSubmit={onSend}>
  <div>Bạn là người duyệt cuối nên gửi là <b>duyệt luôn</b>: ngân sách quảng cáo <b>{vnd(budget)}</b>, mục tiêu <b>{nf(leads)} SĐT</b>.</div><div className="kh-note">Duyệt rồi muốn đổi thì bấm Đề xuất thay đổi ở Kế hoạch tháng. Bản đã duyệt không xoá được.</div></Modal>
