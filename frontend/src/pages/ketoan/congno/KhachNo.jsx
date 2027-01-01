/* Khách còn nợ, gộp theo khách hoặc từng đơn; hẹn ngày trả, bảng tuổi nợ, thu ngay tại dòng. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { getCongNo, getDebtSummary, setDue } from '../../../api/payments'
import TimeFilter, { OutsideNote } from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Btn, Failed, Kpis, Loading, Modal, Pick, Search, Seg, Tag } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { useCan } from '../../../store/configStore'
import { Bang, CoSoPick, Khach, cachNgay, co, mang, ngayVN, tien, tong, useTai, vnd } from '../chung'
import ThuNoKTModal from '../modals/ThuNoKTModal'

const han = c => (c.due_date ? cachNgay(c.due_date) : null), qua = c => han(c) != null && han(c) < 0
const Han = ({ n }) => (n == null ? <Tag plain>Chưa hẹn</Tag> : n < 0 ? <Tag plain tone="rd">Quá {-n} ngày</Tag> : n < 8 ? <Tag plain tone="wa">{n ? `Còn ${n} ngày` : 'Hôm nay'}</Tag> : <Tag plain>Chưa đến hạn</Tag>)
const TUOI = [['Chưa hẹn ngày', n => n == null], ['Chưa đến hạn', n => n > 7], ['Đến hạn trong 7 ngày', n => n != null && n >= 0 && n <= 7], ['Quá hạn 1 đến 7 ngày', n => n != null && n < 0 && n >= -7], ['Quá hạn 8 đến 30 ngày', n => n < -7 && n >= -30], ['Quá hạn 31 đến 60 ngày', n => n < -30 && n >= -60], ['Quá hạn 61 đến 90 ngày', n => n < -60 && n >= -90], ['Quá hạn trên 90 ngày', n => n < -90]]
const LOC = { '': () => true, qua: x => x.han != null && x.han < 0, toi: x => x.han != null && x.han >= 0 && x.han <= 7, chua: x => x.han == null }

export default function KhachNo({ clinics }) {
  const can = useCan(), t = useTimeRange('kt-congno', { def: 'all' }), [xem, setXem] = useState('khach'), [loc, setLoc] = useState(''), [q, setQ] = useState(''), [ban, setBan] = useState(''), [cs, setCs] = useState(null), [hop, setHop] = useState(null), [so] = useTai(() => getDebtSummary().then(r => r.data).catch(() => null))
  const [d, tai, hong] = useTai(() => getCongNo().then(r => mang(r).map(c => ({ ...c, id: c.contract_id, han: han(c) }))))
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const tim = !!q.trim(), goc = d.filter(c => (!cs || c.clinic_id === cs) && (!ban || c.seller_name === ban)), don = goc.filter(c => (tim ? co(q, c.customer_name, c.customer_phone, c.contract_no) : t.has(c.created_at))), m = new Map()
  don.forEach(c => { if (!m.has(c.customer_id)) m.set(c.customer_id, []); m.get(c.customer_id).push(c) })
  const khach = [...m].map(([id, l]) => { const h = l.map(c => c.han).filter(x => x != null); return { id, l, customer_id: id, customer_name: l[0].customer_name, customer_phone: l[0].customer_phone, remaining: tong(l, 'remaining'), qua: tong(l.filter(qua), 'remaining'), han: h.length ? Math.min(...h) : null, due_date: l.map(c => c.due_date).filter(Boolean).sort()[0] ?? null, ban: [...new Set(l.map(c => c.seller_name).filter(Boolean))].join(', '), last: l.map(c => c.last_paid).filter(Boolean).sort((a, b) => (a[0] < b[0] ? 1 : -1))[0] } })
  const rows = (xem === 'khach' ? khach : don).filter(LOC[loc]), sua = can('payments.create'), nk = f => new Set(don.filter(f).map(c => c.customer_id)).size
  const luu = async (c, v) => { await setDue(c.contract_id, v || null); toast.success(v ? `Đã hẹn trả ngày ${ngayVN(v)}` : 'Đã bỏ hẹn'); await tai() }
  const lan = r => (r.last ?? r.last_paid ? `${ngayVN((r.last ?? r.last_paid)[0])}, ${vnd((r.last ?? r.last_paid)[1])}` : ''), kh = { key: 'kh', label: 'Khách hàng', lock: true, min: 150, sort: r => r.customer_name, x: r => `${r.customer_name} ${r.customer_phone}`, render: r => <Khach id={r.customer_id} ten={r.customer_name} phu={r.customer_phone} /> }
  const motDon = r => (r.l ? (r.l.length === 1 ? r.l[0] : null) : r), hen = { key: 'hen', label: xem === 'khach' ? 'Hẹn trả sớm nhất' : 'Hẹn trả', sort: r => r.due_date, x: r => (r.due_date ? ngayVN(r.due_date) : ''), render: r => ngayVN(r.due_date), edit: { type: 'date', can: r => sua && !!motDon(r), value: r => r.due_date ?? '', save: (r, v) => luu(motDon(r), v) } }
  const tuoi = { key: 'tuoi', label: 'Tuổi nợ', sort: r => (r.han == null ? 99999 : r.han), x: r => (r.han == null ? 'Chưa hẹn' : r.han < 0 ? `Quá ${-r.han} ngày` : `Còn ${r.han} ngày`), render: r => <Han n={r.han} /> }, cuoi = { key: 'lan', label: 'Lần trả gần nhất', x: lan, render: r => lan(r) || '—' }
  const cot = xem === 'khach' ? [kh, tien('no', 'Còn nợ', r => r.remaining, { render: r => <b className="kh-bad">{vnd(r.remaining)}</b> }), tien('qua', 'Trong đó quá hạn', r => r.qua), hen, tuoi, { key: 'don', label: 'Đơn còn nợ', x: r => r.l.map(c => c.contract_no).join(', '), render: r => <span className="kh-fx" style={{ gap: 6 }}>{r.l.map(c => <OrderNo key={c.id} id={c.id} no={c.contract_no} onChanged={tai} />)}</span> }, cuoi, { key: 'ban', label: 'Người bán', sort: r => r.ban, render: r => r.ban || '—' }]
    : [{ key: 'ma', label: 'Mã đơn', lock: true, sort: r => r.contract_no, render: r => <OrderNo id={r.id} no={r.contract_no} onChanged={tai} /> }, kh, { key: 'ngay', label: 'Ngày đơn', sort: r => r.created_at, x: r => ngayVN(r.created_at), render: r => ngayVN(r.created_at) }, tien('tong', 'Tổng đơn', r => r.final_amount), tien('thu', 'Đã thu', r => r.paid), tien('no', 'Còn nợ', r => r.remaining, { render: r => <b className="kh-bad">{vnd(r.remaining)}</b> }), hen, tuoi, cuoi, { key: 'ban', label: 'Người bán', sort: r => r.seller_name, render: r => r.seller_name || '—' }]
  const thu = c => setHop({ thu: c })
  return <Body>
    <Kpis items={[{ label: 'Tổng còn nợ', value: vnd(tong(don, 'remaining')), sub: `${m.size} khách, ${don.length} đơn`, onClick: () => setLoc('') }, { label: 'Quá hạn', value: vnd(tong(don.filter(qua), 'remaining')), sub: `${nk(qua)} khách`, tone: don.some(qua) ? 'rd' : '', onClick: () => setLoc('qua') }, { label: 'Đến hạn trong 7 ngày', value: vnd(tong(don.filter(LOC.toi), 'remaining')), tone: don.some(LOC.toi) ? 'wa' : '', onClick: () => setLoc('toi') }, { label: 'Chưa hẹn ngày trả', value: vnd(tong(don.filter(LOC.chua), 'remaining')), onClick: () => setLoc('chua') }, ...(so ? [{ label: 'Đã thu nợ 30 ngày', value: vnd(so.collected), sub: `${so.times} lần thu`, tone: so.times ? 'ok' : '' }] : [])]} />
    <div className="kh-fx"><Seg label="Hạn trả" value={loc} onChange={setLoc} options={[['', 'Tất cả'], ['qua', 'Quá hạn'], ['toi', 'Sắp đến hạn'], ['chua', 'Chưa hẹn']]} /><Seg label="Cách xem" value={xem} onChange={setXem} options={[['khach', 'Gộp theo khách'], ['don', 'Từng đơn']]} /><Search value={q} onChange={setQ} placeholder="Tìm tên, SĐT, mã đơn" /><TimeFilter t={t} searching={tim} /><Pick all="Mọi người bán" value={ban} onChange={setBan} options={[...new Set(d.map(c => c.seller_name).filter(Boolean))].sort().map(x => [x, x])} /><CoSoPick list={clinics} value={cs} onChange={setCs} /><span className="kh-r"><Btn onClick={() => setHop({ tuoi: 1 })}>Bảng tuổi nợ</Btn></span></div>
    {!tim && <OutsideNote n={goc.length - don.length} what="đơn còn nợ" onShow={t.showAll} />}
    <Bang key={xem} ten={xem === 'khach' ? 'khach-no' : 'don-no'} sort="tuoi" columns={cot} rows={rows} empty="Không có khách nợ nào khớp." actions={sua ? r => <span className="kh-fx" style={{ flexWrap: 'nowrap', justifyContent: 'flex-end' }}>{r.l?.length > 1 && <Btn s onClick={() => setHop({ hen: r })}>Hẹn trả</Btn>}<Btn s p onClick={() => (r.l?.length > 1 ? setHop({ chon: r }) : thu(motDon(r)))}>Thu</Btn></span> : undefined} />
    {hop?.tuoi && <Modal title="Tuổi nợ" onClose={() => setHop(null)}><div className="kh-mu">Mỗi khách xếp một lần theo hạn sớm nhất.</div><table className="kt-b"><thead><tr><th>Nhóm</th><th>Khách</th><th>Số tiền</th></tr></thead><tbody>{TUOI.map(([l, f]) => { const x = khach.filter(k => f(k.han)); return <tr key={l}><td>{l}</td><td>{x.length}</td><td>{vnd(tong(x, 'remaining'))}</td></tr> })}<tr><td><b>Tổng</b></td><td><b>{khach.length}</b></td><td><b>{vnd(tong(khach, 'remaining'))}</b></td></tr></tbody></table></Modal>}
    {hop?.chon && <Modal title={`Thu tiền ${hop.chon.customer_name}`} onClose={() => setHop(null)}><div className="kh-mu">Khách còn nợ {hop.chon.l.length} đơn, chọn đơn khách trả lần này.</div>{hop.chon.l.map(c => <div key={c.id} className="kh-fx"><b>{c.contract_no}</b><Han n={c.han} /><span className="kh-r">{vnd(c.remaining)}</span><Btn s p onClick={() => thu(c)}>Thu đơn này</Btn></div>)}</Modal>}
    {hop?.hen && <HenTra r={hop.hen} onClose={() => setHop(null)} luu={luu} />}
    {hop?.thu && <ThuNoKTModal contract={hop.thu} onClose={() => setHop(null)} onDone={() => { setHop(null); tai() }} />}
  </Body>
}
/** Khách nợ nhiều đơn thì hẹn riêng từng đơn. */
function HenTra({ r, onClose, luu }) {
  const [v, setV] = useState(() => Object.fromEntries(r.l.map(c => [c.id, c.due_date ?? '']))), doi = r.l.filter(c => v[c.id] !== (c.due_date ?? ''))
  return <Modal title={`Hẹn trả của ${r.customer_name}`} ready={doi.length > 0} onClose={onClose} onSubmit={async () => { for (const c of doi) await luu(c, v[c.id]) }}>{r.l.map(c => <label key={c.id} className="kh-fx"><b>{c.contract_no}</b><span className="kh-mu">còn {vnd(c.remaining)}</span><input type="date" className="kh-in w0 kh-r" aria-label={`Hẹn trả đơn ${c.contract_no}`} value={v[c.id]} onChange={e => setV({ ...v, [c.id]: e.target.value })} /></label>)}</Modal>
}
