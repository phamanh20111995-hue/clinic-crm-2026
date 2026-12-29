import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { getUsersLite } from '../../../api/cauhinh'
import { deleteHoliday, getHolidays, previewHoliday, saveHoliday } from '../../../api/don'
import { Btn, Check, Empty, Failed, Field, Loading, Menu, Modal, Pick, Seg, Tag, dm } from '../../../components/khung'
import { useCatalog, useSetting } from '../../../store/configStore'
import { Hoi, dmy, iso, thu, useLate } from './chung'

const PART = [['ca', 'Cả ngày'], ['sang', 'Buổi sáng'], ['chieu', 'Buổi chiều']], len = r => Math.round((new Date(r.end) - new Date(r.start)) / 864e5) + 1
const span = r => (r.start === r.end ? `${thu(r.start)} ${dmy(r.start)}` : `${dm(r.start)} đến ${dmy(r.end)}`)

export default function NgayNghi({ clinics, clinic, onChanged }) {
  const [d, setD] = useState(null), [failed, setFailed] = useState(false), [when, setWhen] = useState('toi'), [form, setForm] = useState(null), [del, setDel] = useState(null), now = iso(new Date())
  const load = useCallback(() => getHolidays().then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [])
  useEffect(() => { load() }, [load])
  if (!d) return failed ? <Failed onRetry={load} /> : <Loading />
  const rows = d.rows.filter(r => (when === 'het' || (when === 'toi' ? r.end >= now : r.end < now)) && (!clinic || !r.clinics.length || r.clinics.includes(clinic))).sort((a, b) => (a.start < b.start ? -1 : 1)), done = () => { load(); onChanged?.() }
  return <>
    <div className="kh-fx"><Pick label="Thời gian" value={when} onChange={setWhen} options={[['toi', 'Sắp tới'], ['qua', 'Đã qua'], ['het', 'Tất cả']]} />{d.can_add && <span className="kh-r"><Btn onClick={() => setForm({})}>+ Thêm ngày nghỉ</Btn></span>}</div>
    <div className="kh-lst kh-fill"><div className="kh-tw"><table><thead><tr><th>Tên</th><th>Thời gian</th><th>Áp cho</th><th className="n">Số người</th><th>Lịch hẹn</th><th className="act" aria-label="Thao tác" /></tr></thead>
      <tbody>{rows.map(r => <tr key={r.id}><td><b>{r.name}</b> {r.kind === 'bu' && <Tag tone="vi" plain>Đi làm bù</Tag>}</td><td style={{ whiteSpace: 'nowrap' }}>{span(r)}<div className="kh-mu kh-sm">{len(r)} ngày{r.part !== 'ca' ? `, ${PART.find(p => p[0] === r.part)[1].toLowerCase()}` : ''}</div></td><td>{r.where}{r.minus.length > 0 && <div className="kh-mu kh-sm">trừ {r.minus.length} người {r.kind === 'bu' ? 'không phải đi' : 'vẫn đi làm'}</div>}</td>
        <td className="n" title={r.people.join(', ')}>{r.people.length}</td><td>{r.closed ? <Tag tone="rd" plain>Đóng cửa</Tag> : <span className="kh-mu">Vẫn nhận khách</span>}</td>
        <td className="act">{r.can_edit && <Menu label={`Thao tác ${r.name}`} items={[['Sửa', () => setForm(r)], ['Chép thành dòng mới', () => setForm({ ...r, id: null, name: `${r.name} (bản chép)` })], ['Xoá', () => setDel(r)]]} />}</td></tr>)}</tbody></table>
      {!rows.length && <Empty title="Chưa có ngày nghỉ nào">{d.can_add && <span>Có lịch lúc nào thì thêm lúc đó.</span>}</Empty>}</div>
      <div className="kh-pag kh-mu kh-sm">Ngày nghỉ cố định trong tuần đặt ở Cài đặt, Ca làm, tính công. Một ngày vừa nghỉ vừa đi làm bù thì tính là đi làm.{d.clinics && d.can_add && ' Bạn chỉ thêm, sửa ngày nghỉ của cơ sở mình.'}</div></div>
    {form && <Form row={form} clinics={clinics} own={d.clinics} onClose={() => setForm(null)} onDone={done} />}
    {del && <Hoi title={`Xoá "${del.name}"?`} text="Hạn việc và lịch hẹn không tính ngày nghỉ này nữa. Hạn đã xếp trước đó giữ nguyên." submitText="Xoá" danger onClose={() => setDel(null)} onSubmit={() => deleteHoliday(del.id).then(() => { toast.success('Đã xoá'); done() })} />}
  </>
}

