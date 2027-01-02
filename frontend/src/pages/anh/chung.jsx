/* Phần dùng chung của Ảnh khách: loại ảnh, khung xem, lớp đánh dấu. Tọa độ đánh dấu là % chiều ngang, chiều dọc của ảnh. */
import { useEffect, useState } from 'react'
import { Tag } from '../../components/khung'
import { dmy } from '../../utils/timeRange'
import { ngay } from '../lich/chung'
import './anh.css'

export const LOAI = { truoc: ['Trước', 'wa'], trong: ['Trong lúc làm', 'bl'], sau: ['Sau', 'ok'], tinh_trang: ['Tình trạng', ''], soi: ['Máy soi', 'vi'], khac: ['Khác', ''] }
export const loaiOpt = Object.entries(LOAI).map(([k, x]) => [k, x[0]])
export const LoaiTag = ({ a }) => <Tag tone={LOAI[a.type]?.[1]}>{LOAI[a.type]?.[0] ?? a.type_label}</Tag>
export const ngayChup = a => dmy(ngay(a.taken_at))
export const tenAnh = a => [LOAI[a.type]?.[0], a.angle_name, a.zone, ngayChup(a)].filter(Boolean).join(', ')
export const gocThieu = (need, chiDen = true) => (need ?? []).filter(n => !chiDen || n.due).map(n => [n.label, n.angles.filter(a => !a.done).map(a => a.name)]).filter(x => x[1].length)
export const cauThieu = need => gocThieu(need).map(([l, g]) => `${l}: ${g.join(', ')}`).join('. ')
export const luuTep = (blob, ten) => { const u = URL.createObjectURL(blob), a = document.createElement('a'); a.href = u; a.download = ten; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(u), 4000) }

export const duoi = a => a.ext || 'jpg'
export const tenTep = a => (a.file_name ? `${a.file_name.replace(/\.[^.]*$/, '')}.${duoi(a)}` : `${a.type}-${ngay(a.taken_at)}-${a.id}.${duoi(a)}`)
export const nang = n => (n >= 1e9 ? `${(n / 1e9).toLocaleString('vi-VN', { maximumFractionDigits: 2 })} GB` : n >= 1e6 ? `${(n / 1e6).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} MB` : `${Math.max(1, Math.round(n / 1e3))} KB`)

const nhoCo = new Map()
/** Kích thước thật của ảnh, để ảnh và lớp đánh dấu nằm chung một hệ tọa độ. */
export function useCo(a) {
  const [, ve] = useState(0), k = a?.media === 'anh' ? a.id : null
  useEffect(() => {
    if (k == null || nhoCo.has(k)) return
    let con = true; const im = new Image()
    im.onload = () => { nhoCo.set(k, [im.naturalWidth, im.naturalHeight]); if (con) ve(n => n + 1) }
    im.onerror = () => con && ve(n => n + 1)
    im.src = a.url
    return () => { con = false }
  }, [k])
  return nhoCo.get(k)
}

