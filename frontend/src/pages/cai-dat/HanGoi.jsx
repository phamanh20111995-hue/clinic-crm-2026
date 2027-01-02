/* Hạn dùng của từng dịch vụ, tính theo tháng. Để 0 là không hết hạn. Rời ô thì lưu. */
import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconCalendarOff } from '@tabler/icons-react'
import { getServices } from '../../api/letan'
import { suaDichVu } from '../../api/lich'
import { Loading, LoadError, showErr } from './ui'

const khongDau = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()
export default function HanGoi({ khoa }) {
  const [d, setD] = useState(null), [q, setQ] = useState(''), [go, setGo] = useState({}), [ban, setBan] = useState(0)
  const tai = () => getServices().then(r => setD(r.data?.results ?? r.data ?? [])).catch(() => setD(false)); useEffect(() => { tai() }, [])
  const luu = async s => {
    const v = go[s.id]; if (v === undefined) return
    const n = v === '' ? 0 : Number(v), bo = () => setGo(({ [s.id]: _, ...x }) => x)
    if (n === s.valid_months) return bo()
    if (!Number.isInteger(n) || n < 0 || n > 120) { toast.error('Số tháng từ 0 tới 120'); return bo() }
    setBan(s.id)
    try { await suaDichVu(s.id, { minutes: s.minutes, machines: s.machines, valid_months: n }); setD(l => l.map(x => (x.id === s.id ? { ...x, valid_months: n } : x))); toast.success(n ? `${s.name}: dùng trong ${n} tháng` : `${s.name}: không hết hạn`) } catch (e) { showErr(e) } finally { bo(); setBan(0) }
  }
  const l = (d || []).filter(s => khongDau(s.name).includes(khongDau(q.trim())))
  return <section className="cd-card">
    <div className="cd-ct"><span className="cd-ci"><IconCalendarOff size={17} /></span>Hạn dùng của từng dịch vụ</div>
    {d === false ? <LoadError onRetry={tai} /> : !d ? <Loading /> : <>
      {d.length > 8 && <input className="cd-in" style={{ width: 240, marginBottom: 8 }} placeholder="Tìm dịch vụ" aria-label="Tìm dịch vụ" value={q} onChange={e => setQ(e.target.value)} />}
      <div style={{ maxHeight: 420, overflow: 'auto' }}><table style={{ width: '100%' }}><thead><tr><th>Dịch vụ</th><th>Dùng trong</th></tr></thead><tbody>{l.map(s => { const v = go[s.id] ?? s.valid_months; return <tr key={s.id}><td>{s.name}</td><td><span className="cd-unit"><input type="number" min={0} max={120} className="cd-in num" aria-label={`Hạn dùng ${s.name}`} disabled={khoa || ban === s.id} value={v} onChange={e => setGo({ ...go, [s.id]: e.target.value })} onBlur={() => luu(s)} onKeyDown={e => e.key === 'Enter' && e.currentTarget.blur()} /> tháng {!Number(v) && <span className="cd-mut">không hết hạn</span>}</span></td></tr> })}</tbody></table>{!l.length && <div className="cd-em">Không có dịch vụ nào.</div>}</div>
      <div className="cd-mut cd-sm" style={{ marginTop: 8 }}>Áp cho đơn duyệt từ lúc đổi trở đi. Gói đã bán giữ nguyên hạn lúc bán.</div></>}
  </section>
}
