/* Tiền thực thu quy cho người, vai trò, cơ sở, miền. Một đơn có nhiều vai cùng hưởng nên tổng các dòng lớn hơn tổng thu. */
import { useEffect, useState } from 'react'
import { getDoanhThuChiTiet } from '../../../api/payments'
import TimeFilter, { Compare } from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Failed, Kpis, Loading, Pick, Search, Seg } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { Bang, co, phan, tien, tong, useTai, vnd } from '../chung'

const VAI = [['SALE', 'Sale'], ['TELE', 'Tele'], ['CSKH', 'CSKH'], ['ADS', 'Marketing, Ads'], ['TRUC_PAGE', 'Trực page'], ['SEEDING', 'Seeding']], NHOM = { user: 'Theo người', role: 'Theo vai trò', clinic: 'Theo cơ sở', region: 'Theo miền' }
const thu = l => { const m = new Map(); l.forEach(r => m.has(r.contract_id) || m.set(r.contract_id, Number(r.thuc_thu || 0))); return { n: m.size, t: [...m.values()].reduce((a, b) => a + b, 0) } }
const khoa = { user: r => [`${r.user_id}-${r.role}`, r.user_name || 'Chưa rõ', r.role_display], role: r => [r.role, r.role_display], clinic: r => [r.clinic_name || '', r.clinic_name || 'Chưa gán cơ sở'], region: r => [r.region || '', r.region || 'Chưa gán miền'] }
export default function TheoNguoi() {
  const t = useTimeRange('dtchitiet', { def: 'mo' }), [vai, setVai] = useState(''), [nhom, setNhom] = useState('user'), [xem, setXem] = useState('gom'), [q, setQ] = useState(''), [truoc, setTruoc] = useState(null)
  const lay = p => getDoanhThuChiTiet({ ...p, ...(vai ? { role: vai } : {}) }).then(r => (r.data?.rows ?? []).map((x, i) => ({ ...x, id: i }))), [d, tai, hong] = useTai(() => lay(t.params), JSON.stringify([t.params, vai])), kt = JSON.stringify([t.prevParams, vai])
  useEffect(() => { let on = true; setTruoc(null); if (t.prevParams) lay(t.prevParams).then(x => on && setTruoc(x)).catch(() => {}); return () => { on = false } }, [kt]) // eslint-disable-line react-hooks/exhaustive-deps
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const tat = thu(d), g = new Map()
  d.forEach(r => { const [k, ten, v] = khoa[nhom](r); if (!g.has(k)) g.set(k, { id: k || '-', ten, vai: v, l: [] }); g.get(k).l.push(r) })
  const gom = [...g.values()].map(x => { const s = thu(x.l); return { ...x, don: s.n, thu: s.t } }).filter(x => co(q, x.ten)), ct = d.filter(r => co(q, r.contract_no, r.customer_name, r.user_name, r.role_display))
  const cotGom = [{ key: 'ten', label: NHOM[nhom].replace('Theo ', '').replace(/^./, c => c.toUpperCase()), lock: true, sort: x => x.ten, render: x => <b>{x.ten}</b> }, ...(nhom === 'user' ? [{ key: 'vai', label: 'Vai trò', sort: x => x.vai, render: x => x.vai }] : []), { key: 'don', label: 'Số đơn', num: true, sort: x => x.don, render: x => x.don }, tien('thu', 'Thực thu', x => x.thu), { key: 'pt', label: 'So với tổng thu', num: true, x: x => phan(x.thu, tat.t), render: x => phan(x.thu, tat.t) }]
  const cotCt = [{ key: 'ma', label: 'Mã đơn', lock: true, sort: r => r.contract_no, render: r => <OrderNo id={r.contract_id} no={r.contract_no} onChanged={tai} /> }, { key: 'kh', label: 'Khách hàng', sort: r => r.customer_name, render: r => r.customer_name }, { key: 'ai', label: 'Người', sort: r => r.user_name, render: r => r.user_name || '—' }, { key: 'vai', label: 'Vai trò', sort: r => r.role_display, render: r => r.role_display }, { key: 'cs', label: 'Cơ sở', sort: r => r.clinic_name, render: r => r.clinic_name || '—' }, { key: 'mien', label: 'Miền', sort: r => r.region, render: r => r.region || '—' }, tien('tong', 'Tổng đơn', r => r.final_amount), tien('thu', 'Thực thu', r => r.thuc_thu)]
  return <Body>
    <Kpis items={[{ label: 'Thực thu trong kỳ', value: vnd(tat.t), tone: 'ok', sub: <>Mỗi đơn tính một lần<Compare t={t} now={tat.t} prev={truoc && thu(truoc).t} fmt={vnd} /></> }, { label: 'Đơn có thu', value: tat.n }, { label: xem === 'gom' ? 'Số nhóm' : 'Số dòng', value: xem === 'gom' ? gom.length : ct.length }]} />
    <div className="kh-fx"><Seg label="Cách xem" value={xem} onChange={setXem} options={[['gom', 'Gom nhóm'], ['ct', 'Từng đơn']]} />{xem === 'gom' && <Pick label="Nhóm theo" value={nhom} onChange={setNhom} options={Object.entries(NHOM)} />}<Pick all="Mọi vai trò" value={vai} onChange={setVai} options={VAI} /><TimeFilter t={t} compare /><Search value={q} onChange={setQ} placeholder={xem === 'gom' ? 'Tìm tên' : 'Tìm đơn, khách, người'} /></div>
    {xem === 'gom' && nhom !== 'clinic' && nhom !== 'region' && tong(gom, 'thu') > tat.t && <div className="kh-note">Một đơn được tính cho nhiều vai cùng tham gia, nên cộng các dòng sẽ lớn hơn thực thu trong kỳ.</div>}
    {xem === 'gom' ? <Bang key={nhom} ten={`thu-${nhom}`} sort="thu:desc" columns={cotGom} rows={gom} empty="Không có dữ liệu trong khoảng này." /> : <Bang ten="thu-tung-don" sort="ma:desc" columns={cotCt} rows={ct} empty="Không có dữ liệu trong khoảng này." />}
  </Body>
}
