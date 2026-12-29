import { useCallback, useEffect, useState } from 'react'
import { getCapacity, getTask } from '../../../api/marketing2'
import { Body, Btn, Card, Failed, Loading, Tag, showErr } from '../../../components/khung'
import { Table } from '../quangcao/theodoi'
import '../quangcao/theodoi.css'
import { AssignModal } from '../viec/han'
import { useMkt } from '../viec/shared'

/** Ai đang ôm nhiều việc, khâu nào hay chậm. */
export default function CongSuat() {
  const m = useMkt(), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null)
  const load = useCallback(() => getCapacity().then(r => { setD(r.data); setFailed(false) }).catch(() => setFailed(true)), [])
  useEffect(() => { load() }, [load, m.stamp])
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const over = d.people.filter(p => p.days > d.cap)
  return <Body>
    {over.length > 0 && <div className="kh-note wa"><b>{over.map(p => p.name).join(', ')}</b> đang quá tải trong 7 ngày tới. Giao bớt cho người cùng bộ phận hoặc cộng tác viên.</div>}
    <Card title="Công suất 7 ngày tới" extra={<span className="kh-mu kh-sm">Mỗi người {d.cap} ngày công một tuần</span>}><Table cols={[['Người'], ['Bộ phận'], ['Ngày công đã giao'], ['Số việc', 1], ['Trễ', 1], ['Bước đã xong', 1], ['Đúng hạn', 1], m.manage && ['']]}>{d.people.map(p => <tr key={p.id}><td><b>{p.name}</b></td><td><span className="kh-fx" style={{ gap: 4 }}>{p.depts.map(c => <Tag key={c} color={m.depts[c]?.color ?? '#475569'}>{m.depts[c]?.name ?? c}</Tag>)}</span></td><td style={{ minWidth: 170 }}>{String(p.days).replace('.', ',')} / {d.cap}<div className={`kh-pr${p.days > d.cap ? ' over' : ''}`}><i style={{ width: `${Math.min(100, p.days / d.cap * 100)}%` }} /></div></td><td className="n">{p.tasks}</td><td className="n">{p.late ? <b className="kh-bad">{p.late}</b> : '—'}</td><td className="n">{p.done}</td><td className="n">{p.on_time == null ? '—' : `${p.on_time}%`}</td>{m.manage && <td>{p.days > d.cap && p.move && <Btn s onClick={() => getTask(p.move).then(r => setAsk(r.data)).catch(showErr)}>Giao bớt</Btn>}</td>}</tr>)}{!d.people.length && <tr><td colSpan={8} className="kh-mu">Chưa có ai trong các bộ phận Marketing. Thêm người ở Cài đặt, Bộ phận, kênh.</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">Ngày công gồm cả việc trễ chưa xong. Bước đã xong, đúng hạn tính trong 90 ngày qua.</div></Card>
    <Card title="Khâu nào hay chậm" extra={<span className="kh-mu kh-sm">90 ngày qua</span>}><Table cols={[['Bước'], ['Số lần làm', 1], ['Trễ', 1], ['Tỷ lệ trễ', 1]]}>{d.steps.map(s => <tr key={s.name}><td><b>{s.name}</b></td><td className="n">{s.n}</td><td className="n">{s.late}</td><td className="n"><span className={s.pct > d.slow_pct ? 'kh-bad td-b' : ''}>{s.pct}%</span></td></tr>)}{!d.steps.length && <tr><td colSpan={4} className="kh-mu">Chưa có bước nào làm xong.</td></tr>}</Table></Card>
    {ask && <AssignModal task={ask} onClose={() => setAsk(null)} />}
  </Body>
}
