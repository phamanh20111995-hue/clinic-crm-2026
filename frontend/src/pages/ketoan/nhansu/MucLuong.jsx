/* Mức dùng để tính lương: lương cứng từng người, % hoa hồng theo vai, đơn giá tua theo dịch vụ. Bấm đúp vào ô để sửa. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { getCommissionRates, getSalaryConfigs, getServiceTua, updateCommissionRate, updateSalaryConfig, updateServiceTua } from '../../../api/ketoan'
import { getAllUsers } from '../../../api/letan'
import { Body, Failed, Loading, Search, Seg } from '../../../components/khung'
import { getRoleLabel } from '../../../utils/rolesV2'
import { Bang, co, mang, useTai, vnd } from '../chung'

const so = v => { const n = Number(String(v).replace(',', '.')); if (!Number.isFinite(n) || n < 0 || v === '') throw { response: { data: { detail: 'Nhập số từ 0 trở lên.' } } }; return n }
const CUNG = [['base_salary', 'P1 vị trí'], ['competency_salary', 'P2 năng lực'], ['allowance', 'Phụ cấp'], ['late_deduct_per_minute', 'Trừ mỗi phút muộn'], ['absent_deduct_per_day', 'Trừ mỗi ngày nghỉ'], ['bh_salary', 'Lương đóng bảo hiểm'], ['dependents', 'Người phụ thuộc']]
export default function MucLuong() {
  const vai = getRoleLabel, [xem, setXem] = useState('cung'), [q, setQ] = useState('')
  const [d, tai, hong] = useTai(async () => {
    if (xem === 'hh') return { xem, l: mang(await getCommissionRates()).map(r => ({ ...r, id: r.role })) }
    if (xem === 'dg') return { xem, l: mang(await getServiceTua()) }
    const [u, c] = await Promise.all([getAllUsers(), getSalaryConfigs()]), m = Object.fromEntries(mang(c).map(x => [x.user, x]))
    return { xem, l: mang(u).map(x => ({ id: x.id, name: x.display_name ?? x.name, role: x.role, c: m[x.id] ?? {} })) }
  }, xem)
  const xong = async (goi, ten) => { await goi; toast.success(`Đã lưu ${ten}`); await tai() }, o = (key, label, lay, luu, more = {}) => ({ key, label, num: true, sort: r => Number(lay(r) || 0), render: r => vnd(lay(r)), edit: { type: 'number', can: () => true, value: r => Number(lay(r) || 0), save: luu }, ...more })
  const luuCung = (r, v) => xong(updateSalaryConfig(r.id, { ...Object.fromEntries(CUNG.map(([k]) => [k, Number(r.c[k] ?? 0)])), ...v }), `lương ${r.name}`), luuHH = (r, v) => xong(updateCommissionRate(r.role, { percent: r.percent, percent_upsale: r.percent_upsale, note: r.note, ...v }), r.role_display)
  const COT = {
    cung: () => [{ key: 'ten', label: 'Nhân sự', lock: true, sort: r => r.name, render: r => <><b>{r.name}</b><div className="kh-mu kh-sm">{vai(r.role)}</div></> }, ...CUNG.map(([k, l]) => o(k, l, r => r.c[k], (r, v) => luuCung(r, { [k]: so(v) }), k === 'dependents' ? { render: r => r.c[k] ?? 0 } : k === 'bh_salary' ? { render: r => (Number(r.c[k]) ? vnd(r.c[k]) : <span className="kh-mu">theo P1</span>) } : {}))],
    hh: () => [{ key: 'ten', label: 'Vai trò', lock: true, sort: r => r.role_display, render: r => <b>{r.role_display}</b> }, ...[['percent', '% thường'], ['percent_upsale', '% bán thêm']].map(([k, l]) => o(k, l, r => r[k], (r, v) => luuHH(r, { [k]: so(v) }), { render: r => `${String(Number(r[k])).replace('.', ',')}%` })), { key: 'note', label: 'Ghi chú', min: 220, x: r => r.note, render: r => r.note || '—', edit: { type: 'text', can: () => true, value: r => r.note ?? '', save: (r, note) => luuHH(r, { note }) } }],
    dg: () => [{ key: 'ten', label: 'Dịch vụ', lock: true, sort: r => r.name, render: r => <b>{r.name}</b> }, { key: 'nhom', label: 'Nhóm', sort: r => r.category, render: r => r.category || '—' }, { key: 'gia', label: 'Đơn giá', num: true, sort: r => Number(r.unit_price), render: r => vnd(r.unit_price) }, o('tua', 'Tua một buổi', r => r.tua_rate, (r, v) => xong(updateServiceTua(r.id, { tua_rate: so(v) }), r.name))],
  }
  const NOTE = { cung: 'Lương đóng bảo hiểm để 0 thì lấy theo P1.', hh: 'Hoa hồng = tiền khách đã trả trong tháng × % của vai. Đơn bán thêm dùng cột % bán thêm.', dg: 'Mức mới dùng cho các buổi chia tua từ lúc sửa.' }
  return <Body>
    <div className="kh-fx"><Seg label="Bảng" value={xem} onChange={x => { setXem(x); setQ('') }} options={[['cung', 'Lương cứng từng người'], ['hh', '% hoa hồng'], ['dg', 'Đơn giá tua']]} /><Search value={q} onChange={setQ} /><span className="kh-mu">Bấm đúp vào ô để sửa, Enter để lưu. {NOTE[xem]}</span></div>
    {hong ? <Failed onRetry={tai} /> : d?.xem !== xem ? <Loading /> : <Bang key={xem} ten={`muc-${xem}`} sort="ten" columns={COT[xem]()} rows={d.l.filter(r => co(q, r.name, r.role_display, r.category, vai(r.role)))} empty="Không có dòng nào khớp." />}
  </Body>
}
