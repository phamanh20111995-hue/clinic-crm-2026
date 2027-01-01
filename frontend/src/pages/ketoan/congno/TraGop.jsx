/* Trả góp bên thứ ba: khách đã xong nợ, phòng khám chờ công ty tài chính, ngân hàng giải ngân. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { confirmInstallment, confirmInstallmentsBatch, getInstallments } from '../../../api/payments'
import { Body, Btn, Failed, Field, Kpis, Loading, Modal, Pick, Search, Seg, Tag } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { useCan } from '../../../store/configStore'
import { Bang, cachNgay, co, homNay, mang, ngayVN, tien, tong, useTai, vnd } from '../chung'

export default function TraGop() {
  const ghi = useCan()('cashbook.manage'), [xem, setXem] = useState('cho'), [q, setQ] = useState(''), [ben, setBen] = useState(''), [chon, setChon] = useState([]), [hoi, setHoi] = useState(null), [d, tai, hong] = useTai(() => getInstallments().then(mang))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const cho = d.filter(i => i.status !== 'da_ve'), rows = (xem === 'cho' ? cho : d.filter(i => i.status === 'da_ve')).filter(i => (!ben || i.provider === ben) && co(q, i.customer_name, i.contract_no, i.ref_no)), tre = cho.filter(i => i.expected_date && cachNgay(i.expected_date) < 0)
  const cot = [{ key: 'kh', label: 'Khách hàng', lock: true, sort: i => i.customer_name, render: i => <b>{i.customer_name}</b> }, { key: 'ma', label: 'Mã đơn', sort: i => i.contract_no, render: i => <OrderNo id={i.contract_id} no={i.contract_no} onChanged={tai} /> }, { key: 'ben', label: 'Bên trả góp', sort: i => i.provider, render: i => i.provider || '—' }, { key: 'loai', label: 'Loại', hide: true, x: i => i.provider_type_display, render: i => i.provider_type_display ?? i.provider_type ?? '—' }, { key: 'hs', label: 'Mã hồ sơ', x: i => i.ref_no, render: i => i.ref_no || '—' }, tien('goc', 'Số tiền', i => i.principal), tien('phi', 'Phòng khám chịu phí', i => Number(i.principal) - Number(i.pk_net)), tien('ve', 'Thực về', i => i.pk_net, { render: i => <b>{vnd(i.pk_net)}</b> }),
    { key: 'ngay', label: xem === 'cho' ? 'Dự kiến về' : 'Ngày về', sort: i => (xem === 'cho' ? i.expected_date : i.actual_date), x: i => ngayVN(xem === 'cho' ? i.expected_date : i.actual_date), render: i => <>{ngayVN(xem === 'cho' ? i.expected_date : i.actual_date)} {xem === 'cho' && i.expected_date && cachNgay(i.expected_date) < 0 && <Tag plain tone="rd">Trễ {-cachNgay(i.expected_date)} ngày</Tag>}</> }]
  const nhieu = rows.filter(i => chon.includes(i.id))
  return <Body>
    <Kpis items={[{ label: 'Chờ về', value: vnd(tong(cho, 'pk_net')), sub: `${cho.length} khoản`, tone: cho.length ? 'wa' : '' }, { label: 'Trễ so với dự kiến', value: vnd(tong(tre, 'pk_net')), sub: `${tre.length} khoản`, tone: tre.length ? 'rd' : '' }, { label: 'Phòng khám chịu phí', value: vnd(tong(cho, i => Number(i.principal) - Number(i.pk_net))) }]} />
    <div className="kh-fx"><Seg label="Tình trạng" value={xem} onChange={x => { setXem(x); setChon([]) }} options={[['cho', `Chờ về ${cho.length}`], ['da', 'Đã về']]} /><Search value={q} onChange={setQ} placeholder="Tìm khách, mã đơn, mã hồ sơ" /><Pick all="Mọi bên trả góp" value={ben} onChange={setBen} options={[...new Set(d.map(i => i.provider).filter(Boolean))].map(x => [x, x])} />{nhieu.length > 0 && <span className="kh-r"><Btn p onClick={() => setHoi(nhieu)}>Ghi {nhieu.length} khoản đã về, {vnd(tong(nhieu, 'pk_net'))}</Btn></span>}</div>
    <Bang key={xem} ten={`tra-gop-${xem}`} sort={xem === 'cho' ? 'ngay' : 'ngay:desc'} columns={cot} rows={rows} empty={xem === 'cho' ? 'Không có khoản nào chờ về.' : 'Chưa có khoản nào đã về.'} {...(xem === 'cho' && ghi ? { picked: chon, onPick: setChon, actions: i => <Btn s p onClick={() => setHoi([i])}>Đã về</Btn> } : {})} />
    {hoi && <DaVe so={tong(hoi, 'pk_net')} ten={hoi.length === 1 ? `${hoi[0].customer_name}, ${hoi[0].provider}` : `${hoi.length} khoản trả góp`} onClose={() => setHoi(null)} luu={async ngay => { await (hoi.length === 1 ? confirmInstallment(hoi[0].id, { actual_date: ngay }) : confirmInstallmentsBatch(hoi.map(i => i.id), ngay)); toast.success('Đã ghi tiền về'); setChon([]); tai() }} />}
  </Body>
}
/** Hỏi ngày tiền về ngân hàng. */
export function DaVe({ ten, so, luu, onClose }) {
  const [ngay, setNgay] = useState(homNay())
  return <Modal title="Ghi tiền đã về" submitText="Đã về" width={460} ready={!!ngay && ngay <= homNay()} onClose={onClose} onSubmit={() => luu(ngay)}><div>{ten}: <b>{vnd(so)}</b></div><Field label="Ngày tiền vào tài khoản" need><input type="date" className="kh-in" max={homNay()} value={ngay} onChange={e => setNgay(e.target.value)} /></Field></Modal>
}
