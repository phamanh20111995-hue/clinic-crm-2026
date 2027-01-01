import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { daLamLuuY } from '../../api/khieunai'
import { Btn, showErr } from '../../components/khung'
import { useSetting } from '../../store/configStore'
import { ngayGio } from '../lich/chung'
import './khieunai.css'

export const MUC = { nang: ['Nghiêm trọng', 'rd', 'complaint.days_severe', 1], vua: ['Trung bình', 'wa', 'complaint.days_mid', 3], nhe: ['Nhẹ', '', 'complaint.days_light', 7] }
export const TT = { moi: ['Mới, chưa giao', 'bl'], dang: ['Đang xử lý', 'vi'], xong: ['Đã xong', 'ok'] }
export const DANH_GIA = [['binh_thuong', 'Phản ứng bình thường'], ['theo_doi', 'Cần theo dõi'], ['kham_lai', 'Cần khám lại ngay']]
export const tenKhach = r => r.customer?.name ?? r.contact ?? ''
export const tenBuoi = v => (v ? `${v.services.join(', ') || 'Tư vấn'}, ${ngayGio(v.at)}` : '')

const khoang = ms => { const h = Math.max(1, Math.round(Math.abs(ms) / 36e5)); return h < 24 ? `${h} giờ` : `${Math.round(h / 24)} ngày` }
/** "còn 19 giờ", "quá 3 ngày", "xong sau 1 ngày" */
export const conLai = r => (r.status === 'xong' ? `xong sau ${khoang(new Date(r.closed_at) - new Date(r.received_at))}` : r.due_at ? `${r.late ? 'quá' : 'còn'} ${khoang(new Date(r.due_at) - Date.now())}` : '')
export const Han = ({ r }) => (r.status === 'xong' ? <span className="kh-mu">{conLai(r)}</span> : r.due_at ? <span style={{ whiteSpace: 'nowrap' }}>{ngayGio(r.due_at)}<span className={`kh-sm ${r.late ? 'kh-bad' : 'kh-mu'}`} style={{ display: 'block' }}>{conLai(r)}</span></span> : '—')
export function useHanMuc() {
  const a = useSetting(MUC.nang[2], 1), b = useSetting(MUC.vua[2], 3), c = useSetting(MUC.nhe[2], 7)
  return { nang: a, vua: b, nhe: c }
}
/** Danh sách nút chọn. many: chọn được nhiều. */
export const Nut = ({ label, value, onChange, options, many }) => <div className="kh-chip" role="group" aria-label={label}>{options.map(([k, l]) => { const on = many ? value.includes(k) : value === k; return <Btn key={k} s className={on ? 'on' : ''} aria-pressed={on} onClick={() => onChange(many ? (on ? value.filter(x => x !== k) : [...value, k]) : k)}>{l}</Btn> })}</div>

/** Lưu ý từ khiếu nại cũ: hiện khi đặt lịch, khách đến, trước khi làm, tới khi có người bấm Đã làm. */
export function LuuY({ list, onDone, bam = true }) {
  const [an, setAn] = useState([]), [ban, setBan] = useState(0)
  useEffect(() => setAn([]), [list])
  const con = (list ?? []).filter(x => !an.includes(x.id))
  const lam = async x => { setBan(x.id); try { await daLamLuuY(x.id); setAn(a => [...a, x.id]); toast.success('Đã ghi, lưu ý không hiện nữa'); onDone?.() } catch (e) { showErr(e) } finally { setBan(0) } }
  return con.map(x => <div key={x.id} className="kh-note wa" onClick={e => e.stopPropagation()} role="note"><b>Lưu ý từ khiếu nại {x.code}</b><div className="kn-pre">{x.text}</div>{bam && <div style={{ marginTop: 6 }}><Btn s disabled={ban === x.id} onClick={() => lam(x)}>Đã làm</Btn></div>}</div>)
}
