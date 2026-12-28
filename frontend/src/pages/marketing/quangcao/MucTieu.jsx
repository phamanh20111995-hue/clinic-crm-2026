import { useState } from 'react'
import toast from 'react-hot-toast'
import { closeMonth, openMonth } from '../../../api/marketing2'
import { Bar, Body, Btn, Card, Empty, Failed, Field, HeadActions, Loading, Modal, Tag, dm, useUrlState } from '../../../components/khung'
import { Month, cap, monthName, nf, pct, thisMonth, vnd } from '../ads'
import { today } from '../viec/shared'
import { Table, useMonth } from './theodoi'
import './theodoi.css'

const rate = (n, of) => (of ? `${Math.round(n / of * 100)}%` : 'chưa có')
/** Mục tiêu lấy từ kế hoạch tháng đã duyệt. Muốn đổi thì đổi ở Kế hoạch rồi gửi duyệt, không sửa thẳng ở đây. */
export default function MucTieu({ goPlan }) {
  const [f, set] = useUrlState({ thang: thisMonth() }), { d, failed, load } = useMonth(f.thang), [ask, setAsk] = useState(''), [why, setWhy] = useState('')
  const name = monthName(f.thang), c = d?.close, g = d?.goal, a = d?.actual
  const head = <div className="kh-fx"><Month value={f.thang} onChange={thang => set({ thang })} />{c && (c.closed_at ? <Tag tone="ok">Đã chốt {dm(c.closed_at)}{c.by && `, ${c.by}`}</Tag> : <Tag tone="wa">{today() > c.day ? `Chưa chốt, hạn ${dm(c.day)}` : `Chốt ${dm(c.day)}`}</Tag>)}
    {g && <span className="kh-mu kh-sm">{g.borrowed ? `Mượn mục tiêu của ${monthName(g.month)} vì ${name} chưa có kế hoạch được duyệt.` : 'Lấy theo kế hoạch đã duyệt.'}</span>}
    <HeadActions><Btn onClick={() => goPlan(f.thang)}>Đổi mục tiêu ở Kế hoạch tháng</Btn>{c?.can && (c.closed_at ? <Btn onClick={() => { setWhy(''); setAsk('open') }}>Mở lại tháng</Btn> : <Btn p onClick={() => setAsk('close')}>Chốt tháng</Btn>)}</HeadActions></div>
  if (!d) return <Body>{head}{failed ? <Failed onRetry={load} /> : <Loading />}</Body>
  const r = g?.rates ?? {}, goal = v => (v == null ? <span className="kh-mu">Chưa đặt</span> : v), p = v => (v == null ? null : `${v}%`)
  const L = [
    d.money && ['Tiền thu tháng', 'Chủ doanh nghiệp duyệt.', vnd(g?.pay)], d.money && ['Tiền thu trung bình mỗi khách chốt', `Thực tế ${a.closed ? vnd(a.pay / a.closed) : 'chưa có'}`, vnd(g?.aov)],
    ['Khách đến thì chốt', `Sale, bác sĩ phụ trách. Thực tế ${rate(a.closed, a.arrived)}`, p(r.close)], ['Khách đặt lịch thì đến', `Tele, lễ tân phụ trách. Thực tế ${rate(a.arrived, a.booked)}`, p(r.come)],
    ['Khách có số thì đặt lịch', `Tele phụ trách. Thực tế ${rate(a.booked, a.leads)}`, p(r.book)], ['Có số thì đến', `Tele, lễ tân phụ trách. Thực tế ${rate(a.arrived, a.leads)}`, p(r.arrive)],
    ['Tin nhắn thì để lại số', `Trực page phụ trách. Thực tế ${rate(a.chat, a.msg)}`, p(r.msg)],
    ['Chi phí / SĐT, tối đa', `Ads phụ trách. Thực tế ${a.leads ? vnd(a.cost / a.leads) : 'chưa có'}`, g?.cpl && vnd(g.cpl)], ['Chi phí / khách đến, tối đa', `Ads, Tele phụ trách. Thực tế ${a.arrived ? vnd(a.cost / a.arrived) : 'chưa có'}`, g?.cpa && vnd(g.cpa)],
  ].filter(Boolean)
  const T = [d.money && ['Tiền thu', 'pay', vnd], ['Khách chốt', 'closed', nf], ['Khách đến', 'arrived', nf], ['Đặt lịch', 'booked', nf], ['SĐT mới', 'leads', nf], ['Tin nhắn', 'msg', nf]].filter(Boolean)
  const posts = d.pillars.reduce((s, x) => s + x.n, 0), far = f.thang > thisMonth()
  return <Body>{head}
    {!g && <div className="kh-note wa kh-fx"><span><b>{cap(name)} chưa có mục tiêu.</b> Mục tiêu có khi kế hoạch tháng được duyệt.</span><span className="kh-r"><Btn s onClick={() => goPlan(f.thang)}>Mở kế hoạch</Btn></span></div>}
    <div className="kh-two">
      <Card title="Đi ngược từ số tiền cần thu"><div className="kh-bd td-l">{L.map(([l, s, v]) => <div key={l}><span><b>{l}</b><small className="kh-mu">{s}</small></span><b className="td-v">{goal(g ? v : null)}</b></div>)}</div></Card>
      <div className="kh-stk">
        <Card title="Cần đạt và đang đạt" extra={<span className="kh-mu kh-sm">{far ? 'Tháng chưa bắt đầu' : `Đã qua ${Math.round(d.pace * 100)}% tháng`}. Khách từ quảng cáo</span>}><Table cols={[['Chỉ số'], ['Cần cả tháng', 1], ['Đang có', 1], ['Tiến độ'], ['So với nhịp', 1]]}>{T.map(([l, k, fmt]) => { const x = g?.[k], done = pct(a[k], x), beat = x && d.pace ? Math.round(done / d.pace) : null; return <tr key={k}><td><b>{l}</b></td><td className="n">{x ? fmt(x) : '—'}</td><td className="n">{fmt(a[k])}</td><td style={{ minWidth: 110 }}>{x ? <>{done}%<Bar done={a[k]} total={x} /></> : '—'}</td><td className="n">{beat === null ? '—' : <span className={beat >= 100 ? 'kh-good td-b' : beat < d.red_below ? 'kh-bad td-b' : ''}>{beat}%</span>}</td></tr> })}</Table></Card>
        <Card title="Ngân sách quảng cáo"><div className="kh-bd td-kv">{g && <><span>Kế hoạch: {nf(g.leads)} SĐT × {vnd(g.cpl)} mỗi SĐT</span><b>{vnd(g.ads)}</b></>}<span>Quảng cáo đã chi tháng này</span><b>{vnd(a.cost)}</b><span>Chi phí khác đã chi</span><b>{vnd(a.other)}</b>{g && <><span>{g.ads >= a.cost ? 'Ngân sách quảng cáo còn lại' : 'Đã vượt ngân sách quảng cáo'}</span><b className={g.ads < a.cost ? 'kh-bad' : ''}>{vnd(Math.abs(g.ads - a.cost))}</b></>}</div></Card>
        <Card title="Cân bằng nội dung" extra={<span className="kh-mu kh-sm">Trụ cột, so với tỷ lệ muốn có</span>}><Table cols={[['Trụ cột'], ['Số bài', 1], ['Đang có', 1], ['Muốn có', 1], ['Đánh giá']]}>{d.pillars.map(x => { const now = pct(x.n, posts), gap = now - x.want; return <tr key={x.code}><td><b>{x.name}</b></td><td className="n">{x.n}</td><td className="n">{posts ? `${now}%` : '—'}</td><td className="n">{x.want ? `${x.want}%` : '—'}</td><td>{posts > 0 && x.want > 0 && (Math.abs(gap) <= d.mix_gap ? <Tag tone="ok">Cân bằng</Tag> : <Tag tone="wa">{gap > 0 ? 'Đang nhiều' : 'Đang thiếu'}</Tag>)}</td></tr> })}</Table>{!d.pillars.length && <Empty title="Chưa có trụ cột nào" />}</Card>
      </div>
    </div>
    {ask === 'close' && <Modal title={`Chốt ${name}?`} submitText="Chốt tháng" onClose={() => setAsk('')} onSubmit={async () => { await closeMonth(f.thang); toast.success(`Đã chốt ${name}`); load() }}><div>Số SĐT, đặt lịch, khách đến, chốt, tiền thu của {name} được giữ nguyên từ lúc này. Đổi cách tính hay sửa khách về sau không làm số tháng này đổi theo, và không ai sửa được chi phí của tháng.</div><div className="kh-note">Cần sửa thì mở lại tháng, có ghi lý do.</div></Modal>}
    {ask === 'open' && <Modal title={`Mở lại ${name}?`} submitText="Mở lại" ready={!!why.trim()} onClose={() => setAsk('')} onSubmit={async () => { await openMonth(f.thang, why.trim()); toast.success('Đã mở lại'); load() }}><div>Số của {name} sẽ tính lại theo dữ liệu và cách tính hiện nay, có thể khác số đã chốt.</div><Field label="Lý do" need><textarea autoFocus rows={2} maxLength={300} className="kh-in" value={why} onChange={e => setWhy(e.target.value)} /></Field></Modal>}
  </Body>
}
