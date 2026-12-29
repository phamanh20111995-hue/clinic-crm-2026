import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { IconStethoscope } from '@tabler/icons-react'
import api from '../../api/client'
import { getClinics } from '../../api/clinics'
import { getRooms, getServices } from '../../api/letan'
import { suaDichVu } from '../../api/lich'
import { Dialog, Field, Loading, errText } from './ui'

const list = r => r.data?.results ?? r.data ?? []
/** Mặc định: mỗi dịch vụ làm bao lâu, cần máy gì (đặt lịch dùng). kham: ô thông số phải ghi, hướng dẫn chăm sóc tại nhà. */
export default function DichVuLich({ kham }) {
  const [d, setD] = useState(null), [e, setE] = useState(null), [err, setErr] = useState(''), [busy, setBusy] = useState(false), [o, setO] = useState('')
  useEffect(() => { Promise.all([getServices(), getRooms(), api.get('/api/rooms/machines/', { params: { page_size: 500 } }), getClinics()].map(p => p.then(list))).then(([dv, rooms, may, cs]) => setD({ dv, may: may.map(m => { const r = rooms.find(x => x.id === m.room); return { ...m, noi: [r?.name, cs.length > 1 && cs.find(c => c.id === r?.clinic)?.name].filter(Boolean).join(', ') } }) })).catch(() => setD({ dv: [], may: [] })) }, [])
  const them = () => { const x = o.trim(); if (!x) return e.params; if (e.params.some(y => y.toLowerCase() === x.toLowerCase())) { setErr('Ô này đã có.'); return null } const p = [...e.params, x]; setE({ ...e, params: p }); setO(''); setErr(''); return p }
  const save = async () => {
    const params = kham ? them() : null; if (kham && !params) return
    setBusy(true); setErr('')
    try { const r = await suaDichVu(e.id, kham ? { params, aftercare: e.aftercare } : { minutes: Number(e.minutes) || 0, machines: e.machines }); setD(x => ({ ...x, dv: x.dv.map(s => (s.id === e.id ? { ...s, ...r.data } : s)) })); setE(null); toast.success('Đã lưu') } catch (x) { setErr(errText(x)) } finally { setBusy(false) }
  }
  const mo = s => { setErr(''); setO(''); setE({ ...s, minutes: s.minutes || '' }) }
  return <section className="cd-card">
    <div className="cd-ct"><span className="cd-ci"><IconStethoscope size={17} /></span>{kham ? 'Dịch vụ: ô thông số, hướng dẫn chăm sóc' : 'Dịch vụ: số phút, máy'}</div>
    {!d ? <Loading /> : <div className="cd-tw"><table><thead><tr><th>Dịch vụ</th>{kham ? <><th>Ô thông số ghi mỗi buổi</th><th>Hướng dẫn tại nhà</th></> : <><th>Làm trong</th><th>Máy</th></>}<th /></tr></thead><tbody>{d.dv.map(s => <tr key={s.id}><td>{s.name}</td>
      {kham ? <><td>{s.params.join(', ') || <span className="cd-mut">Chưa khai</span>}</td><td>{s.aftercare ? 'Đã soạn' : <span className="cd-mut">Chưa soạn</span>}</td></>
        : <><td>{s.minutes ? `${s.minutes} phút` : <span className="cd-mut">Theo loại lượt</span>}</td><td>{d.may.filter(m => s.machines.includes(m.id)).map(m => m.name).join(', ') || <span className="cd-mut">Không cần máy</span>}</td></>}
      <td style={{ textAlign: 'right' }}><button className="cd-btn s" aria-label={`Sửa ${s.name}`} onClick={() => mo(s)}>Sửa</button></td></tr>)}</tbody></table>{!d.dv.length && <div className="cd-em">Chưa có dịch vụ nào.</div>}</div>}
    {e && <Dialog title={e.name} width={kham ? 560 : 480} busy={busy} error={err} onClose={() => setE(null)} onSubmit={save}>
      {kham ? <><div className="cd-f"><span>Ô thông số</span>{e.params.map((p, i) => <div key={p} style={{ display: 'flex', gap: 8, alignItems: 'center' }}><span style={{ flex: 1 }}>{p}</span><button type="button" className="cd-btn s" aria-label={`Bỏ ô ${p}`} onClick={() => setE({ ...e, params: e.params.filter((_, k) => k !== i) })}>Bỏ</button></div>)}
        {e.params.length < 12 && <div style={{ display: 'flex', gap: 8 }}><input className="cd-in" aria-label="Tên ô mới" maxLength={60} placeholder="Ví dụ: Năng lượng (mJ)" value={o} onChange={x => { setErr(''); setO(x.target.value) }} onKeyDown={x => { if (x.key === 'Enter' && o.trim()) { x.preventDefault(); them() } }} /><button type="button" className="cd-btn" disabled={!o.trim()} onClick={them}>Thêm ô</button></div>}<small>Bỏ một ô thì buổi cũ vẫn giữ số đã ghi.</small></div>
        <Field label="Hướng dẫn chăm sóc tại nhà" help="In cho khách cầm về từ trang Buổi khám."><textarea className="cd-in" rows={6} maxLength={3000} style={{ height: 'auto' }} value={e.aftercare} onChange={x => setE({ ...e, aftercare: x.target.value })} /></Field></>
      : <><Field label="Làm trong bao nhiêu phút"><input type="number" min={0} max={600} className="cd-in num" autoFocus value={e.minutes} onChange={x => setE({ ...e, minutes: x.target.value })} /></Field>
        <div className="cd-f"><span>Dùng máy nào</span>{d.may.map(m => <label key={m.id} style={{ display: 'flex', gap: 8, alignItems: 'center', padding: '3px 0' }}><input type="checkbox" checked={e.machines.includes(m.id)} onChange={x => setE({ ...e, machines: x.target.checked ? [...e.machines, m.id] : e.machines.filter(i => i !== m.id) })} />{m.name}<span className="cd-mut cd-sm">{m.noi}</span></label>)}{!d.may.length && <span className="cd-mut">Chưa khai máy nào ở mục Thương hiệu, cơ sở, phòng.</span>}</div></>}
    </Dialog>}
  </section>
}
