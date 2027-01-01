/* Sổ quỹ tiền mặt: mỗi cơ sở một két. Phát sinh, dòng tiền theo ngày, nhật ký. */
import { useState } from 'react'
import toast from 'react-hot-toast'
import { createCashDeposit, getCashBook } from '../../../api/expenses'
import { addCashEntry, getCashDays, getCashLog, voidCashEntry } from '../../../api/payments'
import TimeFilter from '../../../components/common/TimeFilter'
import useTimeRange from '../../../components/common/useTimeRange'
import { Body, Btn, Failed, Field, Kpis, Loading, Menu, Modal, Pick, Search, Seg, Tag } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { catalogOptions, useCatalog } from '../../../store/configStore'
import { Bang, CoSoPick, LyDo, Tien, co, homNay, lucVN, mang, ngayVN, tien, tong, useTai, vnd } from '../chung'

const LOAI = { thu: ['Thu đơn', 'ok', 1], coc: ['Nhận cọc', 'ok', 1], khac: ['Thu khác', 'ok', 1], chi: ['Chi', 'wa', -1], hoan: ['Hoàn cọc', 'rd', -1], hoan_don: ['Hoàn tiền', 'rd', -1], nop: ['Nộp ngân hàng', 'bl', -1] }
export default function SoQuy({ clinics, onTab }) {
  const t = useTimeRange('soquy', { def: 'today' }), [cs, setCs] = useState(null), [xem, setXem] = useState('ds'), [loai, setLoai] = useState(''), [q, setQ] = useState(''), [hop, setHop] = useState(null)
  const p = { ...t.params, clinic_id: cs || undefined }, khoa = JSON.stringify(p), [d, tai, hong] = useTai(() => getCashBook(p).then(r => ({ ...r.data, rows: r.data.rows.map((x, i) => ({ ...x, id: i })) })), khoa), [them, taiThem, hongThem] = useTai(() => (xem === 'ngay' ? getCashDays({ from: t.a || '2025-06-01', to: t.b || homNay(), clinic_id: p.clinic_id }) : xem === 'nk' ? getCashLog(p) : Promise.resolve({ data: null })).then(r => ({ xem, l: r.data })), khoa + xem)
  const lai = () => { tai(); taiThem() }
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const s = d.summary, noi = cs ?? d.clinic_id, rows = d.rows.filter(r => (!loai || r.kind === loai) && co(q, r.label, r.ref, r.by_name)), cho = d.rows.filter(r => r.wait)
  const cot = [{ key: 'ngay', label: 'Ngày', lock: true, sort: r => `${r.date}${r.at ?? ''}`, x: r => ngayVN(r.date), render: r => <>{ngayVN(r.date)}{r.at && <div className="kh-mu kh-sm">ghi {lucVN(r.at)}</div>}</> }, { key: 'loai', label: 'Loại', sort: r => LOAI[r.kind]?.[0], render: r => <Tag plain tone={LOAI[r.kind]?.[1]}>{LOAI[r.kind]?.[0]}</Tag> }, { key: 'nd', label: 'Nội dung', min: 220, x: r => r.label, render: r => r.label }, { key: 'ct', label: 'Chứng từ', x: r => r.ref, render: r => (r.contract_id ? <OrderNo id={r.contract_id} no={r.ref} onChanged={lai} /> : r.ref || '—') },
    tien('vao', 'Tiền vào', r => (LOAI[r.kind]?.[2] > 0 ? r.amount : 0), { render: r => (LOAI[r.kind]?.[2] > 0 ? <b className="kh-good">{vnd(r.amount)}</b> : '') }), tien('ra', 'Tiền ra', r => (LOAI[r.kind]?.[2] < 0 ? r.amount : 0), { render: r => (LOAI[r.kind]?.[2] < 0 ? <b className="kh-bad">{vnd(r.amount)}</b> : '') }), { key: 'ai', label: 'Người ghi', sort: r => r.by_name, render: r => r.by_name || '—' }, { key: 'xn', label: 'Kế toán', x: r => (r.wait ? 'Chờ xác nhận' : ''), render: r => (r.wait ? <Tag plain tone="wa">Chờ xác nhận</Tag> : <Tag plain tone="ok">Đã ghi</Tag>) }]
  const cotNgay = [{ key: 'ngay', label: 'Ngày', lock: true, sort: r => r.date, x: r => ngayVN(r.date), render: r => <button type="button" className="kh-lnk" onClick={() => onTab('chot', r.date, noi)}>{ngayVN(r.date)}</button> }, tien('dau', 'Đầu ngày', r => r.dau), tien('thu', 'Thu đơn, cọc', r => r.thu), tien('khac', 'Thu khác', r => r.khac), tien('chi', 'Chi, hoàn', r => r.chi), tien('nop', 'Nộp ngân hàng', r => r.nop), tien('con', 'Phải còn', r => r.con, { render: r => <b>{vnd(r.con)}</b> }), { key: 'dem', label: 'Đếm được', num: true, sort: r => r.dem, x: r => r.dem ?? '', render: r => (r.dem == null ? '—' : vnd(r.dem)) }, { key: 'lech', label: 'Lệch', num: true, sort: r => r.lech, x: r => r.lech ?? '', render: r => (r.lech == null ? '—' : r.lech ? <b className="kh-bad" title={r.note}>{r.lech > 0 ? '+' : ''}{vnd(r.lech)}</b> : 'Khớp') }, { key: 'chot', label: 'Chốt', x: r => (r.closed ? 'Đã chốt' : 'Chưa chốt'), render: r => (r.closed ? <Tag tone="ok">{r.by_name || 'Đã chốt'}</Tag> : <Tag>Chưa chốt</Tag>) }]
  const cotNk = [{ key: 'luc', label: 'Lúc', lock: true, sort: r => r.at, x: r => lucVN(r.at), render: r => lucVN(r.at) }, { key: 'ai', label: 'Người làm', sort: r => r.who, render: r => r.who }, { key: 'viec', label: 'Việc', min: 260, x: r => r.what, render: r => r.what }, { key: 'ly', label: 'Lý do, ghi chú', min: 180, x: r => r.reason, render: r => r.reason || '—' }]
  const phu = them?.xem === xem ? them.l : null
  return <Body>
    <Kpis items={[{ label: t.all ? 'Từ trước tới nay' : 'Đầu kỳ', value: vnd(s.so_du_dau), sub: s.anchor_date ? `theo lần đếm ${ngayVN(s.anchor_date)}` : undefined }, { label: 'Tiền vào', value: vnd(s.tong_thu + s.tong_coc + s.tong_khac), tone: 'ok', sub: `Đơn ${vnd(s.tong_thu)}, cọc ${vnd(s.tong_coc)}${s.tong_khac ? `, khác ${vnd(s.tong_khac)}` : ''}` }, { label: 'Chi, hoàn', value: vnd(s.tong_chi + s.tong_hoan), tone: 'wa' }, { label: 'Nộp ngân hàng', value: vnd(s.tong_nop) }, { label: 'Trong két phải có', value: vnd(s.ton_cuoi), tone: s.ton_cuoi < 0 ? 'rd' : 'bl', sub: s.lech_dem ? `Đã tính chênh khi đếm két ${s.lech_dem > 0 ? '+' : ''}${vnd(s.lech_dem)}` : undefined }]} />
    {s.limit > 0 && s.ton_cuoi > s.limit && <div className="kh-note wa kh-fx">Két đang vượt mức giữ tối đa {vnd(s.limit)}, nên nộp ngân hàng.<Btn s onClick={() => setHop('nop')}>Nộp ngân hàng</Btn></div>}
    {s.ton_cuoi < 0 && <div className="kh-note wa">Két đang âm: có khoản chi hoặc nộp ngân hàng đã ghi mà thiếu phiếu thu, hoặc chưa ghi tiền đầu quỹ. Đếm két một lần ở Chốt két để lấy mốc đúng.</div>}
    <div className="kh-fx"><CoSoPick batBuoc list={clinics} value={noi} onChange={setCs} /><TimeFilter t={t} /><Seg label="Cách xem" value={xem} onChange={setXem} options={[['ds', 'Phát sinh'], ['ngay', 'Dòng tiền theo ngày'], ['nk', 'Nhật ký']]} />{xem === 'ds' && <><Pick all="Mọi loại" value={loai} onChange={setLoai} options={Object.entries(LOAI).map(([k, [l]]) => [k, l])} /><Search value={q} onChange={setQ} placeholder="Tìm nội dung, chứng từ" /></>}<span className="kh-r kh-fx"><Btn onClick={() => setHop('thu')}>+ Phiếu thu khác</Btn><Btn onClick={() => setHop('nop')}>Nộp ngân hàng</Btn></span></div>
    {xem === 'ds' && cho.length > 0 && <div className="kh-note">{cho.length} phiếu, {vnd(tong(cho, 'amount'))} đã vào sổ nhưng kế toán chưa xác nhận.</div>}
    {xem === 'ds' ? <Bang ten="so-quy" sort="ngay:desc" columns={cot} rows={rows} empty="Không có tiền mặt ra vào trong khoảng này." actions={r => r.entry_id && <Menu label={`Thao tác phiếu ${r.ref}`} items={[['Huỷ phiếu ghi nhầm', () => setHop({ huy: r })]]} />} />
      : hongThem ? <Failed onRetry={taiThem} /> : !phu ? <Loading /> : xem === 'ngay' ? <Bang ten="dong-tien-ngay" sort="ngay:desc" columns={cotNgay} rows={phu.map(x => ({ ...x, id: x.date }))} empty="Không có ngày nào phát sinh tiền mặt." /> : <Bang ten="nhat-ky-ket" sort="luc:desc" columns={cotNk} rows={phu} empty="Chưa có thao tác nào trong khoảng này." />}
    {hop === 'thu' && <ThuKhac clinic={noi} onClose={() => setHop(null)} onDone={lai} />}
    {hop === 'nop' && <NopNganHang clinic={noi} goiY={Math.max(0, s.ton_cuoi)} onClose={() => setHop(null)} onDone={lai} />}
    {hop?.huy && <LyDo title={`Huỷ phiếu ${hop.huy.ref}`} submitText="Huỷ phiếu" danger note={`${hop.huy.label}, ${vnd(hop.huy.amount)}. Phiếu biến khỏi sổ quỹ, lần huỷ được ghi nhật ký.`} onClose={() => setHop(null)} onSubmit={async reason => { await voidCashEntry(hop.huy.entry_id, { reason }); toast.success('Đã huỷ phiếu'); lai() }} />}
  </Body>
}
function ThuKhac({ clinic, onClose, onDone }) {
  const ds = catalogOptions(useCatalog('cash_in')), [f, setF] = useState({ kind: '', amount: 0, date: homNay(), note: '' }), set = v => setF(o => ({ ...o, ...v })), kind = f.kind || ds[0]?.value || 'khac'
  return <Modal title="Phiếu thu khác" submitText="Ghi phiếu thu" width={520} ready={f.amount > 0 && !!f.date && f.date <= homNay()} onClose={onClose} onSubmit={async () => { const r = await addCashEntry({ ...f, kind, clinic_id: clinic }); toast.success(`Đã ghi ${r.data.code}`); onDone() }}>
    <div className="kh-mu">Tiền mặt vào két không phải từ đơn hay cọc của khách.</div>
    <div className="kh-g2"><Field label="Loại thu" need><select className="kh-in" value={kind} onChange={e => set({ kind: e.target.value })}>{ds.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select></Field><Field label="Số tiền" need><Tien autoFocus value={f.amount} onChange={amount => set({ amount })} /></Field><Field label="Ngày thu" need><input type="date" className="kh-in" max={homNay()} value={f.date} onChange={e => set({ date: e.target.value })} /></Field></div>
    <Field label="Ghi chú"><input className="kh-in" maxLength={255} value={f.note} onChange={e => set({ note: e.target.value })} /></Field></Modal>
}
function NopNganHang({ clinic, goiY, onClose, onDone }) {
  const [f, setF] = useState({ amount: 0, date: homNay(), bank_note: '', note: '' }), set = v => setF(o => ({ ...o, ...v }))
  return <Modal title="Nộp tiền mặt vào ngân hàng" submitText="Ghi đã nộp" width={520} ready={f.amount > 0 && !!f.date && f.date <= homNay()} onClose={onClose} onSubmit={async () => { await createCashDeposit({ ...f, clinic_id: clinic }); toast.success('Đã ghi phiếu nộp'); onDone() }}>
    <div className="kh-g2"><Field label="Số tiền nộp" need help={`Két đang phải có ${vnd(goiY)}`}><Tien autoFocus value={f.amount} onChange={amount => set({ amount })} /></Field><Field label="Ngày nộp" need><input type="date" className="kh-in" max={homNay()} value={f.date} onChange={e => set({ date: e.target.value })} /></Field></div>
    {f.amount > goiY && <div className="kh-note wa">Nộp nhiều hơn số tiền sổ quỹ đang có.</div>}
    <Field label="Ngân hàng, mã giao dịch"><input className="kh-in" maxLength={200} value={f.bank_note} onChange={e => set({ bank_note: e.target.value })} /></Field><Field label="Ghi chú"><input className="kh-in" maxLength={255} value={f.note} onChange={e => set({ note: e.target.value })} /></Field></Modal>
}
