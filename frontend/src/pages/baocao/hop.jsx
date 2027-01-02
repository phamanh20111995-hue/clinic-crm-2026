/* Hộp dòng gốc của một ô số, hộp đặt chỉ tiêu, hộp chọn ô số. */
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { getGoals, getRows, saveGoals } from '../../api/kpi'
import { Btn, Check, Drawer, Failed, Loading, Modal, Seg } from '../../components/khung'
import { useTai } from '../ketoan/chung'
import { BangNho, chu } from './khoi'

/** Cách tính và từng dòng tạo nên con số. */
export function DongGoc({ ma, params, onClose }) {
  const nav = useNavigate(), [d, tai, hong] = useTai(() => getRows(ma, params), ma + JSON.stringify(params))
  return <Drawer label="Cách tính và dòng gốc" onClose={onClose} head={<h2 style={{ flex: 1 }}>{d?.title ?? 'Đang tải…'}</h2>}>
    {hong ? <Failed onRetry={tai} /> : !d ? <Loading /> : <div className="kh-stk">
      <div className="kh-note"><b>Cách tính.</b> {d.how}</div>
      <section className="kh-card"><div className="kh-hd"><h3>{d.count.toLocaleString('vi-VN')} dòng{d.total != null && `, cộng ${chu(d.total, 'd')}`}</h3>{d.go && <span className="kh-r"><Btn s onClick={() => nav(d.go[0])}>{d.go[1]}</Btn></span>}</div>
        <div className="kh-bd bc-bd"><BangNho c={d.card} />{d.count > d.cap && <p className="kh-mu">Hiện {d.cap} dòng đầu trên {d.count.toLocaleString('vi-VN')} dòng.</p>}</div></section></div>}
  </Drawer>
}

const thang = (n, d = new Date()) => { const x = new Date(d.getFullYear(), d.getMonth() + n, 1); return `${x.getFullYear()}-${String(x.getMonth() + 1).padStart(2, '0')}` }
const KIEU = { ty_le: ['p', '%'], chot: ['p', '%'], bill: ['d', 'đ'], quay_lai: ['n', 'khách'], thu: ['d', 'đ'] }
/** dept trống: mục tiêu thực thu từng cơ sở. */
export function DatChiTieu({ dept, ten, onClose, onDone }) {
  const [m, setM] = useState(thang(0)), [sua, setSua] = useState({}), [d, tai, hong] = useTai(() => getGoals({ month: m, ...(dept ? { dept } : {}) }), m), o = (r, c) => sua[`${r.id}:${c}`] ?? r.values[c] ?? ''
  const doi = (r, c, v) => setSua(s => ({ ...s, [`${r.id}:${c}`]: v === '' ? '' : Number(v) })), chuan = d?.month === m
  const luu = async () => { await saveGoals({ month: m, ...(dept ? { dept } : {}), values: Object.entries(sua).map(([k, v]) => { const [id, code] = k.split(':'); return { id: +id, code, value: v === '' ? 0 : v } }) }); toast.success(`Đã lưu, áp dụng từ 01/${m.slice(5)}/${m.slice(0, 4)}`); onDone?.() }
  return <Modal title={dept ? `Chỉ tiêu ${ten}` : 'Mục tiêu thực thu từng cơ sở'} width={dept === 'sale' ? 720 : 600} ready={chuan && Object.keys(sua).length > 0} onClose={onClose} onSubmit={luu}>
    <div className="kh-fx"><Seg label="Áp dụng từ tháng" value={m} onChange={x => { setM(x); setSua({}) }} options={[-1, 0, 1].map(n => [thang(n), `Tháng ${+thang(n).slice(5)}/${thang(n).slice(0, 4)}`])} /></div>
    {hong ? <Failed onRetry={tai} /> : !chuan ? <Loading /> : <div className="bc-cuon"><table className="bc-tb bc-ct"><thead><tr><th>{dept ? 'Người' : 'Cơ sở'}</th>{d.codes.map(c => <th key={c.code}>{c.name} ({KIEU[c.code][1]})</th>)}</tr></thead>
      <tbody>{d.rows.map(r => <tr key={r.id}><td><b>{r.name}</b>{r.sub && <div className="kh-mu kh-sm">{r.sub}</div>}</td>{d.codes.map(({ code: c, name }) => { const tien = KIEU[c][0] === 'd', v = o(r, c); return <td key={c}><input className="kh-in" inputMode="numeric" aria-label={`${name}, ${r.name}`} placeholder="Chưa đặt" value={v === '' || v === 0 ? '' : tien ? v.toLocaleString('vi-VN') : v} onChange={e => doi(r, c, e.target.value.replace(/\D/g, '').slice(0, 12))} /><div className="kh-mu kh-sm">Tháng trước đạt {chu(r.last[c], KIEU[c][0])}</div></td> })}</tr>)}</tbody></table>
      {!d.rows.length && <p className="kh-mu">Chưa có ai ở bộ phận này.</p>}</div>}
    <div className="kh-note">Áp dụng từ ngày 1 của tháng đang chọn. Các tháng sau giữ nguyên, chỉ sửa ai cần đổi. Để trống là không đặt. Lead và nhân viên chỉ xem.</div>
  </Modal>
}

export function ChonO({ items, chon, macDinh, onClose, onSave }) {
  const [v, setV] = useState(chon)
  return <Modal title="Chọn ô số trên Tổng hợp" width={520} ready={v.length > 0} onClose={onClose} onSubmit={() => onSave(items.map(x => x.key).filter(k => v.includes(k)))} extra={<Btn onClick={() => setV(macDinh)}>Về mặc định</Btn>}>
    <div className="kh-g2">{items.map(x => <Check key={x.key} checked={v.includes(x.key)} onChange={c => setV(o => (c ? [...o, x.key] : o.filter(k => k !== x.key)))}>{x.label}</Check>)}</div>
    <p className="kh-mu">Mỗi người chọn riêng, theo tài khoản.</p></Modal>
}
