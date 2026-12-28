import { useCallback, useEffect, useState } from 'react'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Btn, Card, Failed, Kpis, Loading, Pick, Seg, Tag, dm, useUrlState } from '../../../components/khung'
import { useCan, useSetting } from '../../../store/configStore'
import { getAdsReport, getMktExpenses } from '../../../api/marketing2'
import { getClinics } from '../../../api/clinics'
import { nf, pct, thisMonth, times, toExcel, vnd } from '../ads'
import { today } from '../viec/shared'
import { Recon } from './ChiPhiKhac'
import { Table } from './theodoi'
import './theodoi.css'

const BY = [['pf', 'Nền tảng'], ['sv', 'Dịch vụ'], ['run', 'Người chạy'], ['cd', 'Chương trình'], ['mo', 'Tháng']]
const per = (c, n) => (c && n ? c / n : null), roas = x => (x.pay == null || !x.pcost ? null : x.pay / x.pcost)
const Paint = ({ v, max, fmt = vnd }) => (v == null ? '—' : <span className={max ? (v > max ? 'kh-bad' : 'kh-good') : ''}>{fmt(v)}</span>)

export default function QuangCao() {
  const t = useTimeRange('mktads', { def: 'mo' }), [f, set] = useUrlState({ theo: 'pf', cs: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [clinics, setClinics] = useState([]), dear = useSetting('mkt.cpl_over_pct', 10)
  const { from, to } = t.params, pa = t.prevParams?.from, pb = t.prevParams?.to
  const load = useCallback(() => getAdsReport({ from, to, prev_from: pa, prev_to: pb, by: f.theo, clinic: f.cs || undefined }), [from, to, pa, pb, f.theo, f.cs])
  const run = useCallback(() => { let on = true; load().then(r => { if (on) { setD(r.data); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [load])
  useEffect(() => run(), [run])
  useEffect(() => { getClinics().then(r => setClinics(r.data.results ?? r.data)).catch(() => {}) }, [])
  // đối chiếu theo từng tháng, nên chỉ hiện khi đang xem trọn một tháng, mọi cơ sở
  const month = useCan()('mkt.plan') && !f.cs && t.kind === 'm' ? from.slice(0, 7) : '', [rec, setRec] = useState(null)
  useEffect(() => { let on = true; setRec(null); if (month) getMktExpenses(month).then(r => on && setRec(r.data)).catch(() => {}); return () => { on = false } }, [month])
  const head = <div className="kh-fx"><TimeFilter t={t} compare />{clinics.length > 1 && <span className="kh-r"><Pick all="Tất cả cơ sở" value={f.cs} onChange={cs => set({ cs })} options={clinics.map(c => [String(c.id), c.name])} /></span>}</div>
  if (!d) return <Body>{head}{failed ? <Failed onRetry={run} /> : <Loading />}</Body>
  const x = d.total, pv = d.prev, own = d.money === 'mine', byName = BY.find(b => b[0] === d.by)[1]
  // mức cho phép: theo kế hoạch của tháng đang xem, không có thì tháng này
  const g = (d.kpi.find(k => k.month === (to ?? '').slice(0, 7)) ?? d.kpi.find(k => k.month === thisMonth()))?.goal, maxL = g?.cpl && g.cpl * (1 + dear / 100), maxA = g?.cpa && g.cpa * (1 + dear / 100)
  const vs = (k, good) => { if (!pv || !pv[k]) return pv ? <span>Kỳ trước chưa có</span> : ''; const p = Math.round((x[k] / pv[k] - 1) * 100); return <span className={!good || !p ? '' : p > 0 ? 'kh-good' : 'kh-bad'} title={t.prevText}>{p > 0 ? '+' : p < 0 ? '−' : ''}{Math.abs(p)}% so với kỳ trước</span> }
  const rs = x.pay == null ? null : per(x.pay, x.pcost + d.other), goalR = g?.roas
  const cards = [{ label: 'Chi phí', value: vnd(x.cost), sub: vs('cost', 0) }, { label: 'Tin nhắn', value: nf(x.msg), tone: 'bl', sub: vs('msg', 1) }, { label: 'SĐT mới', value: nf(x.leads), tone: 'bl', sub: vs('leads', 1) }, { label: 'Khách đến', value: nf(x.arrived), tone: 'ok', sub: `${pct(x.arrived, x.leads)}% SĐT mới` },
    ...(d.money ? [{ label: 'Tiền thu thật', value: vnd(x.pay), tone: 'ok', sub: own ? 'Chương trình của bạn' : `${nf(x.closed)} khách chốt` }, { label: 'Thu trên chi phí', value: <span className={goalR && rs != null ? (rs >= goalR ? 'kh-good' : 'kh-bad') : ''}>{times(rs)}</span>, sub: goalR ? `Kế hoạch từ ${times(goalR)}` : d.other ? 'Gồm cả chi phí khác' : '' }] : [{ label: 'Chi phí / SĐT', value: <Paint v={per(x.cost, x.leads)} max={maxL} />, sub: maxL ? `Tối đa ${vnd(maxL)}` : '' }])]
  const cells = v => [[v.cost, vnd], [v.mcost || v.msg ? v.msg : null, nf], [per(v.mcost, v.msg), vnd], [v.leads, nf], [per(v.cost, v.leads), vnd, maxL], [v.booked, nf], [v.arrived, nf], [per(v.cost, v.arrived), vnd, maxA], [v.closed, nf], ...(d.money ? [[v.pay, vnd], [roas(v), times]] : [])]
  const cols = ['Chi phí', 'Tin nhắn', 'Chi phí mỗi tin', 'SĐT mới', 'Chi phí / SĐT', 'Đặt lịch', 'Khách đến', 'Chi phí / khách đến', 'Chốt', ...(d.money ? ['Tiền thu thật', 'Thu trên chi phí'] : [])]
  const Row = ({ v, name, b }) => <tr><td><b>{name}</b></td>{cells(v).map(([n, fmt, max], i) => <td key={i} className={`n${b ? ' td-b' : ''}`}>{i === 10 && n != null && g?.roas ? <span className={n >= g.roas ? 'kh-good' : 'kh-bad'}>{fmt(n)}</span> : <Paint v={n} max={max} fmt={fmt} />}</td>)}</tr>
  const excel = () => toExcel(`quang-cao-theo-${f.theo}`, [byName, ...cols], [...d.rows.map(v => [v.name, ...cells(v).map(([n]) => (n == null ? '' : Math.round(n * 100) / 100))]), ['Tổng', ...cells(x).map(([n]) => (n == null ? '' : Math.round(n * 100) / 100))]])
  return <Body>{head}<Kpis items={cards} />
    <section className="kh-card"><div className="kh-hd"><h3>Hiệu quả theo</h3><Seg label="Nhóm theo" value={f.theo} onChange={theo => set({ theo })} options={BY} /><span className="kh-r"><Btn s disabled={!d.rows.length} onClick={excel}>Xuất Excel</Btn></span></div>
      <Table cols={[[byName], ...cols.map(c => [c, 1])]} foot={d.rows.length > 0 && <Row v={x} name="Tổng" b />}>{d.rows.map(v => <Row key={v.key} v={v} name={v.name} />)}{!d.rows.length && <tr><td colSpan={12} className="kh-mu">Chưa có chi phí hay SĐT nào trong khoảng này.</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">SĐT tính theo ngày khách để lại số. Đặt lịch, đến, chốt, tiền thu tính theo cách chọn ở Cài đặt, Khách và chương trình. Số lấy từ phần mềm, không ai nhập tay.{own && ' Tiền thu chỉ gồm chương trình bạn đang chạy.'}</div></section>
    {rec && <Recon d={rec} />}
    <Card title="Theo ngày, 14 ngày gần nhất trong khoảng"><Table cols={[['Ngày'], ...['Chi phí', 'Hiển thị', 'Giá 1.000 hiển thị', 'Bấm', 'Tỷ lệ bấm', 'Tin nhắn', 'SĐT mới', 'Chi phí / SĐT', 'Khách đến', 'Chi phí / khách đến'].map(c => [c, 1])]}>
      {d.daily.map(v => <tr key={v.day}><td>{dm(v.day)}</td><td className="n"><b>{vnd(v.cost)}</b></td><td className="n">{v.view ? nf(v.view) : '—'}</td><td className="n"><Paint v={per(v.cost * 1000, v.view)} /></td><td className="n">{v.click ? nf(v.click) : '—'}</td><td className="n">{v.view && v.click ? `${(v.click / v.view * 100).toFixed(1).replace('.', ',')}%` : '—'}</td><td className="n">{nf(v.msg)}</td><td className="n">{nf(v.leads)}</td><td className="n"><Paint v={per(v.cost, v.leads)} max={maxL} /></td><td className="n">{nf(v.arrived)}</td><td className="n"><Paint v={per(v.cost, v.arrived)} max={maxA} /></td></tr>)}
      {!d.daily.length && <tr><td colSpan={11} className="kh-mu">Chưa có số ngày nào.</td></tr>}</Table></Card>
    <Kpi kpi={d.kpi} />
  </Body>
}

const p1 = v => (v == null ? '—' : `${v.toFixed(1).replace('.', ',')}%`), rate = (a, b) => (b ? a / b * 100 : null)
/** Ba tháng gần nhất cạnh nhau: kế hoạch, thực tế, đạt hay không. */
function Kpi({ kpi: list }) {
  const kpi = list.filter(k => k.goal || k.actual.cost || k.actual.leads || k.month === thisMonth())
  const money = kpi.some(k => k.actual.pay != null)
  const X = [['Số tiền chi', a => a.cost, null, vnd], ['Tin nhắn', a => a.msg, null, nf], ['SĐT', a => a.leads, g => g.leads, nf, 1, 'Ads'], ['SĐT tỉnh khác', a => rate(a.far, a.leads), null, p1], ['Tin nhắn thì để lại số', a => rate(a.chat, a.msg), g => g.rates.msg, p1, 1, 'Trực page'], ['Có số thì đặt lịch', a => rate(a.booked, a.leads), g => g.rates.book, p1, 1, 'Tele'], ['Đặt lịch thì đến', a => rate(a.arrived, a.booked), g => g.rates.come, p1, 1, 'Tele, lễ tân'], ['Có số thì đến', a => rate(a.arrived, a.leads), g => g.rates.arrive, p1, 1, 'Tele'],
    ['Khách đến', a => a.arrived, g => g.arrived, nf, 1, 'Tele, lễ tân'], ['Đến thì mua', a => rate(a.closed, a.arrived), g => g.rates.close, p1, 1, 'Sale, bác sĩ'], ['Khách đến không mua', a => Math.max(0, a.arrived - a.closed), null, nf], ['Chi phí / SĐT', a => per(a.cost, a.leads), g => g.cpl, vnd, -1, 'Ads'], ['Chi phí / khách đến', a => per(a.cost, a.arrived), g => g.cpa, vnd, -1, 'Ads, Tele'],
    ...(money ? [['Tiền thu từ quảng cáo', a => a.pay, g => g.pay, vnd, 1, 'Sale'], ['Trung bình mỗi khách chốt', a => per(a.pay, a.closed), g => g.aov, vnd, 1, 'Sale']] : [])]
  return <Card title="KPI theo tháng" extra={<span className="kh-mu kh-sm">Mọi cơ sở. KPI lấy từ kế hoạch tháng đã duyệt</span>}><div className="kh-lst td-t"><div className="kh-tw"><table className="td-k"><thead><tr><th rowSpan={2}>Chỉ số</th><th rowSpan={2}>Phụ trách</th>{kpi.map(k => <th key={k.month} colSpan={3} className="g">Tháng {+k.month.slice(5)} {k.closed ? <Tag tone="ok">Đã chốt</Tag> : <Tag tone="wa">{today() > k.day ? 'Chưa chốt' : `Tạm tính, chốt ${dm(k.day)}`}</Tag>}</th>)}</tr><tr>{kpi.flatMap(k => ['KPI', 'Thực tế', 'Kết quả'].map((h, i) => <th key={k.month + h} className={`n${i ? '' : ' g'}`}>{h}</th>))}</tr></thead>
    <tbody>{X.map(([l, val, goal, fmt, dir, who]) => <tr key={l} className={l.startsWith('Chi phí') ? 'hi' : ''}><td><b>{l}</b></td><td className="kh-mu kh-sm">{who}</td>{kpi.flatMap(k => { const v = val(k.actual), g = goal && k.goal ? goal(k.goal) : null, ok = !g || v == null ? null : dir > 0 ? v >= g : v <= g; return [<td key={k.month} className="n g kh-mu">{g ? `${dir > 0 ? '≥' : '≤'} ${fmt(g)}` : ''}</td>, <td key={`${k.month}v`} className="n"><b>{v == null ? '—' : fmt(v)}</b></td>, <td key={`${k.month}k`} className="n">{ok === null ? '' : k.closed ? <Tag plain tone={ok ? 'ok' : 'rd'}>{ok ? 'Đạt' : 'Chưa đạt'}</Tag> : <Tag plain tone={ok ? 'ok' : 'wa'}>{ok ? 'Đang đạt' : dir > 0 ? 'Đang thiếu' : 'Đang cao'}</Tag>}</td>] })}</tr>)}</tbody></table></div></div></Card>
}
