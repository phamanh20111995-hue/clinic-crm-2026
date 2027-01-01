/* Đếm két cuối ngày rồi chốt khoá, hoặc bàn giao giữa hai ca. Đếm theo mệnh giá hoặc gõ thẳng tổng. */
import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { getUsersLite } from '../../../api/cauhinh'
import { getCashDays, getCashRecon, handoverCash, reopenCash, saveCashRecon } from '../../../api/payments'
import { Body, Btn, Failed, Field, Loading, Modal, Seg, Tag, showErr } from '../../../components/khung'
import { inGiay } from '../../kham/InPhieu'
import { CoSoPick, LyDo, Tien, homNay, lucVN, mang, ngayVN, useTai, vnd } from '../chung'

const MG = [500000, 200000, 100000, 50000, 20000, 10000, 5000, 2000, 1000], cong = d => MG.reduce((n, m) => n + m * (Number(d[m]) || 0), 0)
const lui = (v, n) => { const d = new Date(`${v}T00:00:00`); d.setDate(d.getDate() + n); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}` }
const Lech = ({ n }) => (n ? <b className="kh-bad">{n > 0 ? `Thừa ${vnd(n)}` : `Thiếu ${vnd(-n)}`}</b> : <b className="kh-good">Khớp</b>)

export default function ChotKet({ clinics, ngay: ngay0, coSo }) {
  const [ngay, setNgay] = useState(ngay0 || homNay()), [cs, setCs] = useState(coSo ?? null), [kieu, setKieu] = useState('ngay'), [mo, setMo] = useState(null)
  const [d, tai, hong] = useTai(() => getCashRecon({ date: ngay, clinic_id: cs || undefined }).then(r => r.data), `${ngay}${cs}`), [truoc, taiTruoc] = useTai(() => getCashDays({ from: lui(homNay(), -30), to: homNay(), clinic_id: cs || undefined }).then(mang).catch(() => []), cs)
  useEffect(() => { if (ngay0) setNgay(ngay0); if (coSo) setCs(coSo) }, [ngay0, coSo])
  const lai = () => { tai(); taiTruoc() }
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const noi = clinics.find(c => c.id === d.clinic_id)?.name ?? '', khoa = d.existing?.is_closed, bo = (truoc ?? []).filter(x => !x.closed && x.date < homNay())
  return <Body>
    <div className="kh-fx"><CoSoPick batBuoc list={clinics} value={d.clinic_id} onChange={setCs} /><Btn aria-label="Ngày trước" onClick={() => setNgay(lui(ngay, -1))}>‹</Btn><input type="date" className="kh-in w0" aria-label="Ngày chốt" max={homNay()} value={ngay} onChange={e => e.target.value && setNgay(e.target.value)} /><Btn aria-label="Ngày sau" disabled={ngay >= homNay()} onClick={() => setNgay(lui(ngay, 1))}>›</Btn>{ngay !== homNay() && <Btn onClick={() => setNgay(homNay())}>Hôm nay</Btn>}<Seg label="Chốt theo" value={kieu} onChange={setKieu} options={[['ngay', 'Cả ngày'], ['ca', 'Bàn giao ca']]} /></div>
    {bo.length > 0 && <div className="kh-note wa kh-fx">{bo.length} ngày cũ có tiền mặt mà chưa chốt:{bo.slice(0, 6).map(x => <Btn s key={x.date} onClick={() => setNgay(x.date)}>{ngayVN(x.date).slice(0, 5)}</Btn>)}{bo.length > 6 && <span>và {bo.length - 6} ngày nữa, xem bảng bên phải</span>}</div>}
    <div className="kh-two">
      <Dem key={`${ngay}${d.clinic_id}${kieu}${d.existing?.closed_at ?? ''}`} d={d} noi={noi} ngay={ngay} ca={kieu === 'ca'} onDoi={lai} onMo={() => setMo(true)} khoa={khoa} />
      <div className="kh-stk">
        {d.handovers.length > 0 && <section className="kh-card"><div className="kh-hd"><h3>Bàn giao trong ngày</h3></div><div className="kh-bd"><table className="kt-b"><thead><tr><th>Ca</th><th>Giao, nhận</th><th>Sổ có</th><th>Đếm được</th><th>Lệch</th></tr></thead><tbody>{d.handovers.map(h => <tr key={h.id}><td>{h.shift || '—'}<div className="kh-mu kh-sm">{lucVN(h.created_at)}</div></td><td>{h.giver_name} giao {h.receiver_name}</td><td>{vnd(h.expected)}</td><td>{vnd(h.counted)}</td><td title={h.note}><Lech n={h.counted - h.expected} /></td></tr>)}</tbody></table></div></section>}
        <section className="kh-card"><div className="kh-hd"><h3>Các ngày trước</h3><span className="kh-r kh-mu">30 ngày gần đây</span></div><div className="kh-bd" style={{ maxHeight: 470, overflow: 'auto' }}>{!truoc ? <Loading /> : !truoc.length ? <span className="kh-mu">Chưa có ngày nào phát sinh tiền mặt.</span> : <table className="kt-b"><thead><tr><th>Ngày</th><th>Phải có</th><th>Đếm được</th><th>Lệch</th><th>Tình trạng</th></tr></thead><tbody>{truoc.map(x => <tr key={x.date}><td><button type="button" className="kh-lnk" onClick={() => setNgay(x.date)}>{ngayVN(x.date)}</button></td><td>{vnd(x.con)}</td><td>{x.dem == null ? '—' : vnd(x.dem)}</td><td title={x.note}>{x.lech == null ? '—' : <Lech n={x.lech} />}</td><td>{x.closed ? <Tag tone="ok">{x.by_name || 'Đã chốt'}</Tag> : <Tag plain tone={x.date < homNay() ? 'wa' : ''}>Chưa chốt</Tag>}</td></tr>)}</tbody></table>}</div></section>
      </div>
    </div>
    {mo && <LyDo title={`Mở lại ngày ${ngayVN(ngay)}`} submitText="Mở lại" note="Phiếu tiền mặt của ngày này sửa được trở lại. Người đã chốt được báo, lần chốt cũ vẫn còn trong nhật ký." onClose={() => setMo(null)} onSubmit={async reason => { await reopenCash({ date: ngay, clinic_id: d.clinic_id, reason }); toast.success('Đã mở lại ngày'); lai() }} />}
  </Body>
}

function Dem({ d, noi, ngay, ca, khoa, onDoi, onMo }) {
  const cu = ca ? null : d.existing, [to, setTo] = useState(() => cu?.counts ?? {}), [tay, setTay] = useState(cu && !Object.keys(cu.counts ?? {}).length ? cu.tien_dem : null), [note, setNote] = useState(cu?.note ?? ''), [ai, setAi] = useState({ shift: '', giver: '', receiver: '' }), [ns, setNs] = useState([]), [hoi, setHoi] = useState(false)
  useEffect(() => { if (ca) getUsersLite().then(r => setNs(mang(r))).catch(() => {}) }, [ca])
  const da = tay != null || Object.values(to).some(x => x !== ''), dem = tay ?? cong(to), lech = dem - d.so_sach, counts = Object.fromEntries(Object.entries(to).filter(([, v]) => Number(v) > 0).map(([k, v]) => [k, Number(v)])), so = tay != null || !Object.keys(counts).length ? { tien_dem: dem, counted: dem } : { counts }
  const du = da && (!lech || note.trim()) && (!ca || (ai.giver && ai.receiver && ai.giver !== ai.receiver)), ten = id => ns.find(u => String(u.id) === ai[id])?.display_name ?? ''
  const luu = async close => { await saveCashRecon({ date: ngay, clinic_id: d.clinic_id, ...so, note: note.trim(), close }); toast.success(close ? `Đã chốt két ngày ${ngayVN(ngay)}` : 'Đã lưu số đếm, chưa chốt'); onDoi() }
  const giao = async () => { await handoverCash({ date: ngay, clinic_id: d.clinic_id, shift: ai.shift, giver: Number(ai.giver), receiver: Number(ai.receiver), ...so, note: note.trim() }); toast.success('Đã ghi bàn giao'); setTo({}); setTay(null); setNote(''); onDoi() }
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
  const inBB = () => inGiay('Biên bản đếm két', `<section><b>${esc(noi)}</b><h1>${ca ? 'Biên bản bàn giao két' : 'Biên bản chốt két'}</h1><div class="p">Ngày ${ngayVN(ngay)}${ca && ai.shift ? `, ${esc(ai.shift)}` : ''}</div><table><tr><th>Mệnh giá</th><th>Số tờ</th><th>Thành tiền</th></tr>${tay != null ? '' : MG.filter(m => Number(to[m])).map(m => `<tr><td>${vnd(m)}</td><td>${to[m]}</td><td>${vnd(m * to[m])}</td></tr>`).join('')}<tr><th colspan="2">Đếm được</th><th>${vnd(dem)}</th></tr><tr><td colspan="2">Sổ quỹ phải có</td><td>${vnd(d.so_sach)}</td></tr><tr><td colspan="2">Lệch</td><td>${lech ? vnd(lech) : 'Khớp'}</td></tr></table>${note ? `<div>Lý do: ${esc(note)}</div>` : ''}<table><tr><td style="height:90px;text-align:center">${ca ? `Người giao<br>${esc(ten('giver'))}` : 'Người đếm'}</td><td style="text-align:center">${ca ? `Người nhận<br>${esc(ten('receiver'))}` : 'Quản lý'}</td></tr></table></section>`)
  return <section className="kh-card"><div className="kh-hd"><h3>{ca ? 'Bàn giao ca' : 'Chốt két'} ngày {ngayVN(ngay)}{noi && `, ${noi}`}</h3>{khoa && !ca && <Tag tone="ok">Đã chốt</Tag>}</div><div className="kh-bd kh-stk" style={{ gap: 12 }}>
    <div className="kt-o"><span>Đầu ngày<b>{vnd(d.dau_ngay)}</b></span><span>Trong ngày<b>{d.so_sach - d.dau_ngay >= 0 ? '+' : ''}{vnd(d.so_sach - d.dau_ngay)}</b></span><span>Sổ quỹ phải có<b>{vnd(d.so_sach)}</b></span></div>
    {d.wait.count > 0 && <div className="kh-note wa">Còn {d.wait.count} phiếu tiền mặt, {vnd(d.wait.amount)} chưa xác nhận ở mục Duyệt. {d.lock ? 'Nên xác nhận hết trước khi chốt.' : ''}</div>}
    {khoa && !ca ? <><div className="kt-o"><span>Đếm được<b>{vnd(d.existing.tien_dem)}</b></span><span>Lệch<Lech n={d.existing.lech} /></span><span>Người chốt<b>{d.existing.counted_by_name}, {lucVN(d.existing.closed_at)}</b></span></div>{d.existing.note && <div className="kh-note">{d.existing.note}</div>}<div className="kh-note">{d.lock ? 'Ngày đã khoá: không thêm, sửa, huỷ phiếu tiền mặt của ngày này nữa.' : 'Đã chốt. Cài đặt đang không khoá phiếu của ngày đã chốt.'}</div><div className="kh-fx"><Btn onClick={inBB}>In biên bản</Btn>{d.can_reopen && <span className="kh-r"><Btn onClick={onMo}>Mở lại ngày</Btn></span>}</div></> : <>
      {ca && <div className="kh-g2"><Field label="Ca"><input className="kh-in" maxLength={60} placeholder="Ví dụ: Ca sáng" value={ai.shift} onChange={e => setAi({ ...ai, shift: e.target.value })} /></Field>{[['giver', 'Người giao'], ['receiver', 'Người nhận']].map(([k, l]) => <Field key={k} label={l} need><select className="kh-in" value={ai[k]} onChange={e => setAi({ ...ai, [k]: e.target.value })}><option value="">Chọn người</option>{ns.map(u => <option key={u.id} value={u.id}>{u.display_name}</option>)}</select></Field>)}</div>}
      {tay == null ? <div className="kt-mg">{MG.map(m => <label key={m}><span>{m.toLocaleString('vi-VN')}</span><input className="kh-in" type="number" min={0} step={1} aria-label={`Số tờ ${m.toLocaleString('vi-VN')}`} value={to[m] ?? ''} onChange={e => setTo({ ...to, [m]: e.target.value.replace(/\D/g, '').slice(0, 5) })} /><small>{Number(to[m]) ? vnd(m * to[m]) : ''}</small></label>)}</div> : <Field label="Tổng tiền đếm được" need><Tien value={tay} onChange={setTay} /></Field>}
      <div className="kh-fx"><button type="button" className="kh-lnk" onClick={() => setTay(tay == null ? cong(to) : null)}>{tay == null ? 'Gõ thẳng tổng tiền' : 'Đếm theo mệnh giá'}</button></div>
      <div className="kt-o"><span>Đếm được<b>{vnd(dem)}</b></span><span>Lệch{da ? <Lech n={lech} /> : <b>—</b>}</span></div>
      <Field label={da && lech ? 'Lý do lệch' : 'Ghi chú'} need={da && !!lech}><input className="kh-in" maxLength={255} value={note} onChange={e => setNote(e.target.value)} /></Field>
      <div className="kh-fx"><Btn disabled={!da} onClick={inBB}>In biên bản</Btn><span className="kh-r kh-fx">{ca ? <Nut p disabled={!du} lam={giao}>Ghi bàn giao</Nut> : <><Nut disabled={!du} lam={() => luu(false)}>Lưu số đếm</Nut><Btn p disabled={!du} onClick={() => setHoi(true)}>Chốt ngày</Btn></>}</span></div>
      <div className="kh-mu kh-sm">{ca ? 'Bàn giao ca chỉ ghi số và in biên bản, không khoá. Cuối ngày mới chốt khoá.' : 'Lưu số đếm thì còn sửa được. Chốt ngày xong thì phải nhờ Quản lý hoặc Chủ doanh nghiệp mở lại.'}</div></>}
    {hoi && <Modal title={`Chốt két ngày ${ngayVN(ngay)}`} submitText="Chốt ngày" width={460} onClose={() => setHoi(false)} onSubmit={() => luu(true)}><div>Đếm được <b>{vnd(dem)}</b>, sổ phải có {vnd(d.so_sach)}. <Lech n={lech} /></div>{d.lock && <div className="kh-note">Chốt xong thì không thêm, sửa, huỷ phiếu tiền mặt của ngày này được nữa.</div>}</Modal>}
  </div></section>
}
/** Nút tự khoá trong lúc lưu, hỏng thì báo. */
function Nut({ lam, disabled, ...rest }) {
  const [busy, setBusy] = useState(false)
  return <Btn {...rest} disabled={disabled || busy} onClick={async () => { setBusy(true); try { await lam() } catch (e) { showErr(e) } setBusy(false) }} />
}