const Chips = ({ list, value, onChange }) => <div className="kh-fx" style={{ gap: 5 }}>{list.map(([k, l]) => { const on = value.includes(k); return <Btn s key={k} aria-pressed={on} className={on ? 'cc' : ''} onClick={() => onChange(on ? value.filter(x => x !== k) : [...value, k])}>{l}</Btn> })}</div>
function People({ label, users, value, onChange }) {
  const name = id => users.find(u => u.id === id)?.display_name ?? 'Người đã nghỉ'
  return <div className="kh-fx" style={{ gap: 5 }}>{value.map(id => <span className="kh-tag" key={id}>{name(id)}<button type="button" className="d-bo" aria-label={`Bỏ ${name(id)}`} onClick={() => onChange(value.filter(x => x !== id))}>✕</button></span>)}
    <select className="kh-in w0" aria-label={label} value="" onChange={e => e.target.value && onChange([...value, Number(e.target.value)])}><option value="">+ Chọn người</option>{users.filter(u => !value.includes(u.id)).map(u => <option key={u.id} value={u.id}>{u.display_name}</option>)}</select></div>
}

/** own: danh sách cơ sở được sửa, null là mọi cơ sở. */
function Form({ row, clinics, own, onClose, onDone }) {
  const [users, setUsers] = useState([]), groups = useSetting('work.groups', []), depts = useCatalog('work_dept').filter(d => d.is_active || row.depts?.includes(d.code)), mine = own ? clinics.filter(c => own.includes(c.id)) : clinics
  const [f, setF] = useState({ kind: row.kind ?? 'nghi', name: row.name ?? '', start: row.start ?? '', end: row.end ?? '', part: row.part ?? 'ca', clinics: row.clinics ?? (own ?? []), depts: row.depts ?? [], everyone: row.everyone ?? false, add: row.add ?? [], minus: row.minus ?? [], closed: row.closed ?? !!own }), [replan, setReplan] = useState(true)
  const set = v => setF(x => ({ ...x, ...v })), off = f.kind === 'nghi', valid = f.start && f.end && f.start <= f.end, who = f.clinics.length || f.depts.length || f.everyone || f.add.length
  useEffect(() => { getUsersLite().then(r => setUsers(r.data?.results ?? r.data ?? [])).catch(() => {}) }, [])
  const p = useLate(() => valid && who && previewHoliday({ ...f, id: row.id ?? undefined }), [JSON.stringify(f)])
  const save = async () => { const { data } = await saveHoliday(row.id, { ...f, replan }), x = data.done; toast.success(['Đã lưu', x.tasks && `xếp lại hạn ${x.tasks} việc`, x.appts && `chuyển ${x.appts} lịch hẹn cho CSKH gọi dời`].filter(Boolean).join(', ')); onDone() }
  return <Modal width={700} title={row.id ? 'Sửa ngày nghỉ chung' : 'Thêm ngày nghỉ chung'} onClose={onClose} onSubmit={save} ready={!!(f.name.trim() && valid && who && p?.people.length)}>
    <div className="kh-f"><span>Loại</span><div><Seg label="Loại" value={f.kind} onChange={kind => set({ kind, ...(kind === 'bu' && { closed: false }) })} options={[['nghi', 'Nghỉ'], ['bu', 'Đi làm bù']]} /></div></div>
    <Field label="Tên" need><input className="kh-in" maxLength={100} placeholder="Ví dụ: Nghỉ Tết, bảo trì điện" value={f.name} onChange={e => set({ name: e.target.value })} /></Field>
    <div className="d-g3"><Field label="Từ ngày" need><input type="date" className="kh-in" value={f.start} onChange={e => set({ start: e.target.value, ...((!f.end || f.end < e.target.value) && { end: e.target.value }) })} /></Field><Field label="Đến ngày" need><input type="date" className="kh-in" min={f.start} value={f.end} onChange={e => set({ end: e.target.value })} /></Field>
      <Field label="Buổi"><select className="kh-in" value={f.part} onChange={e => set({ part: e.target.value })}>{PART.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></Field></div>
    {!own && <div className="kh-f"><span>Chọn nhanh</span><div className="kh-fx" style={{ gap: 5 }}><Btn s className={f.everyone ? 'cc' : ''} onClick={() => set({ everyone: true, clinics: [], depts: [] })}>Mọi người</Btn>{groups.map(g => <Btn s key={g.name} onClick={() => set({ everyone: false, depts: [...g.depts] })}>{g.name}</Btn>)}</div></div>}
    <div className="kh-f"><span>Cơ sở</span><Chips list={mine.map(c => [c.id, c.name])} value={f.clinics} onChange={v => set({ clinics: v, everyone: false })} /><small>{own ? 'Bạn chỉ thêm được cho cơ sở mình.' : 'Bỏ trống là mọi cơ sở.'}</small></div>
    <div className="kh-f"><span>Bộ phận</span><Chips list={depts.map(d => [d.code, d.name])} value={f.depts} onChange={v => set({ depts: v, everyone: false })} /><small>Bỏ trống là mọi bộ phận. Chọn cả cơ sở và bộ phận thì chỉ áp cho người thuộc cả hai.</small></div>
    <div className="kh-f"><span>Thêm người riêng</span><People label="Thêm người riêng" users={users} value={f.add} onChange={add => set({ add, minus: f.minus.filter(x => !add.includes(x)) })} /></div>
    <div className="kh-f"><span>{off ? 'Trừ ra, vẫn đi làm' : 'Trừ ra, không phải đi làm'}</span><People label="Trừ ra" users={users} value={f.minus} onChange={minus => set({ minus, add: f.add.filter(x => !minus.includes(x)) })} /></div>
    {!who ? <div className="kh-note">Chọn cơ sở, bộ phận hoặc bấm Mọi người.</div> : valid && <div className={`kh-note${p && !p.people.length ? ' wa' : ''}`}>{p ? <><b>Áp cho {p.people.length} người:</b> {p.people.join(', ') || 'chưa có ai thuộc lựa chọn này'}</> : 'Đang xem ai được áp…'}</div>}
    {off && <Check checked={f.closed} onChange={closed => set({ closed })}><b>Cơ sở đóng cửa, không nhận lịch hẹn</b><br /><span className="kh-mu kh-sm">Để trống thì người nghỉ nhưng cơ sở vẫn nhận khách.</span></Check>}
    {p?.appts.count > 0 && <div className="kh-note wa"><b>{p.appts.count} lịch hẹn nằm trong lúc đóng cửa:</b>{p.appts.rows.map(x => <div key={x}>{x}</div>)}{p.appts.count > p.appts.rows.length && p.appts.rows.length > 0 && <div>và {p.appts.count - p.appts.rows.length} lịch khác</div>}<div className="kh-sm">Phần mềm không tự huỷ. {p.appts.new ? `Lưu xong, ${p.appts.new} lịch chuyển cho CSKH gọi dời.` : 'Các lịch này đã chuyển cho CSKH.'}</div></div>}
    {p?.tasks.length > 0 && <div className="kh-note wa"><b>{p.tasks.length} việc Marketing có hạn rơi vào ngày nghỉ:</b>{p.tasks.map((x, i) => <div key={i}>{x.title}, bước {x.step} của {x.who}: {dm(iso(new Date(x.from)))} {x.to ? `lùi về ${dm(iso(new Date(x.to)))}` : 'không còn kịp lùi, giữ nguyên'}</div>)}<Check checked={replan} onChange={setReplan}>Xếp lại hạn và báo người làm</Check></div>}
  </Modal>
}
