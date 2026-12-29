/* Ghi chú của khách theo luồng, dùng chung cho Buổi khám và Hồ sơ khách. */
import { useCallback, useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { createCustomerNote, deleteCustomerNote, getCustomerNotes, getGhiChuXoa } from '../../api/customerDetail'
import { Btn, Empty, Loading, Modal, Seg, Tag, showErr } from '../../components/khung'
import useAuthStore from '../../store/authStore'
import { useCan } from '../../store/configStore'
import { gio, ngay } from '../lich/chung'

export const KENH = { khai_thac: ['Khai thác', 'Tele, Sale ghi trước khi khách đến'], dieu_tri: ['Bác sĩ', 'Nhìn da, phản ứng, cách làm'], cham_soc: ['Chăm sóc', 'Nhu cầu, dặn dò, lần sau'], noi_bo: ['Nội bộ', 'Khách không thấy phần này'] }
export const luc = v => `${gio(v)} ${ngay(v).split('-').reverse().join('/')}`

/** Tải một lần mọi luồng. Trả [danh sách | null | false, tải lại]. */
export function useGhiChu(khach) {
  const [l, setL] = useState(null)
  const tai = useCallback(() => getCustomerNotes(khach).then(r => setL(r.data?.results ?? r.data ?? [])).catch(() => setL(o => o || false)), [khach])
  useEffect(() => { setL(null); tai() }, [tai])
  return [l, tai]
}
export const DongGhi = ({ g, kenh, buoi, children }) => <div className="hs-gh"><b>{g.author_name || 'Hệ thống'}</b> <span className="kh-mu kh-sm">{luc(g.created_at)}{kenh && `, ${KENH[g.channel]?.[0].toLowerCase()}`}</span>{buoi && g.appointment === buoi && <> <Tag tone="vi">Buổi này</Tag></>}{children}<div style={{ whiteSpace: 'pre-wrap' }}>{g.content}</div></div>

export default function GhiChu({ khach, ds, tai, kenh, buoi, khoa, mau = [] }) {
  const can = useCan(), me = useAuthStore(s => s.user?.id), co = kenh.filter(k => k !== 'khai_thac' || can('notes.consult'))
  const [k0, setK] = useState(null), k = k0 ?? co[0], [chu, setChu] = useState(''), [het, setHet] = useState(false), [busy, setBusy] = useState(false), [xoa, setXoa] = useState(null), [cuXoa, setCuXoa] = useState(false)
  if (ds === false) return <Empty title="Không tải được ghi chú"><Btn onClick={tai}>Tải lại</Btn></Empty>
  if (!ds) return <Loading />
  const hien = ds.filter(g => !buoi || het || g.appointment === buoi), l = hien.filter(g => g.channel === k), cu = buoi && ds.some(g => co.includes(g.channel) && g.appointment !== buoi)
  const ghi = async () => { if (!chu.trim() || busy) return; setBusy(true); try { await createCustomerNote({ customer: khach, channel: k, content: chu.trim(), ...(buoi && { appointment: buoi }) }); setChu(''); await tai(); toast.success('Đã ghi') } catch (e) { showErr(e) } finally { setBusy(false) } }
  return <div className="kh-bd kh-stk">
    <div className="kh-fx"><Seg label="Luồng ghi chú" value={k} onChange={setK} options={co.map(x => [x, `${KENH[x][0]} ${hien.filter(g => g.channel === x).length || ''}`])} /></div>
    {!khoa && <><textarea className="kh-in" rows={2} aria-label="Ghi chú mới" placeholder={KENH[k][1]} value={chu} onChange={e => setChu(e.target.value)} onKeyDown={e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) ghi() }} />
      <div className="kh-fx">{mau.slice(0, 4).map(c => <Btn s key={c} onClick={() => setChu(o => [o, c].filter(Boolean).join(', '))}>{c}</Btn>)}<Btn s p className="kh-r" title="Ctrl + Enter" disabled={!chu.trim() || busy} onClick={ghi}>Ghi</Btn></div></>}
    {l.map(g => <DongGhi key={g.id} g={g} buoi={buoi}>{(g.author === me || can('notes.manage')) && !khoa && <button type="button" className="kh-ic hs-xg" aria-label="Xoá ghi chú" onClick={() => setXoa(g)}>✕</button>}</DongGhi>)}
    {!l.length && <span className="kh-mu">Chưa có ghi chú.</span>}
    <div className="kh-fx">{cu && <button type="button" className="kh-lnk" onClick={() => setHet(!het)}>{het ? 'Chỉ buổi này' : 'Xem cả các buổi trước'}</button>}<button type="button" className="kh-lnk kh-r" onClick={() => setCuXoa(true)}>Ghi chú đã xoá</button></div>
    {cuXoa && <DaXoa khach={khach} kenh={co} onClose={() => setCuXoa(false)} />}
    {xoa && <Modal title="Xoá ghi chú?" danger submitText="Xoá" width={460} onClose={() => setXoa(null)} onSubmit={async () => { await deleteCustomerNote(xoa.id); await tai() }}><div className="kh-note">{xoa.content}</div></Modal>}
  </div>
}

function DaXoa({ khach, kenh, onClose }) {
  const can = useCan(), [l, setL] = useState(null)
  useEffect(() => { getGhiChuXoa(khach).then(r => setL((r.data?.results ?? r.data).filter(g => kenh.includes(g.channel)))).catch(() => setL(false)) }, [khach])
  return <Modal title="Ghi chú đã xoá" width={560} onClose={onClose}>{l === null ? <Loading /> : l === false ? <div className="kh-note wa">Không tải được. Đóng hộp này rồi mở lại.</div> : <>{l.map(g => <DongGhi key={g.id} g={g} kenh><div className="kh-mu kh-sm">Đã xoá{g.deleted_by_name && ` bởi ${g.deleted_by_name}`}{g.deleted_at && ` lúc ${luc(g.deleted_at)}`}</div></DongGhi>)}{!l.length && <span className="kh-mu">Không có ghi chú nào đã xoá.</span>}</>}
    {!can('notes.manage') && <div className="kh-mu kh-sm">Bạn xem được ghi chú do mình viết. Quản lý xem được tất cả.</div>}</Modal>
}
