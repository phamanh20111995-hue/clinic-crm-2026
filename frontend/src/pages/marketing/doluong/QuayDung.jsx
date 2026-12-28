import { useCallback, useEffect, useState } from 'react'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { getMedia } from '../../../api/marketing2'
import { Body, Card, Failed, Loading, Tag, dm } from '../../../components/khung'
import { nf } from '../ads'
import { Table } from '../quangcao/theodoi'
import '../quangcao/theodoi.css'
import { Channels, useMkt } from '../viec/shared'

const pc = v => (v == null ? '—' : `${v}%`)

/** Sản lượng và chất lượng của người dựng, thiết kế. */
export default function QuayDung() {
  const m = useMkt(), t = useTimeRange('mktqd', { def: 'd30' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), { from, to } = t.params
  const run = useCallback(() => { let on = true; getMedia({ from, to }).then(r => { if (on) { setD(r.data); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [from, to])
  useEffect(() => run(), [run, m.stamp])
  const head = <div className="kh-fx"><TimeFilter t={t} /></div>
  if (!d) return <Body>{head}{failed ? <Failed onRetry={run} /> : <Loading />}</Body>
  return <Body>{head}
    <Card title="Theo người"><Table cols={[['Người'], ['Video', 1], ['Ảnh', 1], ['Điểm sản lượng', 1], ['Đúng hạn', 1], ['Số lần trả sửa', 1], ['Dừng xem 3 giây', 1], ['Xem hết', 1], ['Mẫu quảng cáo thắng', 1]]}>
      {d.people.map(p => <tr key={p.id}><td><b className={p.id ? '' : 'kh-mu'}>{p.name}</b></td><td className="n">{p.video}</td><td className="n">{p.image}</td><td className="n td-b">{p.points}</td><td className="n">{pc(p.on_time)}</td><td className="n">{p.back}</td><td className="n"><span className={p.hook != null && p.hook < d.hook_min ? 'kh-bad td-b' : ''}>{pc(p.hook)}</span></td><td className="n">{pc(p.full)}</td><td className="n">{p.judged ? `${p.won}/${p.judged}` : '—'}</td></tr>)}
      {!d.people.length && <tr><td colSpan={9} className="kh-mu">Chưa có video, ảnh nào làm xong trong khoảng này.</td></tr>}</Table>
      <div className="kh-pag kh-mu kh-sm">Điểm sản lượng: video {d.point_video}, ảnh {d.point_image}. Một sản phẩm đăng nhiều kênh chỉ tính một lần. Đọc sản lượng và chất lượng riêng, không cộng chung. Không dùng lượt xem để trả lương.</div></Card>
    <Card title="Từng video"><Table cols={[['Video'], ['Kênh'], ['Người dựng'], ['Xem', 1], ['Dừng xem 3 giây', 1], ['Xem trung bình', 1], ['Xem hết', 1], ['Nhận xét']]}>
      {d.videos.map(v => <tr key={`${v.id}${v.channel}`}><td style={{ minWidth: 180 }}><button type="button" className="kh-lnk" onClick={() => m.show(v.id)}>{v.title}</button><div className="kh-mu kh-sm">{dm(v.due)}</div></td><td><Channels codes={[v.channel]} /></td><td>{v.maker_name || <span className="kh-mu">Chưa giao ai</span>}</td><td className="n">{v.view == null ? '—' : nf(v.view)}</td><td className="n">{pc(v.hook)}</td><td className="n">{v.avg == null ? '—' : `${v.avg}${v.len ? ` trên ${v.len}` : ''} giây`}</td><td className="n">{pc(v.full)}</td><td><Tag tone={v.video[1]} plain={!v.video[1]}>{v.video[0]}</Tag><div className="kh-mu kh-sm">{v.video[2]}</div></td></tr>)}
      {!d.videos.length && <tr><td colSpan={8} className="kh-mu">Chưa có video nào đăng trong khoảng này.</td></tr>}</Table></Card>
  </Body>
}
