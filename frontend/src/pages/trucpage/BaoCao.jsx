import { useEffect, useState } from 'react'
import { getInboxReport } from '../../api/trucpage'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Body, Card, Empty, Failed, Kpis, Loading } from '../../components/khung'
import { nf, pct } from '../marketing/ads'
import { Table } from '../marketing/quangcao/theodoi'
import '../marketing/quangcao/theodoi.css'

const mins = v => (v == null ? '—' : `${String(v).replace('.', ',')} phút`)
const P = ({ v, of }) => <td className="n">{nf(v)}{of > 0 && <div className="kh-mu kh-sm">{pct(v, of)}%</div>}</td>

export default function BaoCao() {
  const t = useTimeRange('truc-bc', { def: 'mo' }), { from, to } = t.params, [d, setD] = useState(null), [failed, setFailed] = useState(''), [n, setN] = useState(0)
  useEffect(() => { let on = true; getInboxReport({ from, to }).then(r => { if (on) { setD(r.data); setFailed('') } }).catch(e => on && setFailed(e.response?.data?.detail || 'x')); return () => { on = false } }, [from, to, n])
  const head = <div className="kh-fx"><TimeFilter t={t} /></div>
  if (failed) return <Body>{head}{failed === 'x' ? <Failed onRetry={() => setN(n + 1)} /> : <Empty title={failed} />}</Body>
  if (!d) return <Body>{head}<Loading /></Body>
  const T = d.total, cells = x => <><td className="n">{nf(x.msg)}</td><td className={`n ${x.first == null ? '' : x.first > d.sla ? 'kh-bad' : 'kh-good'}`}>{mins(x.first)}</td><td className="n">{x.replies ? `${pct(x.ok, x.replies)}%` : '—'}</td><P v={x.photo} of={x.msg} /><P v={x.lead} of={x.msg} /><P v={x.booked} of={x.lead} /><P v={x.arrived} of={x.lead} /></>
  const slow = d.rows.filter(r => r.first > d.sla).sort((a, b) => b.first - a.first)[0]
  return <Body>{head}
    <Kpis items={[{ label: 'Đang chờ trả lời', value: nf(d.now.wait), tone: d.now.wait ? 'wa' : '' }, { label: `Chờ quá ${d.sla} phút`, value: nf(d.now.late), tone: d.now.late ? 'rd' : '' }, ...(d.sla_lead ? [{ label: `Chờ quá ${d.sla_lead} phút, đã báo Lead`, value: nf(d.now.lead), tone: d.now.lead ? 'rd' : '' }] : []), { label: 'Khách mới xin được số', value: nf(T.lead), tone: 'ok', sub: T.msg > 0 && `${pct(T.lead, T.msg)}% số hội thoại` }, { label: 'Trả lời lần đầu', value: mins(T.first), sub: T.replies > 0 && `${pct(T.ok, T.replies)}% số lần trả lời đúng hạn` }]} />
    {slow && d.rows.length > 1 && <div className="kh-note wa"><b>Chậm nhất: {slow.user}, ca {slow.shift.toLowerCase()}</b>, trả lời lần đầu {mins(slow.first)}, đúng hạn {pct(slow.ok, slow.replies)}% số lần.</div>}
    <section className="kh-card"><Table cols={[['Người'], ['Ca'], ['Hội thoại', 1], ['Trả lời lần đầu', 1], ['Đúng hạn', 1], ['Xin được ảnh', 1], ['Khách mới có số', 1], ['Đặt lịch', 1], ['Khách đến', 1]]} foot={d.rows.length > 1 && <tr><td>Tổng</td><td />{cells(T)}</tr>}>
      {d.rows.map(x => <tr key={x.key}><td><b>{x.user}</b></td><td>{x.shift}</td>{cells(x)}</tr>)}{!d.rows.length && <tr><td colSpan={9} className="kh-mu">Chưa có hội thoại nào trong khoảng này.</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">Trả lời lần đầu là mức giữa: một nửa số khách chờ ít hơn, một nửa chờ lâu hơn. Đồng hồ chỉ chạy trong giờ trực. Ca lấy theo giờ khách nhắn. Khách đã có hồ sơ từ trước không tính là khách mới.</div></section>
    {d.drops.length > 0 && <Card title="Vì sao không tiềm năng">{d.drops.map(([l, x]) => <div className="kh-row" key={l}><span className="g">{l}</span><b>{nf(x)}</b></div>)}</Card>}
  </Body>
}
