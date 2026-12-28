import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { assignLeads, getLeads, getProgramChoices } from '../../../api/marketing2'
import { Loading, Modal, dm, showErr } from '../../../components/khung'

/** Khách từ quảng cáo mà chưa rõ chương trình: chọn từng người, hoặc chọn một lần cho cả danh sách. */
export default function GanKhach({ month, onClose, onDone }) {
  const [rows, setRows] = useState(null), [items, setItems] = useState([]), [pick, setPick] = useState({})
  useEffect(() => { Promise.all([getLeads(month, 'none'), getProgramChoices()]).then(([a, b]) => { setRows(a.data.results); setItems(b.data.items) }).catch(e => { showErr(e, 'Không tải được'); setRows([]) }) }, [month])
  const fit = r => items.filter(p => p.sources.includes(r.source)), chosen = Object.entries(pick).filter(([, v]) => v)
  const all = id => setPick(id ? { ...pick, ...Object.fromEntries(rows.filter(r => !pick[r.id] && fit(r).some(p => p.id === +id)).map(r => [r.id, id])) } : {})
  return <Modal width={820} title="Gắn chương trình cho khách" submitText={chosen.length ? `Lưu ${chosen.length} khách` : 'Lưu'} ready={chosen.length > 0} onClose={onClose} onSubmit={async () => { await assignLeads(chosen.map(([id, program]) => ({ id: +id, program: +program }))); toast.success(`Đã gắn ${chosen.length} khách`); onDone() }}>
    {!rows ? <Loading /> : !rows.length ? <div className="kh-mu">Khách nào cũng đã gắn chương trình.</div> : <>
      <div className="kh-fx"><span>Chọn chung cho khách chưa chọn</span><select className="kh-in w0" aria-label="Chọn chung" value="" onChange={e => all(e.target.value)}><option value="">Chọn chương trình</option>{items.map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select></div>
      <div className="kh-lst" style={{ boxShadow: 'none', border: '1px solid var(--ln)' }}><div className="kh-tw" style={{ maxHeight: '52vh' }}><table><thead><tr><th>Khách</th><th>Nguồn</th><th>Ngày để số</th><th>Người tạo</th><th>Chương trình</th></tr></thead>
        <tbody>{rows.map(r => <tr key={r.id}><td><b>{r.name}</b><div className="kh-mu kh-sm">{r.phone}</div></td><td>{r.source_name}</td><td>{dm(r.day)}</td><td>{r.by || '—'}</td><td><select className="kh-in" style={{ height: 30 }} aria-label={`Chương trình của ${r.name}`} value={pick[r.id] ?? ''} onChange={e => setPick({ ...pick, [r.id]: e.target.value })}><option value="">Chưa rõ</option>{fit(r).map(p => <option key={p.id} value={p.id}>{p.name}</option>)}</select>{!fit(r).length && <div className="kh-mu kh-sm">Chưa có chương trình nào chạy trên nguồn này</div>}</td></tr>)}</tbody></table></div></div></>}
  </Modal>
}
