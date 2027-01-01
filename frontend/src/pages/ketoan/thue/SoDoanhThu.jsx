/* Sổ doanh thu theo nhóm thuế. Số thuế chỉ để ước tính, tờ khai vẫn làm bên MISA. */
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getRevenueBook } from '../../../api/payments'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Btn, Failed, Kpis, Loading, Modal, Pick, Search, Tag } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { useCan } from '../../../store/configStore'
import NhomThue from '../../cai-dat/NhomThue'
import '../../cai-dat/caidat.css'
import { inGiay } from '../../kham/InPhieu'
import { Bang, CoSoPick, Khach, co, mang, ngayVN, tien, tong, useTai, vnd } from '../chung'

const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c])), muc = r => (r.rate == null ? 'Không chịu thuế' : `${String(r.rate).replace('.', ',')}%`)
export default function SoDoanhThu({ clinics }) {
  const nav = useNavigate(), can = useCan(), t = useTimeRange('kt-sothue', { def: 'mo' }), [nhom, setNhom] = useState(''), [cs, setCs] = useState(null), [q, setQ] = useState(''), [xep, setXep] = useState(false), [d, tai, hong] = useTai(() => getRevenueBook({ ...t.params, clinic_id: cs || undefined }).then(mang), JSON.stringify([t.params, cs]))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const rows = d.filter(r => (!nhom || r.group === nhom) && co(q, r.code, r.customer_name, r.text, r.invoice)), ho = d.some(r => r.regime === 'household'), nh = [...new Map(d.map(r => [r.group, r.group_name]))]
  const theo = [...rows.reduce((m, r) => { const k = `${r.group}|${r.rate}`, x = m.get(k) ?? { ten: r.group_name, muc: muc(r), dt: 0, vat: 0, pit: 0 }; x.dt += r.amount; x.vat += r.vat; x.pit += r.pit; return m.set(k, x) }, new Map()).values()]
  const cot = [{ key: 'ngay', label: 'Ngày', lock: true, sort: r => r.date, x: r => ngayVN(r.date), render: r => ngayVN(r.date) }, { key: 'ct', label: 'Chứng từ', sort: r => r.code, render: r => (r.back ? <b>{r.code}</b> : <OrderNo id={r.contract_id} no={r.code} onChanged={tai} />) }, { key: 'kh', label: 'Khách hàng', sort: r => r.customer_name, render: r => <Khach id={r.customer_id} ten={r.customer_name} /> }, { key: 'nd', label: 'Nội dung', min: 200, x: r => r.text, render: r => r.text }, { key: 'nhom', label: 'Nhóm thuế', sort: r => r.group_name, render: r => <Tag>{r.group_name}</Tag> }, tien('dt', 'Doanh thu', r => r.amount, { render: r => <span className={r.back ? 'kh-bad' : ''}>{vnd(r.amount)}</span> }), { key: 'muc', label: 'Mức', num: true, x: muc, render: muc }, tien('vat', 'Thuế GTGT', r => r.vat), ...(ho ? [tien('pit', 'Thuế TNCN', r => r.pit)] : []), { key: 'hd', label: 'Hoá đơn', sort: r => r.invoice, render: r => r.invoice || '—' }]
  const inSo = () => inGiay('Sổ doanh thu', `<section><b>${esc(clinics.find(c => c.id === cs)?.name ?? (clinics.length === 1 ? clinics[0].name : ''))}</b><h1>${ho ? 'Sổ doanh thu bán hàng hoá, dịch vụ' : 'Sổ chi tiết bán hàng'}</h1><div class="p">${esc(t.text || 'Mọi thời gian')}</div><table><tr><th>Ngày</th><th>Chứng từ</th><th>Diễn giải</th><th>Nhóm</th><th class="n">Doanh thu</th><th class="n">Thuế GTGT</th>${ho ? '<th class="n">Thuế TNCN</th>' : ''}</tr>${[...rows].sort((a, b) => (a.date < b.date ? -1 : 1)).map(r => `<tr><td>${ngayVN(r.date)}</td><td>${esc(r.code)}</td><td>${esc(r.customer_name)}, ${esc(r.text)}</td><td>${esc(r.group_name)}</td><td class="n">${vnd(r.amount)}</td><td class="n">${vnd(r.vat)}</td>${ho ? `<td class="n">${vnd(r.pit)}</td>` : ''}</tr>`).join('')}<tr><th colspan="4">Cộng</th><th class="n">${vnd(tong(rows, 'amount'))}</th><th class="n">${vnd(tong(rows, 'vat'))}</th>${ho ? `<th class="n">${vnd(tong(rows, 'pit'))}</th>` : ''}</tr></table><table><tr><td style="height:90px;text-align:center">Người ghi sổ</td><td style="text-align:center">${ho ? 'Đại diện hộ kinh doanh' : 'Kế toán trưởng'}</td></tr></table></section>`, 'a4')
  return <Body>
    <Kpis items={[{ label: 'Doanh thu', value: vnd(tong(rows, 'amount')), sub: `${rows.length} dòng` }, ...theo.map(x => ({ label: `${x.ten}, ${x.muc.toLowerCase()}`, value: vnd(x.dt), sub: x.vat || x.pit ? `Thuế ${vnd(x.vat + x.pit)}` : 'Không có thuế' })), { label: 'Thuế ước tính', value: vnd(tong(rows, 'vat') + tong(rows, 'pit')), tone: 'wa', sub: ho ? 'GTGT và TNCN theo tỷ lệ doanh thu' : 'GTGT đã gồm trong giá' }]} />
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm chứng từ, khách, hoá đơn" /><TimeFilter t={t} /><Pick all="Mọi nhóm thuế" value={nhom} onChange={setNhom} options={nh} /><CoSoPick list={clinics} value={cs} onChange={setCs} /><span className="kh-r kh-fx"><Btn onClick={() => setXep(true)}>Xếp nhóm thuế</Btn><Btn disabled={!rows.length} onClick={inSo}>In sổ</Btn></span></div>
    <div className="kh-note kh-fx">Số thuế để ước tính, không thay tờ khai. Loại hình nộp thuế và mức thuế đặt trong Cài đặt.{can('settings.update') && <button type="button" className="kh-lnk" onClick={() => nav('/cai-dat?trang=thue-gtgt')}>Mở Cài đặt</button>}</div>
    <Bang ten="so-doanh-thu" sort="ngay:desc" columns={cot} rows={rows} empty="Không có doanh thu trong khoảng này." />
    {xep && <Modal title="Xếp nhóm thuế" width={760} onClose={() => { setXep(false); tai() }}><NhomThue /></Modal>}
  </Body>
}
