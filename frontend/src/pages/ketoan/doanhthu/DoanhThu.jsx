/* Doanh thu theo đơn đã duyệt, tính theo ngày duyệt hoặc ngày tạo, so được với kỳ trước. */
import { useEffect, useState } from 'react'
import { getAllContracts } from '../../../api/ketoan'
import TimeFilter, { Compare } from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Failed, Kpis, Loading, Pick, Search, Tag } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { catalogOptions, useCatalog } from '../../../store/configStore'
import { Bang, CoSoPick, co, cotKhach, ngayVN, phan, tien, tong, useTai, vnd } from '../chung'

const MOC = [['approved', 'Ngày duyệt đơn'], ['created', 'Ngày tạo đơn']], nguoi = c => c.nguoi_ban_name || c.created_by_name
export default function DoanhThu({ clinics }) {
  const t = useTimeRange('doanhthu', { def: 'mo', bases: MOC }), nhomThue = useCatalog('tax_group'), [q, setQ] = useState(''), [nhom, setNhom] = useState(''), [ban, setBan] = useState(''), [cs, setCs] = useState(null), [truoc, setTruoc] = useState(null)
  const lay = p => getAllContracts({ approval_status: 'approved', basis: t.base, ...p }), [d, tai, hong] = useTai(() => lay(t.params), JSON.stringify([t.params, t.base])), kt = JSON.stringify([t.prevParams, t.base])
  useEffect(() => { let on = true; setTruoc(null); if (t.prevParams) lay(t.prevParams).then(x => on && setTruoc(x)).catch(() => {}); return () => { on = false } }, [kt]) // eslint-disable-line react-hooks/exhaustive-deps
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const khop = c => (!nhom || c.tax_groups?.includes(nhom)) && (!ban || nguoi(c) === ban) && (!cs || c.clinic === cs) && co(q, c.contract_no, c.customer_name, c.customer_phone), rows = d.filter(khop), cu = truoc?.filter(khop), ten = k => nhomThue.find(x => x.code === k)?.name ?? k
  const so = (label, k, tone, sub) => { const n = tong(rows, k); return { label, value: vnd(n), tone, sub: <>{sub?.(n)}<Compare t={t} now={n} prev={cu && tong(cu, k)} fmt={vnd} /></> } }, dt = tong(rows, 'final_amount')
  const cot = [{ key: 'ma', label: 'Mã đơn', lock: true, sort: c => c.contract_no, render: c => <OrderNo id={c.id} no={c.contract_no} onChanged={tai} /> }, { key: 'duyet', label: 'Ngày duyệt', sort: c => c.approved_at, x: c => ngayVN(c.approved_at), render: c => ngayVN(c.approved_at) }, { key: 'tao', label: 'Ngày tạo', hide: true, sort: c => c.created_at, x: c => ngayVN(c.created_at), render: c => ngayVN(c.created_at) }, cotKhach(),
    { key: 'dv', label: 'Dịch vụ, hàng', min: 170, x: c => c.item_names, render: c => c.item_names || '—' }, { key: 'nhom', label: 'Nhóm thuế', x: c => (c.tax_groups ?? []).map(ten).join(', '), render: c => <span className="kh-fx" style={{ gap: 4 }}>{(c.tax_groups ?? []).map(k => <Tag key={k}>{ten(k)}</Tag>)}</span> }, tien('goc', 'Trước giảm', c => c.total_amount, { hide: true }), tien('dt', 'Doanh thu', c => c.final_amount, { render: c => <b>{vnd(c.final_amount)}</b> }), tien('tra', 'Khách đã trả', c => c.thuc_thu), tien('gn', 'Chờ giải ngân', c => c.cho_giai_ngan), tien('no', 'Còn nợ', c => c.con_no, { render: c => (Number(c.con_no) > 0 ? <span className="kh-bad">{vnd(c.con_no)}</span> : '0đ') }), tien('phi', 'Phí thẻ, trả góp', c => c.phi, { hide: true }), tien('ve', 'Thực về', c => c.thuc_ve_bank, { hide: true }),
    { key: 'ht', label: 'Hình thức', x: c => c.httt_thuc_te, render: c => c.httt_thuc_te || '—' }, { key: 'ban', label: 'Người bán', sort: nguoi, render: c => nguoi(c) || '—' }, { key: 'dy', label: 'Người duyệt', hide: true, sort: c => c.approved_by_name, render: c => c.approved_by_name || '—' }, { key: 'cs', label: 'Cơ sở', hide: true, sort: c => c.clinic_name, render: c => c.clinic_name || '—' }, { key: 'hd', label: 'Hoá đơn', sort: c => c.invoice_no, render: c => c.invoice_no || '—' }]
  return <Body>
    <Kpis items={[so('Doanh thu đã duyệt', 'final_amount', '', () => `${rows.length} đơn`), so('Khách đã trả', 'thuc_thu', 'ok', n => phan(n, dt)), so('Chờ giải ngân', 'cho_giai_ngan', ''), so('Còn nợ', 'con_no', 'wa', () => `${rows.filter(c => Number(c.con_no) > 0).length} đơn`), so('Phí thẻ, trả góp', 'phi', ''), so('Đã hoàn khách', 'refunded', '')]} />
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm mã đơn, tên, SĐT" /><TimeFilter t={t} compare /><Pick all="Mọi nhóm thuế" value={nhom} onChange={setNhom} options={catalogOptions(nhomThue, nhom).map(o => [o.value, o.label])} /><Pick all="Mọi người bán" value={ban} onChange={setBan} options={[...new Set(d.map(nguoi).filter(Boolean))].sort().map(x => [x, x])} /><CoSoPick list={clinics} value={cs} onChange={setCs} /></div>
    <Bang ten="doanh-thu" sort="duyet:desc" columns={cot} rows={rows} empty="Không có đơn nào trong khoảng này." />
  </Body>
}
