/* Phòng nào trống, máy nào rảnh, ai đang bận, khách nào chờ xếp phòng. Theo cơ sở đang xem, tự cập nhật. */
import { Btn, Card, Kpis } from '../../components/khung'
import { useCatalog, useVisitTypes } from '../../store/configStore'
import { BangMay } from '../kham/ChoMay'
import '../kham/kham.css'
import { DongHo, TT, dongHo, ketThuc, noiLam, tenNguoi, useKho } from './chung'

export default function PhongNhanSu({ rows, now, moKham, toi }) {
  const kho = useKho(), rules = useCatalog('wait_rule'), v = useVisitTypes(), cs = +localStorage.getItem('active_clinic') || null
  const rooms = kho.rooms.filter(r => !cs || r.clinic === cs), ids = new Set(rooms.map(r => r.id)), machines = kho.machines.filter(m => ids.has(m.room)), nhieu = new Set(rooms.map(r => r.clinic)).size > 1
  const run = rows.filter(a => ['consulting', 'in_progress'].includes(a.status)), cho = rows.filter(a => !ketThuc(a) && !['pending', 'consulting', 'in_progress'].includes(a.status))
  const trong = r => run.filter(a => (a.status === 'consulting' ? a.room : a.treatment_room) === r.id), dung = new Set(run.filter(a => a.status === 'in_progress').flatMap(a => a.machines))
  const cur = u => run.find(a => (a.status === 'consulting' ? [a.doctor, a.sale] : [a.bs_dieu_tri, a.ktv]).includes(u.id))
  const nguoi = [...new Map([...kho.bs, ...kho.ktv, ...kho.sale].map(u => [u.id, u])).values()].map(u => [u, cur(u)]).sort((a, b) => !!b[1] - !!a[1]), beds = rooms.reduce((s, r) => s + Math.max(r.capacity, 1), 0), co = rooms.reduce((s, r) => s + trong(r).length, 0)
  const tang = {}; rooms.forEach(r => { (tang[[nhieu && r.clinic_name, r.floor_name || 'Chưa chia tầng'].filter(Boolean).join(', ')] ??= []).push(r) })
  return <>
    <Kpis items={[{ label: 'Phòng đang có khách', value: `${rooms.filter(r => trong(r).length).length}/${rooms.length}` }, { label: 'Giường trống', value: Math.max(0, beds - co), tone: 'ok' }, { label: 'Nhân sự rảnh', value: nguoi.filter(x => !x[1]).length, tone: 'ok' }, { label: 'Khách chờ xếp phòng', value: cho.length, tone: cho.length ? 'wa' : '' }, { label: 'Máy đang dùng', value: `${machines.filter(m => dung.has(m.id)).length}/${machines.length}` }]} />
    <div className="lh-pn"><div className="kh-stk">{machines.length > 0 && <Card title="Hàng chờ máy"><div className="kh-bd"><BangMay /></div></Card>}<div className="kh-card">{!rooms.length && <div className="kh-emp"><b>Chưa khai phòng</b>Thêm phòng ở Cài đặt, mục Thương hiệu, cơ sở, phòng.</div>}{Object.entries(tang).sort((a, b) => a[0].localeCompare(b[0], 'vi', { numeric: true })).map(([t, l]) => <div key={t}><div className="kh-hd"><h3>{t}</h3></div><div className="lh-phong">{l.map(r => { const o = trong(r), n = Math.max(r.capacity, 1); return <div key={r.id} className={o.length >= n ? 'b' : o.length ? 'n' : ''}>
      <div className="kh-fx"><b>{r.name}</b><span className="kh-r kh-sm">{o.length ? (n > 1 ? `${o.length}/${n} giường` : 'Có khách') : n > 1 ? `Trống ${n} giường` : 'Trống'}</span></div><div className="kh-mu kh-sm">{r.room_type_display}</div>
      {o.map(a => <div key={a.id} className="kh-sm"><button type="button" className="kh-lnk" onClick={() => moKham(a)}>{a.customer_name}</button> <DongHo c={dongHo(a, now, rules)} /><div>{[a.service_names.join(', '), ...noiLam(a, v.isTreat).slice(1)].filter(Boolean).join(', ')}</div></div>)}
      {machines.filter(m => m.room === r.id).map(m => <div key={m.id} className="kh-sm">{m.name}: {dung.has(m.id) ? <span className="kh-warn">đang dùng</span> : <span className="kh-good">rảnh</span>}</div>)}</div> })}</div></div>)}</div></div>
      <div className="kh-stk"><Card title="Khách chờ xếp phòng">{cho.map(a => <div key={a.id} className="kh-row"><div style={{ flex: 1, minWidth: 0 }}><button type="button" className="kh-lnk" onClick={() => moKham(a)}>{a.customer_name}</button><div className="kh-sm">{TT[a.status][0]}{a.service_names[0] && `, ${a.service_names[0]}`}</div><DongHo c={dongHo(a, now, rules)} /></div>{toi(a)}</div>)}{!cho.length && <div className="kh-bd kh-mu">Không có khách chờ.</div>}</Card>
        <Card title="Nhân sự">{nguoi.map(([u, a]) => <div key={u.id} className="kh-row" style={{ padding: '7px 16px' }}><span style={{ flex: 1 }}>{tenNguoi(u)}</span><span className={`kh-sm ${a ? 'kh-mu' : 'kh-good'}`}>{a ? [a.status === 'consulting' ? 'Tư vấn' : 'Điều trị', a.status === 'consulting' ? a.room_name : a.treatment_room_name].filter(Boolean).join(', ') : 'Rảnh'}</span></div>)}{!nguoi.length && <div className="kh-bd kh-mu">Chưa có nhân sự.</div>}</Card></div></div>
  </>
}
