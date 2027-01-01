/* Sổ thu tiền: mỗi lần khách trả tiền, đặt cọc, được hoàn là một dòng. */
import { useState } from 'react'
import { getReceipts } from '../../../api/payments'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Btn, Failed, Kpis, Loading, Pick, Search, Tag } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { inGiay } from '../../kham/InPhieu'
import { Bang, CoSoPick, co, cotKhach, lucVN, mang, ngayVN, tien, tong, useTai, vnd } from '../chung'

const HT = [['cash', 'Tiền mặt'], ['transfer', 'Chuyển khoản'], ['card', 'Thẻ, QR'], ['installment', 'Trả góp']], LOAI = { thu: 'Thu đơn', coc: 'Nhận cọc', hoan: 'Hoàn khách' }, XN = { cho_xac_nhan: ['Chờ xác nhận', 'wa'], da_xac_nhan: ['Đã xác nhận', 'ok'], lech: ['Lệch', 'rd'] }
const cach = r => HT.filter(([k]) => r[k]).map(([k, l], _, a) => (a.length > 1 ? `${l} ${vnd(Math.abs(r[k]))}` : l)).join(', ')
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
const inPhieu = r => inGiay(`Phiếu ${r.code}`, `<section><h1>${r.kind === 'hoan' ? 'Phiếu chi hoàn khách' : 'Phiếu thu'}</h1><div class="p">Số ${esc(r.code)}, ngày ${ngayVN(r.date)}</div><table>${[['Khách hàng', r.customer_name], ['Điện thoại', r.customer_phone], ['Nội dung', r.kind === 'coc' ? `Đặt cọc${r.note ? `: ${r.note}` : ''}` : `${LOAI[r.kind]} ${r.contract_no}`], ['Hình thức', cach(r)], ['Số tiền', vnd(Math.abs(r.total))], ['Người ghi', r.by_name]].map(([a, b]) => `<tr><th>${a}</th><td>${esc(b)}</td></tr>`).join('')}</table><table><tr><td style="height:90px;text-align:center">${r.kind === 'hoan' ? 'Người nhận tiền' : 'Người nộp tiền'}</td><td style="text-align:center">Người lập phiếu</td></tr></table></section>`)

export default function SoThu({ clinics }) {
  const t = useTimeRange('kt-thu', { def: 'mo' }), [q, setQ] = useState(''), [ht, setHt] = useState(''), [loai, setLoai] = useState(''), [ai, setAi] = useState(''), [xn, setXn] = useState(''), [cs, setCs] = useState(null), tim = !!q.trim()
  const [d, tai, hong] = useTai(() => getReceipts({ ...(tim ? {} : t.params), clinic_id: cs || undefined }).then(mang), JSON.stringify([tim, t.params, cs]))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const rows = d.filter(r => (!ht || r[ht]) && (!loai || r.kind === loai) && (!ai || r.by_name === ai) && (!xn || r.status === xn) && co(q, r.code, r.contract_no, r.customer_name, r.customer_phone, r.ref)), vao = rows.filter(r => r.kind !== 'hoan'), so = (label, ...k) => ({ label, value: vnd(k.reduce((n, x) => n + tong(vao, x), 0)) })
  const cot = [{ key: 'ma', label: 'Mã phiếu', lock: true, sort: r => r.code, render: r => <b>{r.code}</b> }, { key: 'ngay', label: 'Ngày thu', sort: r => `${r.date}${r.at}`, x: r => ngayVN(r.date), render: r => <>{ngayVN(r.date)}<div className="kh-mu kh-sm">ghi {lucVN(r.at)}</div></> }, { key: 'loai', label: 'Loại', sort: r => LOAI[r.kind], render: r => LOAI[r.kind] }, { key: 'don', label: 'Mã đơn', sort: r => r.contract_no, render: r => (r.contract_id ? <OrderNo id={r.contract_id} no={r.contract_no} onChanged={tai} /> : '—') }, cotKhach(),
    { key: 'ht', label: 'Hình thức', x: cach, render: r => cach(r) || '—' }, ...HT.map(([k, l]) => tien(k, l, r => r[k], { hide: true })), tien('tong', 'Số tiền', r => r.total, { render: r => <b className={r.total < 0 ? 'kh-bad' : ''}>{vnd(r.total)}</b> }), { key: 'ai', label: 'Người ghi', sort: r => r.by_name, render: r => r.by_name || '—' }, { key: 'gd', label: 'Mã giao dịch', x: r => r.ref, render: r => r.ref || '—' }, { key: 'gc', label: 'Ghi chú', hide: true, x: r => r.note, render: r => r.note || '—' }, { key: 'xn', label: 'Kế toán', sort: r => XN[r.status]?.[0], render: r => <Tag plain tone={XN[r.status]?.[1]}>{XN[r.status]?.[0]}</Tag> }]
  return <Body>
    <Kpis items={[{ ...so('Đã thu', 'total'), tone: 'ok', sub: `${vao.length} lần thu, nhận cọc` }, so('Tiền mặt', 'cash'), so('Chuyển khoản', 'transfer'), so('Thẻ, trả góp', 'card', 'installment'), { label: 'Đã hoàn khách', value: vnd(-tong(rows.filter(r => r.kind === 'hoan'), 'total')), tone: rows.some(r => r.kind === 'hoan') ? 'rd' : '' }]} />
    <div className="kh-fx"><Search value={q} onChange={setQ} placeholder="Tìm mã phiếu, đơn, khách, mã giao dịch" /><TimeFilter t={t} searching={tim} /><Pick all="Mọi loại" value={loai} onChange={setLoai} options={Object.entries(LOAI)} /><Pick all="Mọi hình thức" value={ht} onChange={setHt} options={HT} /><Pick all="Mọi người ghi" value={ai} onChange={setAi} options={[...new Set(d.map(r => r.by_name).filter(Boolean))].sort().map(x => [x, x])} /><Pick all="Kế toán: tất cả" value={xn} onChange={setXn} options={Object.entries(XN).map(([k, [l]]) => [k, l])} /><CoSoPick list={clinics} value={cs} onChange={setCs} /></div>
    <Bang ten="so-thu-tien" sort="ngay:desc" columns={cot} rows={rows} empty="Không có lần thu nào khớp." actions={r => <Btn s onClick={() => inPhieu(r)}>In phiếu</Btn>} />
  </Body>
}
