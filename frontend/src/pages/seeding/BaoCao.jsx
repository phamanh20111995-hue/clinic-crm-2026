import { useEffect, useState } from 'react'
import { getSeedReport } from '../../api/marketing2'
import { Body, Failed, Kpis, Loading, Seg, useUrlState } from '../../components/khung'
import { Month, cap, monthName, nf, pct, thisMonth, vnd } from '../marketing/ads'
import { Table } from '../marketing/quangcao/theodoi'
import '../marketing/quangcao/theodoi.css'
import { useSeed } from './ctx'

const HEAD = { who: 'Người', nick: 'Nick', group: 'Nhóm', post: 'Bài' }, per = (a, b) => (a && b ? vnd(a / b) : '—')
const N = ({ v, of }) => <td className="n">{nf(v)}{of > 0 && <div className="kh-mu kh-sm">{pct(v, of)}%</div>}</td>
const Cells = ({ x, money }) => <><td className="n">{nf(x.msg)}</td><N v={x.leads} of={x.msg} /><N v={x.booked} of={x.leads} /><N v={x.arrived} of={x.leads} /><N v={x.closed} of={x.arrived} />{money && <td className="n"><b>{vnd(x.pay)}</b></td>}<td className="n">{x.cost ? vnd(x.cost) : '—'}</td><td className="n">{per(x.cost, x.leads)}</td><td className="n">{per(x.cost, x.arrived)}</td></>

export default function BaoCao() {
  const { base, stamp } = useSeed(), [f, set] = useUrlState({ thang: thisMonth(), theo: base.all ? 'who' : 'nick' }), by = !base.all && f.theo === 'who' ? 'nick' : f.theo
  const [d, setD] = useState(null), [failed, setFailed] = useState(false), [n, setN] = useState(0)
  useEffect(() => { let on = true; getSeedReport(f.thang, by).then(r => { if (on) { setD(r.data); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [f.thang, by, stamp, n])
  const head = <div className="kh-fx"><Seg label="Xem theo" value={by} onChange={theo => set({ theo })} options={[...(base.all ? [['who', 'Theo người']] : []), ['nick', 'Theo nick'], ['group', 'Theo nhóm'], ['post', 'Theo bài']]} /><Month value={f.thang} onChange={thang => set({ thang })} /></div>
  if (!d) return <Body>{head}{failed ? <Failed onRetry={() => setN(n + 1)} /> : <Loading />}</Body>
  const t = d.total
  return <Body>{head}
    <Kpis items={[{ label: 'SĐT mới', value: nf(t.leads), tone: 'bl' }, { label: 'Khách đến', value: nf(t.arrived), tone: 'wa', sub: t.leads > 0 && `${pct(t.arrived, t.leads)}% số SĐT` }, { label: 'Khách chốt', value: nf(t.closed), tone: 'ok' }, ...(d.money ? [{ label: d.all ? 'Tiền thu từ seeding' : 'Tiền thu từ khách của tôi', value: vnd(t.pay), tone: 'ok' }] : []), { label: 'Chi phí / SĐT', value: per(t.cost, t.leads) }, { label: 'Chi phí / khách', value: per(t.cost, t.arrived) }]} />
    <section className="kh-card"><Table cols={[[HEAD[by]], ['Người nhắn', 1], ['SĐT', 1], ['Đặt lịch', 1], ['Khách đến', 1], ['Khách chốt', 1], d.money && ['Tiền thu', 1], ['Phí nhóm', 1], ['Chi phí / SĐT', 1], ['Chi phí / khách', 1]]} foot={d.rows.length > 0 && <tr><td>Tổng</td><Cells x={t} money={d.money} /></tr>}>
      {d.rows.map(x => <tr key={x.key ?? 0}><td style={{ minWidth: 170 }}><b>{x.name}</b></td><Cells x={x} money={d.money} /></tr>)}{!d.rows.length && <tr><td colSpan={10} className="kh-mu">Chưa có khách nào từ seeding trong {monthName(f.thang)}.</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">{cap(monthName(f.thang))}. Khách đến, khách chốt, tiền thu tính vào tháng nào theo đúng quy tắc chung ở Cài đặt, Khách và chương trình. Khách từ seeding không tính vào quảng cáo.</div></section>
  </Body>
}
