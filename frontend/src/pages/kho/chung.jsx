/* Dùng chung cho các mục Kho. */
import { createContext, useContext } from 'react'
import { Tag } from '../../components/khung'
import { useCatalog } from '../../store/configStore'
import { ngayVN, vnd } from '../ketoan/chung'
import './kho.css'

/** {clinics, all, home, wait, tai}: kho mình được xem. */
export const KhoCtx = createContext({ clinics: [], all: [], home: null, wait: {}, tai: () => {} })
export const useKho = () => useContext(KhoCtx)

export const LOAI = { nhap: ['Nhập hàng', 'ok'], dau: ['Tồn đầu kỳ', ''], xuat: ['Xuất dùng', 'bl'], chuyen: ['Chuyển kho', 'vi'], huy: ['Huỷ hàng', 'rd'], tra: ['Trả nhà cung cấp', 'wa'] }
export const TT = { done: 'ok', pending: 'wa', moving: 'bl', rejected: 'rd', undone: '', withdrawn: '' }
export const TTK = { counting: 'bl', pending: 'wa', done: 'ok', recount: 'rd', withdrawn: '' }
export const sl = n => Number(n || 0).toLocaleString('vi-VN')
export const LoaiTag = ({ k }) => <Tag plain tone={LOAI[k]?.[1]}>{LOAI[k]?.[0] ?? k}</Tag>
/** 250 đôi = "5 hộp", 260 = "5 hộp lẻ 10" */
export const quyDoi = (r, n) => (r.pack_unit && r.pack_size > 1 && n >= r.pack_size ? `${sl(Math.floor(n / r.pack_size))} ${r.pack_unit.toLowerCase()}${n % r.pack_size ? ` lẻ ${sl(n % r.pack_size)}` : ''}` : '')
export const conNgay = d => Math.round((new Date(`${d}T00:00:00`) - new Date(new Date().setHours(0, 0, 0, 0))) / 864e5)
/** state: qua | gap | sap, máy chủ tính theo Cài đặt. */
export function Han({ d, state }) {
  if (!d) return <span className="kh-mu">không có hạn</span>
  const n = conNgay(d)
  return <>{ngayVN(d)}<div className={`kh-sm ${state === 'qua' || state === 'gap' ? 'kh-bad' : state === 'sap' ? 'kh-warn' : 'kh-mu'}`}>{n < 0 ? `quá hạn ${-n} ngày` : `còn ${sl(n)} ngày`}</div></>
}
export const useNhom = () => { const l = useCatalog('stock_group'); return { l, ten: k => l.find(x => x.code === k)?.name ?? k } }
export const Gia = ({ v }) => (v == null ? <span className="kh-mu">ẩn</span> : vnd(v))
export const gop = (l, f) => l.reduce((n, x) => n + (f(x) || 0), 0)
export const LichSu = ({ log }) => <div className="kh-bd kh-stk">{log.map(l => <div key={l.id} className="kh-sm"><span className="kh-mu">{new Date(l.created_at).toLocaleString('vi-VN', { hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit' })}, {l.actor_name || 'Hệ thống'}</span><div>{l.summary}{l.reason && `. ${l.reason}`}</div>{Object.entries(l.changes ?? {}).map(([k, c]) => Array.isArray(c) && <div key={k} className="kh-mu">{{ lines: 'Hàng', total_cost: 'Tổng tiền', supplier: 'Nhà cung cấp', note: 'Ghi chú' }[k] ?? k}: {String(c[0] || 'trống')} → {String(c[1] || 'trống')}</div>)}</div>)}{!log.length && <span className="kh-mu">Chưa có.</span>}</div>
