import { useEffect, useState } from 'react'
import { getChannels } from '../../../api/marketing2'
import { Bar, Body, Btn, Card, Failed, HeadActions, Kpis, Loading, Tag, dm, useUrlState } from '../../../components/khung'
import { Month, monthName, nf, thisMonth } from '../ads'
import { Table } from '../quangcao/theodoi'
import '../quangcao/theodoi.css'
import { KetQua } from './TungKenh'
import { BangRieng, TheoDoi, fanText } from './BangKenh'
import NhapBai, { LanNhapBai } from './NhapBai'
import { addDays, today, useMkt } from './shared'
import { dur, useWork } from './gio'

export default function CacKenh() {
  const m = useMkt(), { day } = useWork(), [f, set] = useUrlState({ thang: thisMonth(), k: '' }), [d, setD] = useState(null), [failed, setFailed] = useState(false), [ask, setAsk] = useState(null), [n, setN] = useState(0), [nhap, setNhap] = useState(null), [fan, setFan] = useState(false)
  useEffect(() => { let on = true; getChannels(f.thang).then(r => { if (on) { setD(r.data); setFailed(false) } }).catch(() => on && setFailed(true)); return () => { on = false } }, [f.thang, m.stamp, n])
  const name = c => m.channelOf[c]?.name ?? c, x = d?.results.find(r => r.code === f.k), num = v => (v == null ? <span className="kh-mu">Chưa nhập</span> : nf(v))
  const head = <div className="kh-fx">{x && <Btn s onClick={() => set({ k: '' })}>Tất cả kênh</Btn>}<Month value={f.thang} onChange={thang => set({ thang })} />{x && <><b style={{ fontSize: 16 }}>{name(x.code)}</b><span className="kh-mu">Phụ trách: {x.owner || 'chưa giao'}</span></>}</div>
  if (!d) return <Body>{head}{failed ? <Failed onRetry={() => setN(n + 1)} /> : <Loading />}</Body>
  const nut = d.can_result && <HeadActions>{x?.fans && <Btn onClick={() => setFan(true)}>Nhập người theo dõi</Btn>}<Btn p onClick={() => setNhap(x?.code || 'fb')}>Nhập số bài đăng từ file</Btn></HeadActions>
  const mo = nhap && <NhapBai channel={nhap} onClose={() => setNhap(null)} />
  const hanSo = r => r.lose && <>{name(r.code)} chỉ cho tải số {r.keep} ngày gần nhất, {r.lose < today() ? 'có bài đã quá hạn lấy từ file, phải xem từng bài rồi nhập tay' : `phải lấy trước ${dm(r.lose)}`}.</>
  if (x) { const ft = fanText(x.fans); return <Body>{head}{nut}{mo}{fan && <TheoDoi x={x} name={name(x.code)} month={f.thang} onClose={() => setFan(false)} />}
    <Kpis items={[{ label: `Bài ${monthName(f.thang)}`, value: `${x.posted.length} / ${x.target || '—'}` }, x.fans && { label: 'Người theo dõi', value: x.fans.n == null ? '—' : nf(x.fans.n), tone: 'bl', sub: ft ? <span className={ft[1]}>{ft[0]} so với tháng trước</span> : x.fans.n == null ? 'Chưa nhập tháng này' : 'Chưa có số tháng trước' }, { label: 'Lượt xem, tiếp cận', value: nf(x.view) }, { label: 'Tương tác', value: nf(x.react) }, { label: 'Tin nhắn', value: nf(x.msg) }].filter(Boolean)} />
    {x.no_result > 0 && <div className="kh-note wa kh-fx"><span><b>{x.no_result} bài chưa có số</b>, chưa chấm được tốt hay kém. {hanSo(x)}</span>{d.can_result && <span className="kh-r"><Btn s onClick={() => setNhap(x.code)}>Nhập từ file</Btn></span>}</div>}
    <div className="kh-two"><Card title="Hàng chờ của kênh" extra={<Tag plain>{x.queue.length}</Tag>}>{x.queue.map(q => <div key={q.id} className="kh-row"><span className="td-g"><button type="button" className="kh-lnk" onClick={() => m.show(q.id)}>{q.title}</button><div className="kh-mu kh-sm">Đang ở {q.step}, đăng {dm(q.due)}{q.time && ` lúc ${q.time}`}</div></span>{q.late > 0 && <Tag tone="rd">{q.late > 1 ? `Trễ ${dur(q.late, day)}` : 'Quá hạn'}</Tag>}</div>)}{!x.queue.length && <div className="kh-bd kh-mu">Chưa có bài nào sắp đăng.</div>}</Card>
      <Card title="Đã đăng"><Table cols={[['Bài'], ['Xem', 1], ['Tương tác', 1], ['Tin nhắn', 1], d.can_result && ['', 1]]}>{x.posted.map(p => <tr key={p.id}><td><button type="button" className="kh-lnk" onClick={() => m.show(p.id)}>{p.title}</button><div className="kh-mu kh-sm">{dm(p.due)}{p.link && <> · <a href={p.link} target="_blank" rel="noreferrer">Mở bài</a></>}{p.at && `, số tính tới ${dm(p.at)}`}</div></td><td className="n">{num(p.view)}</td><td className="n">{num(p.react)}</td><td className="n">{num(p.msg)}</td>{d.can_result && <td className="n"><Btn s onClick={() => setAsk(p)}>{p.view == null && p.react == null && p.msg == null ? 'Nhập' : 'Sửa'}</Btn></td>}</tr>)}{!x.posted.length && <tr><td colSpan={5} className="kh-mu">Tháng này chưa đăng bài nào.</td></tr>}</Table></Card></div>
    <BangRieng x={x} month={f.thang} edit={d.can_result} />
    {d.can_result && <LanNhapBai channel={x.code} stamp={m.stamp} />}
    {ask && <KetQua task={ask} channel={x.code} value={ask} onClose={() => setAsk(null)} />}</Body> }
  const dung = d.results.filter(r => !r.idle), nghi = d.results.filter(r => r.idle), gap = dung.filter(r => r.lose && r.lose <= addDays(today(), 45))
  return <Body>{head}{nut}{mo}
    {gap.map(r => <div key={r.code} className="kh-note wa kh-fx"><span><b>{name(r.code)} có {r.no_result} bài chưa có số.</b> {hanSo(r)}</span>{d.can_result && <span className="kh-r"><Btn s onClick={() => setNhap(r.code)}>Nhập từ file</Btn></span>}</div>)}
    <Card title={`Các kênh, ${monthName(f.thang)}`}><Table cols={[['Kênh'], ['Phụ trách'], ['Bài so với chỉ tiêu'], ['Đang làm', 1], ['Người theo dõi', 1], ['Lượt xem', 1], ['Tương tác', 1], ['Tin nhắn', 1], ['Trễ', 1], ['Chưa có số', 1], ['Cần để ý']]}>{dung.map(r => <tr key={r.code}><td><button type="button" className="kh-lnk" onClick={() => set({ k: r.code })}>{name(r.code)}</button></td><td>{r.owner || <span className="kh-mu">Chưa giao</span>}</td><td style={{ minWidth: 150 }}>{r.posted.length} / {r.target || '—'}<Bar done={r.posted.length} total={r.target} /></td><td className="n">{r.queue.length}</td><td className="n">{!r.fans ? '—' : r.fans.n == null ? <span className="kh-mu">Chưa nhập</span> : <>{nf(r.fans.n)}{fanText(r.fans) && <div className={`kh-sm ${fanText(r.fans)[1]}`}>{fanText(r.fans)[0]}</div>}</>}</td><td className="n">{nf(r.view)}</td><td className="n">{nf(r.react)}</td><td className="n">{nf(r.msg)}</td><td className="n">{r.late ? <b className="kh-bad">{r.late}</b> : '—'}</td><td className="n">{r.no_result ? <b className="kh-bad">{r.no_result}</b> : '—'}</td><td>{r.wait > 0 && <Tag tone="rd">{r.wait} đánh giá chưa trả lời</Tag>}</td></tr>)}</Table>
      <div className="kh-pag kh-mu kh-sm"><span>Một nội dung đăng nhiều kênh thì mỗi kênh có bản chữ, giờ đăng và kết quả riêng. Bấm tên kênh để xem bài, người theo dõi và bảng riêng. Người phụ trách, chỉ tiêu, bảng riêng đặt trong Cài đặt.</span>{nghi.length > 0 && <span>Chưa dùng: {nghi.map(r => <button key={r.code} type="button" className="kh-lnk" style={{ marginRight: 8 }} onClick={() => set({ k: r.code })}>{name(r.code)}</button>)}</span>}</div></Card></Body>
}
