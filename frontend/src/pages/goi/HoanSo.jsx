/* Lead Tele duyệt số xin hoàn. */
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { duyetHoanSo, getHoanSo } from '../../api/calls'
import { Body, Btn, DataTable, Failed, Field, Loading, Modal, Seg, Tag, showErr } from '../../components/khung'
import { lucGi } from './GhiGoi'

const TT = { pending: ['Chờ duyệt', 'wa'], approved: ['Đã duyệt', 'ok'], rejected: ['Không duyệt', 'rd'] }
export default function HoanSo({ onDem }) {
  const nav = useNavigate(), [xem, setXem] = useState('pending'), [p, setP] = useState({ page: 1, size: 50 }), [d, setD] = useState(null), [tu, setTu] = useState(null), [ly, setLy] = useState(''), [ban, setBan] = useState(0)
  const tai = useCallback(() => getHoanSo({ status: xem, page: p.page, page_size: p.size }).then(r => setD(r.data)).catch(() => setD(false)), [xem, p])
  useEffect(() => { tai() }, [tai])
  const lam = async (r, data) => { await duyetHoanSo(r.id, data); toast.success(data.action === 'approve' ? `Đã hoàn số ${r.customer_name}` : `Đã trả ${r.customer_name} lại cho Tele`); await tai(); onDem?.() }
  const dong = async r => { setBan(r.id); try { await lam(r, { action: 'approve' }) } catch (e) { showErr(e); tai() } finally { setBan(0) } }
  const cot = [{ key: 'kh', label: 'Khách hàng', render: r => <><button type="button" className="kh-lnk" onClick={() => nav(`/customers/${r.customer}?from=tele`)}>{r.customer_name}</button><div className="kh-mu kh-sm">{r.customer_phone}</div></> },
    { key: 'ly', label: 'Lý do', min: 180, render: r => <>{r.reason_type_display}{r.reason && <div className="kh-mu kh-sm">{r.reason}</div>}</> }, { key: 'ng', label: 'Nguồn', render: r => r.source_name }, { key: 'ai', label: 'Người xin', render: r => <>{r.requested_by_name || '—'}<div className="kh-mu kh-sm">{lucGi(r.created_at)}</div></> },
    { key: 'am', label: 'Ghi âm', render: r => (r.recording_file ? <audio controls preload="none" src={r.recording_file} style={{ height: 32, width: 230 }} aria-label={`Ghi âm ${r.customer_name}`} /> : 'Không kèm') },
    ...(xem === 'pending' ? [] : [{ key: 'tt', label: 'Kết quả', render: r => <><Tag plain tone={TT[r.status][1]}>{TT[r.status][0]}</Tag><div className="kh-mu kh-sm">{[r.reviewed_by_name, r.review_note].filter(Boolean).join(': ')}</div></> }])]
  return <Body>
    <div className="kh-fx"><Seg label="Trạng thái" value={xem} onChange={x => { setXem(x); setD(null); setP(o => ({ ...o, page: 1 })) }} options={[['pending', 'Chờ duyệt'], ['approved', 'Đã duyệt'], ['rejected', 'Không duyệt']]} /><span className="kh-mu">Số được hoàn thì ra khỏi data của Tele và không tính vào chi phí mỗi SĐT của Marketing nếu Cài đặt đang loại số hoàn.</span></div>
    {d === false ? <Failed onRetry={tai} /> : !d ? <Loading /> : <DataTable columns={cot} rows={d.results} empty={xem === 'pending' ? 'Không có số nào chờ duyệt.' : 'Chưa có số nào.'} server={{ ...p, count: d.count, onPage: page => setP(o => ({ ...o, page })), onSize: size => setP({ page: 1, size }) }}
      actions={xem === 'pending' ? r => <span style={{ display: 'inline-flex', gap: 5 }}><Btn s p disabled={ban === r.id} onClick={() => dong(r)}>Đồng ý</Btn><Btn s onClick={() => { setLy(''); setTu(r) }}>Không duyệt</Btn></span> : undefined} />}
    {tu && <Modal title={`Không duyệt hoàn số ${tu.customer_name}`} submitText="Trả lại Tele" onClose={() => setTu(null)} ready={!!ly.trim()} onSubmit={() => lam(tu, { action: 'reject', note: ly.trim() })}><Field label="Lý do" need help="Tele nhận được lý do này và số quay lại danh sách gọi."><textarea className="kh-in" rows={2} autoFocus maxLength={300} value={ly} onChange={e => setLy(e.target.value)} /></Field></Modal>}
  </Body>
}
