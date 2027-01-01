/* Thống kê khiếu nại theo tháng: nguyên nhân, dịch vụ, người làm, lỗi lặp lại. */
import { useState } from 'react'
import { getThongKeKN } from '../../api/khieunai'
import { Body, Card, Failed, Kpis, Loading } from '../../components/khung'
import { useSetting } from '../../store/configStore'
import { useTai } from '../ketoan/chung'
import { ngay, vnd } from '../lich/chung'
import './khieunai.css'

const so = n => (n == null ? '—' : String(n).replace('.', ',')), pt = n => (n == null ? '—' : `${n}%`)
function Cot({ title, list, phu, trong }) {
  const m = Math.max(1, ...list.map(x => x.n))
  return <Card title={title}><div className="kh-bd kh-stk">{list.map(x => <div key={x.name} className="kn-b"><span>{x.name}</span><div><i style={{ width: `${x.n / m * 100}%` }} /></div><b>{x.n}</b><small>{phu?.(x)}</small></div>)}{!list.length && <span className="kh-mu">{trong ?? 'Chưa có.'}</span>}</div></Card>
}
export default function ThongKe() {
  const nay = ngay(new Date()).slice(0, 7), [thang, setThang] = useState(nay), gio = useSetting('complaint.contact_hours', 24), [d, tai, hong] = useTai(() => getThongKeKN(thang).then(r => r.data), thang)
  if (!d) return <Body>{hong ? <Failed onRetry={tai} /> : <Loading />}</Body>
  const a = d.now, b = d.before, truoc = (v, f = so) => (v == null ? undefined : `tháng trước ${f(v)}`)
  return <Body>
    <div className="kh-fx"><input type="month" className="kh-in w0" aria-label="Tháng" max={nay} value={thang} onChange={e => e.target.value && setThang(e.target.value)} /></div>
    <Kpis items={[{ label: 'Khiếu nại', value: a.count, sub: truoc(b.count) }, { label: 'Trên 100 buổi', value: so(a.per100), sub: truoc(b.per100) }, gio > 0 && { label: `Liên hệ trong ${gio} giờ`, value: pt(a.contact), sub: truoc(b.contact, pt), tone: a.contact >= 90 ? 'ok' : a.contact == null ? '' : 'wa' },
      { label: 'Xong đúng hạn', value: pt(a.on_time), sub: truoc(b.on_time, pt), tone: a.on_time >= 90 ? 'ok' : a.on_time == null ? '' : 'wa' }, { label: 'Khách quay lại', value: pt(a.back), sub: truoc(b.back, pt) }, { label: 'Tiền đền bù', value: vnd(a.money), sub: a.gifts ? `và ${a.gifts} buổi tặng` : undefined }].filter(Boolean)} />
    {d.repeats.map(r => <div key={r.service + r.cause} className="kh-note wa" role="alert"><b>{r.service}: {r.cause.toLowerCase()} lặp lại {r.n} lần trong 30 ngày.</b> Phiếu {r.codes.join(', ')}. Nên xem lại quy trình.</div>)}
    <div className="kn-l"><Cot title="Nguyên nhân" list={d.causes} phu={x => (x.more > 0 ? `tăng ${x.more}` : x.more < 0 ? `giảm ${-x.more}` : '')} /><Cot title="Loại khiếu nại" list={d.types} />
      <Cot title="Dịch vụ" list={d.services} phu={x => (x.of ? `trên ${x.of} buổi` : '')} trong="Chưa phiếu nào gắn buổi." /><Cot title="Người làm" list={d.people} phu={x => (x.of ? `trên ${x.of} buổi` : '')} trong="Chưa phiếu nào gắn buổi." /></div>
    <div className="kh-mu kh-sm">Người làm đông khách thì số phiếu cũng nhiều hơn, nên so cùng số buổi đã làm. Chỉ Quản lý, Lead CSKH, Chủ doanh nghiệp xem được trang này.</div>
  </Body>
}
