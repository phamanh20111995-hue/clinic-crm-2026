import { useCallback, useEffect, useMemo, useState } from 'react'
import { getSchedule } from '../../../api/don'
import { Body, Btn, Failed, Loading, Pick, Search, Seg, dm, showErr, useUrlState } from '../../../components/khung'
import useAuthStore from '../../../store/authStore'
import { useCatalog } from '../../../store/configStore'
import { useClinics } from './Forms'
import NgayNghi from './NgayNghi'
import { THU, addDay, iso, monday, thu } from './chung'
import './don.css'

const first = m => `${m}-01`, last = m => { const [y, k] = m.split('-').map(Number); return iso(new Date(y, k, 0)) }, moveMonth = (m, n) => { const [y, k] = m.split('-').map(Number); return iso(new Date(y, k - 1 + n, 1)).slice(0, 7) }

const O = ({ x, open, show = true }) => { const c = `lo ${x.k} ${x.s ?? ''} ${x.wait ? 'wait' : ''}`, title = [x.time, x.wait && 'đang chờ duyệt'].filter(Boolean).join(', ') || undefined; return x.key && open && show ? <button type="button" className={c} title={title} onClick={() => open(x.key)}>{x.t}</button> : <span className={c} title={title}>{x.t}</span> }

/** all: mở sẵn toàn công ty (màn HCNS, Kế toán). onOpen(key): bấm vào ca, đơn nghỉ. stamp đổi thì tải lại. */
export default function Lich({ all, onOpen, stamp }) {
  const me = useAuthStore(s => s.user?.id), now = iso(new Date()), [f, set] = useUrlState({ xem: 'tuan', tu: '', th: '', ai: all ? 'all' : 'dept', bp: '', cs: '', ten: '' }), clinics = useClinics(), depts = useCatalog('work_dept').filter(d => d.is_active)
  const week = monday(f.tu || now), month = f.th || now.slice(0, 7), isMonth = f.xem === 'thang', from = isMonth ? monday(first(month)) : week, to = isMonth ? addDay(monday(last(month)), 6) : addDay(week, 6)
  const [d, setD] = useState(null), [failed, setFailed] = useState(false)
  const load = useCallback(() => (f.xem === 'nghi' ? Promise.resolve() : getSchedule({ from, to, who: f.ai, dept: f.bp || undefined, clinic: f.cs || undefined }).then(r => { setD({ ...r.data, from }); setFailed(false) }).catch(e => { setFailed(true); showErr(e, 'Không tải được lịch') })), [from, to, f.ai, f.bp, f.cs, f.xem])
  useEffect(() => { load() }, [load, stamp])
  const people = useMemo(() => (d?.people ?? []).filter(p => p.name.toLowerCase().includes(f.ten.trim().toLowerCase())), [d, f.ten]), days = Array.from({ length: isMonth ? Math.round((new Date(to) - new Date(from)) / 864e5) + 1 : 7 }, (_, i) => addDay(from, i))
  const cell = (p, x) => d.cells[p.id]?.[x] ?? [], off = x => people.filter(p => cell(p, x).some(c => c.full)).length, fresh = d?.from === from
  return <Body>
    <div className="kh-fx"><Seg label="Cách xem" value={f.xem} onChange={xem => set({ xem })} options={[['tuan', 'Tuần'], ['thang', 'Tháng'], ['nghi', 'Ngày nghỉ chung']]} />
      {f.xem === 'tuan' && <><Btn aria-label="Tuần trước" onClick={() => set({ tu: addDay(week, -7) })}>‹</Btn><b>{dm(week)} đến {dm(addDay(week, 6))}</b><Btn aria-label="Tuần sau" onClick={() => set({ tu: addDay(week, 7) })}>›</Btn><Btn onClick={() => set({ tu: '' })}>Tuần này</Btn><input type="date" className="kh-in w0" aria-label="Tới tuần có ngày" value={week} onChange={e => e.target.value && set({ tu: monday(e.target.value) })} /></>}
      {isMonth && <><Btn aria-label="Tháng trước" onClick={() => set({ th: moveMonth(month, -1) })}>‹</Btn><b>Tháng {+month.slice(5)}/{month.slice(0, 4)}</b><Btn aria-label="Tháng sau" onClick={() => set({ th: moveMonth(month, 1) })}>›</Btn></>}
      {f.xem !== 'nghi' && <Pick label="Xem lịch của ai" value={d?.who ?? f.ai} onChange={ai => set({ ai, bp: '' })} options={[['mine', 'Của tôi'], ['dept', 'Bộ phận tôi'], ...(d?.can_all ? [['all', 'Tất cả']] : [])]} />}
      {f.xem !== 'nghi' && d?.who === 'all' && <Pick all="Mọi bộ phận" value={f.bp} onChange={bp => set({ bp })} options={depts.map(x => [x.code, x.name])} />}
      {(f.xem === 'nghi' || d?.who !== 'mine') && clinics.length > 1 && <Pick all="Mọi cơ sở" value={f.cs} onChange={cs => set({ cs })} options={clinics.map(c => [String(c.id), c.name])} />}
      {f.xem === 'tuan' && d?.who !== 'mine' && <Search value={f.ten} onChange={ten => set({ ten })} placeholder="Tìm nhân viên" />}</div>
    {f.xem === 'nghi' ? <NgayNghi clinics={clinics} clinic={f.cs ? Number(f.cs) : null} onChanged={load} /> : failed && !d ? <Failed onRetry={load} /> : !d || !fresh ? <Loading /> : f.xem === 'tuan'
      ? <div className="kh-lst kh-fill"><div className="kh-tw"><table className="lt"><thead><tr><th>Nhân viên</th>{days.map(x => <th key={x} className={x === now ? 'now' : ''}>{thu(x)} {dm(x)}<small>{off(x) ? `${off(x)} người nghỉ` : '\u00a0'}</small></th>)}</tr></thead>
        <tbody>{people.map(p => <tr key={p.id}><td><b>{p.name}</b><div className="kh-mu kh-sm">{[p.dept, p.clinic].filter(Boolean).join(', ')}</div></td>{days.map(x => <td key={x} className={x === now ? 'now' : ''}><div className="lt-o">{cell(p, x).map((c, i) => <O key={i} x={c} open={onOpen && (key => onOpen(key, p.id))} show={onOpen && (p.id === me || c.wait)} />)}{!cell(p, x).length && <span className="kh-mu">·</span>}</div></td>)}</tr>)}</tbody></table>{!people.length && <div className="kh-emp">Không có ai khớp.</div>}</div>
        <div className="kh-pag kh-mu kh-sm">Viền đứt là đang chờ duyệt. Dấu chấm là chưa xếp ca hoặc làm theo giờ chung. Đồng nghiệp chỉ thấy chữ "Nghỉ", không thấy loại nghỉ.</div></div>
      : <div className="kh-lst kh-fill"><div className="kh-tw"><div className="lh">{[1, 2, 3, 4, 5, 6, 0].map(i => <b key={i}>{THU[i]}</b>)}{days.map(x => {
        const common = [...new Map(people.flatMap(p => cell(p, x).filter(c => c.k === 'hd' || c.k === 'bu').map(c => [c.t, c]))).values()], leave = people.flatMap(p => cell(p, x).filter(c => c.k === 'np').map(c => ({ ...c, pid: p.id, t: `${p.name} nghỉ${c.full || c.wait ? '' : ` (${c.t.split(', ').slice(1).join(', ')})`}` })))
        return <div key={x} className={`${x.slice(0, 7) !== month ? 'mo ' : ''}${x === now ? 'now' : ''}`}><span>{+x.slice(8)}</span>{common.map(c => <O key={c.t} x={c} />)}{leave.slice(0, 3).map((c, i) => <O key={i} x={c} open={onOpen && (key => onOpen(key, c.pid))} show={c.pid === me || c.wait} />)}{leave.length > 3 && <span className="kh-mu kh-sm" title={leave.slice(3).map(c => c.t).join(', ')}>và {leave.length - 3} người</span>}</div>
      })}</div></div></div>}
  </Body>
}
