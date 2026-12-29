import { useEffect, useState } from 'react'
import { getChannels } from '../../../api/marketing2'
import { Bar, Body, Btn, Card, Failed, Kpis, Loading, Tag, dm, useUrlState } from '../../../components/khung'
import { Month, cap, monthName, nf, thisMonth } from '../ads'
import { Table } from '../quangcao/theodoi'
import '../quangcao/theodoi.css'
import { KetQua } from './TungKenh'
import { useMkt } from './shared'
import { dur, useWork } from './gio'

export default function CacKenh() {
  const m = useMkt(), { day } = useWork(), [f, set] = useUrlState({ thang: thisMonth(), k: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [n, setN] = useState(0)
  useEffect(() => { let on = true; getChannels(f.thang).then(r => { if (on) { setD(r.data); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [f.thang, m.stamp, n])
  const name = c => m.channelOf[c]?.name ?? c, x = d?.results.find(r => r.code === f.k), num = v => (v == null ? <span className="kh-mu">Chưa nhập</span> : nf(v))
  const head = <div className="kh-fx">{x && <Btn s onClick={() => set({ k: '' })}>Tất cả kênh</Btn>}<Month value={f.thang} onChange={thang => set({ thang })} />{x && <><b style={{ fontSize: 16 }}>{name(x.code)}</b><span className="kh-mu">Phụ trách: {x.owner || 'chưa giao'}</span></>}</div>
  if (!d) return <Body>{head}{failed ? <Failed onRetry={() => setN(n + 1)} /> : <Loading />}</Body>
  if (x) return <Body>{head}
    <Kpis items={[{ label: `Bài ${monthName(f.thang)}`, value: `${x.posted.length} / ${x.target || '—'}` }, { label: 'Lượt xem, tiếp cận', value: nf(x.view) }, { label: 'Tương tác', value: nf(x.react) }, { label: 'Tin nhắn', value: nf(x.msg) }]} />
    <div className="kh-two"><Card title="Hàng chờ của kênh" extra={<Tag plain>{x.queue.length}</Tag>}>{x.queue.map(q => <div key={q.id} className="kh-row"><span className="td-g"><button type="button" className="kh-lnk" onClick={() => m.show(q.id)}>{q.title}</button><div className="kh-mu kh-sm">Đang ở {q.step}, đăng {dm(q.due)}{q.time && ` lúc ${q.time}`}</div></span>{q.late > 0 && <Tag tone="rd">{q.late > 1 ? `Trễ ${dur(q.late, day)}` : 'Quá hạn'}</Tag>}</div>)}{!x.queue.length && <div className="kh-bd kh-mu">Chưa có bài nào sắp đăng.</div>}</Card>
      <Card title="Đã đăng"><Table cols={[['Bài'], ['Xem', 1], ['Tương tác', 1], ['Tin nhắn', 1], d.can_result && ['', 1]]}>{x.posted.map(p => <tr key={p.id}><td><button type="button" className="kh-lnk" onClick={() => m.show(p.id)}>{p.title}</button><div className="kh-mu kh-sm">{dm(p.due)}{p.link && <> · <a href={p.link} target="_blank" rel="noreferrer">Mở bài</a></>}</div></td><td className="n">{num(p.view)}</td><td className="n">{num(p.react)}</td><td className="n">{num(p.msg)}</td>{d.can_result && <td className="n"><Btn s onClick={() => setAsk(p)}>{p.view == null && p.react == null && p.msg == null ? 'Nhập' : 'Sửa'}</Btn></td>}</tr>)}{!x.posted.length && <tr><td colSpan={5} className="kh-mu">Tháng này chưa đăng bài nào.</td></tr>}</Table></Card></div>
    {ask && <KetQua task={ask} channel={x.code} value={ask} onClose={() => setAsk(null)} />}</Body>
  return <Body>{head}
    <Card title={`Các kênh, ${monthName(f.thang)}`}><Table cols={[['Kênh'], ['Phụ trách'], ['Bài so với chỉ tiêu'], ['Đang làm', 1], ['Lượt xem', 1], ['Tương tác', 1], ['Tin nhắn', 1], ['Trễ', 1]]}>{d.results.map(r => <tr key={r.code}><td><button type="button" className="kh-lnk" onClick={() => set({ k: r.code })}>{name(r.code)}</button></td><td>{r.owner || <span className="kh-mu">Chưa giao</span>}</td><td style={{ minWidth: 150 }}>{r.posted.length} / {r.target || '—'}<Bar done={r.posted.length} total={r.target} /></td><td className="n">{r.queue.length}</td><td className="n">{nf(r.view)}</td><td className="n">{nf(r.react)}</td><td className="n">{nf(r.msg)}</td><td className="n">{r.late ? <b className="kh-bad">{r.late}</b> : '—'}</td></tr>)}</Table>
      <div className="kh-pag kh-mu kh-sm">{d.results.some(r => r.no_result) && <span className="kh-bad">{cap(d.results.filter(r => r.no_result).map(r => `${name(r.code)} ${r.no_result}`).join(', '))} bài chưa nhập kết quả.</span>}<span>Một nội dung đăng nhiều kênh thì mỗi kênh có bản chữ, giờ đăng và kết quả riêng. Người phụ trách và chỉ tiêu đặt trong Cài đặt.</span></div></Card></Body>
}