const dai = (m, [w, h]) => Math.hypot((m.x2 - m.x) * w / 100, (m.y2 - m.y) * h / 100)
/** Số đo theo đoạn chuẩn; chưa có đoạn chuẩn thì chưa tính được. */
export const soDo = (m, marks, co) => { const c = marks.find(x => x.k === 'chuan'); return c && co && dai(c, co) ? `${(dai(m, co) / dai(c, co) * c.mm).toLocaleString('vi-VN', { maximumFractionDigits: 1 })} mm` : '' }
export function LopDau({ marks, co, chi }) {
  const [W, H] = co, u = Math.max(W, H) / 100, X = v => v / 100 * W, Y = v => v / 100 * H, chu = { fontSize: u * 2.6, fontWeight: 700, fontFamily: 'inherit', textAnchor: 'middle' }
  return marks.map((m, i) => {
    if (chi && m.k !== chi) return null
    if (m.k === 'che') return <rect key={i} x={X(m.x)} y={Y(m.y)} width={X(m.w)} height={Y(m.h)} fill="#0f172a" />
    if (m.k === 'khoanh') return <g key={i}><ellipse cx={X(m.x + m.w / 2)} cy={Y(m.y + m.h / 2)} rx={X(m.w / 2)} ry={Y(m.h / 2)} fill="none" stroke="#fff" strokeWidth={u * .9} /><ellipse cx={X(m.x + m.w / 2)} cy={Y(m.y + m.h / 2)} rx={X(m.w / 2)} ry={Y(m.h / 2)} fill="none" stroke="#6d28d9" strokeWidth={u * .5} /><text {...chu} x={X(m.x + m.w / 2)} y={Y(m.y) - u} fill="#6d28d9" stroke="#fff" strokeWidth={u * .5} paintOrder="stroke">{i + 1}</text></g>
    if (m.k === 'ghim') return <g key={i}><circle cx={X(m.x)} cy={Y(m.y)} r={u * 2} fill="#6d28d9" stroke="#fff" strokeWidth={u * .3} /><text {...chu} x={X(m.x)} y={Y(m.y) + u * .95} fill="#fff">{i + 1}</text></g>
    const s = m.k === 'chuan' ? `chuẩn ${m.mm ?? '?'} mm` : soDo(m, marks, co) || String(i + 1), mau = m.k === 'chuan' ? '#b45309' : '#0f766e'
    return <g key={i}><line x1={X(m.x)} y1={Y(m.y)} x2={X(m.x2)} y2={Y(m.y2)} stroke="#fff" strokeWidth={u * .9} /><line x1={X(m.x)} y1={Y(m.y)} x2={X(m.x2)} y2={Y(m.y2)} stroke={mau} strokeWidth={u * .5} strokeDasharray={m.k === 'chuan' ? `${u * 1.4} ${u}` : undefined} />{[[m.x, m.y], [m.x2, m.y2]].map(([a, b], k) => <circle key={k} cx={X(a)} cy={Y(b)} r={u * .7} fill={mau} />)}<text {...chu} x={X((m.x + m.x2) / 2)} y={Y((m.y + m.y2) / 2) - u} fill={mau} stroke="#fff" strokeWidth={u * .5} paintOrder="stroke">{s}</text></g>
  })
}

/** Một ảnh trong khung, kèm lớp đánh dấu. Video thì phát tại chỗ. */
export function Hinh({ a, dau = true, nho: thumb }) {
  const co = useCo(a)
  if (a.media === 'video') return <video src={a.url} controls preload="metadata" playsInline />
  if (!co) return <img src={thumb ? a.thumb : a.url} alt={tenAnh(a)} />
  return <svg viewBox={`0 0 ${co[0]} ${co[1]}`} role="img" aria-label={tenAnh(a)}><image href={a.url} width={co[0]} height={co[1]} />{dau && <LopDau marks={a.marks} co={co} />}</svg>
}

/** Khung ngắm: vẽ bằng nét, đúng góc cần chụp. */
export function KhungNgam({ guide }) {
  if (!guide || guide === 'khong') return null
  if (guide === 'than') return <svg className="an-kn" viewBox="0 0 300 400" aria-hidden="true"><path d="M150 40a34 38 0 1 1 0 76a34 38 0 1 1 0-76M80 175q8-42 48-46h44q40 4 48 46l8 105M72 280l8-105M100 190l4 190M200 190l-4 190" /></svg>
  const lech = { mat: 0, trai45: -16, phai45: 16, trai90: -30, phai90: 30 }[guide] ?? 0, hep = Math.abs(lech) > 20 ? 78 : 88
  return <svg className="an-kn" viewBox="0 0 300 400" aria-hidden="true"><ellipse cx="150" cy="185" rx={hep} ry="122" /><path d={`M${150 + lech} 95v180M${150 - hep + 14} 165h${2 * hep - 28}`} opacity=".6" /></svg>
}
