/* Hàng chờ máy của cơ sở: máy nào ai đang dùng, ai chờ kế tiếp. */
import { useEffect, useState } from 'react'
import { getMay } from '../../api/kham'
import { Empty, Failed, Loading, Modal } from '../../components/khung'
import { gio, lau } from '../lich/chung'

const phut = v => Math.max(0, Math.round((Date.now() - new Date(v)) / 6e4))
export function BangMay({ nay }) {
  const [l, setL] = useState(null)
  useEffect(() => { let on = true; const tai = () => getMay().then(r => on && setL(r.data)).catch(() => on && setL(o => o || false)); tai(); const h = setInterval(() => !document.hidden && tai(), 30000); return () => { on = false; clearInterval(h) } }, [])
  if (l === false) return <Failed onRetry={() => { setL(null); getMay().then(r => setL(r.data)).catch(() => setL(false)) }} />
  if (!l) return <Loading />
  if (!l.length) return <Empty title="Chưa khai máy nào">Thêm máy ở Cài đặt, mục Thương hiệu, cơ sở, phòng.</Empty>
  return <div className="kh-lst hs-phang"><div className="kh-tw"><table><thead><tr><th>Máy</th><th>Đang dùng</th><th>Đang chờ</th></tr></thead><tbody>{l.map(m => <tr key={m.id}><td><b>{m.name}</b><div className="kh-mu kh-sm">{m.room}</div></td>
    <td>{m.using.map(a => <div key={a.id}>{a.name}{a.at && <span className="kh-mu">, xong khoảng {gio(+new Date(a.at) + a.minutes * 6e4)}</span>}</div>)}{!m.using.length && <span className="kh-good">Rảnh</span>}</td>
    <td>{m.waiting.map((a, i) => <div key={a.id} style={a.id === nay ? { fontWeight: 600 } : undefined}>{i + 1}. {a.name}{a.at && <span className="kh-mu">, chờ {lau(phut(a.at))}</span>}</div>)}{!m.waiting.length && <span className="kh-mu">Không có</span>}</td></tr>)}</tbody></table></div></div>
}
export default function ChoMay({ nay, onClose }) {
  return <Modal title="Hàng chờ máy" width={720} onClose={onClose}><BangMay nay={nay} /><div className="kh-note">Máy lấy theo dịch vụ. Khách trước xong thì người làm của khách kế tiếp được báo chuông.</div></Modal>
}
