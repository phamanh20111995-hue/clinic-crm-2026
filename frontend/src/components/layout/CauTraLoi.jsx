import { useCallback, useEffect, useMemo, useState } from 'react'
import { createPortal } from 'react-dom'
import { IconCopy, IconMessage2Share } from '@tabler/icons-react'
import { getReplies } from '../../api/marketing2'
import { useCan } from '../../store/configStore'
import { copy, plain } from '../../pages/cai-dat/nhansu/chung'
import { Btn, Drawer, Empty, Failed, Loading, Search } from '../khung'

/** Câu trả lời mẫu đã duyệt, mở được ở mọi màn để Tele, Sale, CSKH, Trực page chép gửi khách. */
export default function CauTraLoi() {
  const can = useCan(), [open, setOpen] = useState(false)
  if (!can('mkt.reply')) return null
  return <>
    <button type="button" onClick={() => setOpen(true)} title="Câu trả lời mẫu" aria-label="Câu trả lời mẫu" style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', width: 32, height: 32, borderRadius: 8, border: '1px solid #dde3ef', background: '#fff', cursor: 'pointer', flexShrink: 0 }}><IconMessage2Share size={16} stroke={1.9} color="#64748b" /></button>
    {open && createPortal(<div className="kh"><List onClose={() => setOpen(false)} /></div>, document.body)}
  </>
}

function List({ onClose }) {
  const [rows, setRows] = useState(null), [failed, setFailed] = useState(false), [q, setQ] = useState('')
  const load = useCallback(() => { setFailed(false); getReplies().then(r => setRows(r.data)).catch(() => setFailed(true)) }, [])
  useEffect(() => { load() }, [load])
  const shown = useMemo(() => { const w = plain(q).split(' ').filter(Boolean); return (rows ?? []).filter(r => w.every(k => plain(`${r.name} ${r.service} ${r.text}`).includes(k))) }, [rows, q])
  return <Drawer label="Câu trả lời mẫu" onClose={onClose} head={<><h2>Câu trả lời mẫu</h2><span className="kh-r"><Search value={q} onChange={setQ} placeholder="Tìm câu hỏi, dịch vụ" /></span></>}>
    {failed ? <Failed onRetry={load} /> : !rows ? <Loading /> : <div className="kh-stk">
      {shown.map(r => <section key={r.id} className="kh-card"><div className="kh-hd"><h3>{r.name}</h3><span className="kh-mu kh-sm">{r.service}</span><Btn s className="kh-r" onClick={() => copy(r.text, 'Đã chép, dán vào tin nhắn cho khách')}><IconCopy size={15} />Chép câu này</Btn></div><div className="kh-bd" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{r.text}</div></section>)}
      {!shown.length && <Empty title={rows.length ? 'Không có câu nào khớp' : 'Chưa có câu trả lời mẫu nào được duyệt'}>{!rows.length && <span className="kh-mu">Marketing thêm ở Kho tư liệu, duyệt xong thì hiện ở đây.</span>}</Empty>}</div>}
  </Drawer>
}
