import { useNavigate } from 'react-router-dom'
import { useSetting } from '../../../store/configStore'
import { Body, Btn, Card, Failed, Kpis, Loading, Tag } from '../../../components/khung'
import { cap, monthName, nf, pct, thisMonth, usePlatforms, vnd } from '../ads'
import { useMonth } from './theodoi'
import './theodoi.css'

const HEALTH = { ok: 'Tốt', wa: 'Cần để ý', rd: 'Có vấn đề' }
const DO = { nhap: 'Nhập', cd: 'Xem', kehoach: 'Mở', muctieu: 'Mở', duyet: 'Duyệt', freelancer: 'Nghiệm thu' }

/** Mở phần mềm buổi sáng nhìn vào đây: đang tới đâu, nghẽn chỗ nào, việc gì phải xử lý. */
export default function DieuHanh({ go }) {
  const navigate = useNavigate(), month = thisMonth(), { d, failed, load } = useMonth(month), pf = usePlatforms(), red = useSetting('mkt.do_pct', 80)
  if (!d) return <Body>{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const { actual: a, goal: g, neck, pace } = d, need = Math.round(pace * 100)
  const card = (label, k, fmt = nf) => {
    if (!g) return { label, value: fmt(a[k]), sub: 'Chưa có kế hoạch được duyệt' }
    const p = pct(a[k], g[k]), tone = p >= need ? 'ok' : p < need * red / 100 ? 'rd' : 'bl'
    return { label, value: fmt(a[k]), tone, sub: <span className={tone === 'ok' ? 'kh-good td-b' : tone === 'rd' ? 'kh-bad td-b' : ''}>{p}% mục tiêu, nhịp cần {need}%</span> }
  }
  const seed = d.sources.find(s => s.key === '~seed')
  return <Body>
    <div className="kh-mu kh-sm">{cap(monthName(month))}, khách từ quảng cáo. {g?.borrowed && `Mục tiêu mượn của ${monthName(g.month)} vì tháng này chưa có kế hoạch được duyệt.`}</div>
    <Kpis items={[d.money ? card('Tiền thu', 'pay', vnd) : { label: 'Chi phí quảng cáo', value: vnd(a.cost) }, card('SĐT mới', 'leads'), card('Khách đến', 'arrived'), card('Khách chốt', 'closed')]} />
    {seed && <div className="kh-note"><b>Seeding tháng này</b>, tính riêng: {nf(seed.leads)} SĐT, {nf(seed.arrived)} khách đến, {nf(seed.closed)} khách chốt{d.money && `, thu ${vnd(seed.pay)}`}. <button type="button" className="kh-lnk" onClick={() => navigate('/seeding?tab=bc')}>Xem báo cáo Seeding</button></div>}
    {neck && <div className="kh-note wa"><b>Điểm nghẽn: {neck.label}</b>, đang {Math.round(neck.rate)}% so với mục tiêu {neck.goal}%. Phụ trách: {neck.who}. <button type="button" className="kh-lnk" onClick={() => go({ tab: 'pheu' })}>Xem phễu</button></div>}
    <div className="kh-two">
      <Card title="Cần xử lý">{d.todos.map((x, i) => <div key={i} className="kh-row"><Tag tone={x.tone}>{x.label}</Tag><span className="td-g">{x.text}</span><Btn s onClick={() => (x.go.trang ? navigate(x.go.trang) : go(x.go))}>{x.go.gan ? 'Gắn' : DO[x.go.tab] ?? 'Xem'}</Btn></div>)}{!d.todos.length && <div className="kh-bd kh-mu">Không có việc nào phải xử lý.</div>}</Card>
      <Card title="Tình trạng chương trình">{d.lines.map(x => <div key={`${x.program}${x.platform}`} className="kh-row">{x.health ? <Tag tone={x.health.level} plain>{HEALTH[x.health.level]}</Tag> : <Tag plain>Chưa tới ngày</Tag>}<span className="td-g"><button type="button" className="kh-lnk" onClick={() => go({ tab: 'cd', ct: String(x.program) })}>{x.name}, {pf.name(x.platform)}</button><div className="kh-mu kh-sm">{[x.health?.text, x.runner || 'chưa giao người chạy'].filter(Boolean).join(', ')}</div></span><span>{nf(x.got)}/{nf(x.leads)} SĐT</span></div>)}{!d.lines.length && <div className="kh-bd kh-mu">Chưa có chương trình nào chạy tháng này. Kế hoạch được duyệt thì chương trình hiện ở đây.</div>}</Card>
    </div>
  </Body>
}
