/* Bác sĩ: khiếu nại chuyên môn đang chờ ý kiến của mình. */
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getChoYKien } from '../../api/khieunai'
import { Body, Btn, Card, Empty, Failed, Loading, Tag } from '../../components/khung'
import { useTai } from '../ketoan/chung'
import { ngayGio } from '../lich/chung'
import Phieu, { ChoYKien } from './Phieu'
import { MUC, conLai, tenBuoi, tenKhach } from './chung'

export default function ChoBacSi({ onDem }) {
  const nav = useNavigate(), [d, tai, hong] = useTai(() => getChoYKien().then(r => r.data), ''), [mo, setMo] = useState(null)
  useEffect(() => { if (d) onDem?.(d.count) }, [d])   // eslint-disable-line react-hooks/exhaustive-deps
  if (!d) return <Body>{hong ? <Failed onRetry={tai} /> : <Loading />}</Body>
  return <Body>
    {d.results.map(k => <Card key={k.id} title={`${tenKhach(k)}${k.visit ? `, ${tenBuoi(k.visit)}` : ''}`} extra={<span className="kh-r kh-fx"><Tag plain tone={MUC[k.level][1]}>{MUC[k.level][0]}</Tag>{k.wait_doctor ? <Tag tone={k.late ? 'rd' : 'wa'}>Chờ ý kiến, {conLai(k)}</Tag> : <Tag tone="ok">Đã cho ý kiến</Tag>}</span>}><div className="kh-bd kh-stk">
      <div className="kn-pre"><b>Khách nói:</b> {k.content}</div>
      <div className="kh-fx"><Btn s onClick={() => setMo(k.id)}>Mở phiếu {k.code}</Btn>{k.visit && <Btn s onClick={() => nav(`/kham/${k.visit.id}`)}>Xem buổi làm, thông số</Btn>}{k.customer && <Btn s onClick={() => nav(`/customers/${k.customer.id}?from=bskt&tab=anh`)}>Xem ảnh trước, sau</Btn>}<span className="kh-mu kh-sm">Nhận {ngayGio(k.received_at)}</span></div>
      {k.wait_doctor ? <ChoYKien k={k} onXong={tai} /> : <div className="kh-note kn-pre"><b>{k.verdict_name}.</b> {k.opinion}</div>}</div></Card>)}
    {!d.results.length && <div className="kh-card"><Empty title="Không có ca nào chờ ý kiến">Khiếu nại về kết quả điều trị, tác dụng phụ, kỹ thuật của khách bạn làm sẽ hiện ở đây.</Empty></div>}
    {mo && <Phieu id={mo} onClose={() => setMo(null)} onChanged={tai} />}
  </Body>
}
