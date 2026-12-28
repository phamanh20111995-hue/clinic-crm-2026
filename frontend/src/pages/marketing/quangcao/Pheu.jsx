import { Fragment } from 'react'
import { Body, Card, Failed, Loading, useUrlState } from '../../../components/khung'
import { useSetting } from '../../../store/configStore'
import { Month, monthName, nf, pct, thisMonth, vnd } from '../ads'
import { Table, useMonth } from './theodoi'
import './theodoi.css'

/** Từ tin nhắn tới tiền, mất nhiều nhất ở bước nào. */
export default function Pheu() {
  const [f, set] = useUrlState({ thang: thisMonth() }), { d, failed, load } = useMonth(f.thang), min = useSetting('mkt.min_sample', 10)
  const head = <div className="kh-fx"><Month value={f.thang} onChange={thang => set({ thang })} />{d?.close.closed_at && <span className="kh-mu kh-sm">Tháng đã chốt, số không đổi nữa.</span>}</div>
  if (!d) return <Body>{head}{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const { neck: w, steps, actual: a, sources } = d, sum = k => sources.reduce((s, x) => s + (x[k] || 0), 0)
  const Row = ({ x }) => <tr><td><b>{x.name}</b></td>{['leads', 'booked', 'arrived', 'closed'].map(k => <td key={k} className="n">{nf(x[k])}</td>)}<td className="n">{x.leads ? `${pct(x.closed, x.leads)}%` : '—'}</td>{d.money && <td className="n">{vnd(x.pay)}</td>}</tr>
  return <Body>{head}
    {w ? <div className="kh-note wa"><b>Điểm nghẽn lớn nhất: {w.label}.</b> Đang {Math.round(w.rate)}%, mục tiêu {w.goal}%. Phụ trách: {w.who}.{w.gain > 0 && ` Đạt mục tiêu ở bước này, các bước sau giữ nguyên, thì thu thêm khoảng ${vnd(w.gain)}.`}</div>
      : <div className="kh-note">{!d.goal ? `${monthName(f.thang)[0].toUpperCase()}${monthName(f.thang).slice(1)} chưa có mục tiêu nên chưa chỉ ra được điểm nghẽn. Mục tiêu lấy từ kế hoạch tháng đã duyệt.` : steps.some(s => s.goal && s.of >= min) ? 'Các bước đủ số để đánh giá đều đạt mục tiêu.' : `Chưa đủ số để kết luận, mỗi bước cần từ ${min} người.`}</div>}
    <Card title={`Phễu ${monthName(f.thang)}, khách từ quảng cáo`} extra={<span className="kh-mu kh-sm">Vạch đậm là mục tiêu</span>}><div className="td-f">
      <div className="rw"><b>Tin nhắn</b><i className="b"><i style={{ width: a.msg ? '100%' : 0 }} /></i><b>{nf(a.msg)}</b><span /><span className="kh-mu kh-sm">Ads, nội dung</span></div>
      {steps.map(s => <Fragment key={s.key}><div className={`rw${w?.key === s.key ? ' bn' : ''}`}><b>{s.label}</b><i className="b"><i style={{ width: `${Math.min(100, s.rate ?? 0)}%` }} />{s.goal && <s style={{ left: `${Math.min(100, s.goal)}%` }} />}</i><b>{nf(s.n)}</b><span className={s.goal && s.rate != null ? (s.rate >= s.goal ? 'kh-good' : 'kh-bad') : 'kh-mu'}>{s.rate == null ? '—' : `${Math.round(s.rate)}% số ${s.base}`}{s.goal ? ` (mục tiêu ${s.goal}%)` : ''}</span><span className="kh-mu kh-sm">{s.who}</span></div></Fragment>)}
    </div><div className="kh-pag kh-mu kh-sm">Để lại số chỉ tính nền tảng có tin nhắn. Mục tiêu từng bước đặt ở Kế hoạch tháng, phần Mục tiêu.</div></Card>
    <Card title="Khách đến từ đâu"><Table cols={[['Nguồn'], ['SĐT mới', 1], ['Đặt lịch', 1], ['Đến', 1], ['Chốt', 1], ['Tỷ lệ chốt trên SĐT mới', 1], d.money && ['Tiền thu', 1]]} foot={<Row x={{ name: 'Tổng', ...Object.fromEntries(['leads', 'booked', 'arrived', 'closed', 'pay'].map(k => [k, sum(k)])) }} />}>{sources.map(x => <Row key={x.key} x={x} />)}{!sources.length && <tr><td colSpan={7} className="kh-mu">Chưa có khách nào trong tháng này.</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">SĐT mới gần đây khách chưa kịp đến nên tỷ lệ cuối tháng còn tăng.</div></Card>
  </Body>
}
