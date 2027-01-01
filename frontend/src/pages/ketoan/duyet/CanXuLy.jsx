/* Mọi việc đang chờ mình duyệt hoặc xác nhận, dồn một danh sách: bấm bên trái, xem đủ và quyết định ở bên phải. */
import { useCallback, useEffect, useMemo, useState } from 'react'
import toast from 'react-hot-toast'
import { approveContract, getContracts, rejectContract } from '../../../api/ketoan'
import { actAdjustment, actRefund, getAdjustments, getOrder, getRefunds } from '../../../api/contracts'
import { getDeposits, verifyDeposit } from '../../../api/deposits'
import { approveExpense, getExpenses, rejectExpense } from '../../../api/expenses'
import { getPendingPayments, verifyPayment } from '../../../api/payments'
import ApprovalSteps from '../../../components/common/ApprovalSteps'
import { Body, Btn, Check, Empty, Failed, Field, Loading, Seg, Tag, showErr } from '../../../components/khung'
import OrderNo from '../../../components/orders/OrderNo'
import { useCan, useSetting } from '../../../store/configStore'
import { CoSoPick, Khach, LyDo, homNay, lucVN, mang, ngayVN, phan, tong, useTai, vnd } from '../chung'

const LOAI = { don: ['Đơn mới', 'bl'], thu: ['Thu tiền', 'ok'], coc: ['Cọc', 'vi'], chi: ['Đề xuất chi', 'wa'], hoan: ['Hoàn tiền', 'rd'], buoi: ['Điều chỉnh buổi', ''] }
const TIEN = [['cash_amount', 'Tiền mặt'], ['transfer_amount', 'Chuyển khoản'], ['card_amount', 'Thẻ, QR'], ['installment_amount', 'Trả góp']]
const cach = x => TIEN.filter(([k]) => Number(x[k]) > 0).map(([k, l]) => `${l} ${vnd(x[k])}`)
const MINH = 'Do chính bạn ghi, cần người khác xác nhận'

/** Đơn giảm giá nhiều, thu toàn tiền mặt, chờ lâu: chỉ nhắc để xem kỹ, không chặn. */
function gom({ don, thu, coc, chi, hoan, buoi }, giam) {
  const lau = v => v && Date.now() - new Date(v) > 864e5 && 'Chờ hơn 24 giờ'
  const l = [
    ...don.map(c => { const g = Number(c.discount_amount) || 0, goc = g + Number(c.final_amount), pt = goc ? g / goc * 100 : 0; return { l: 'don', id: c.id, ten: c.customer_name, kh: c.customer, ma: c.contract_no, tien: Number(c.final_amount), who: c.created_by_name, at: c.created_at, cs: c.clinic, r: c, cho: true, co: [pt > giam && `Giảm ${Math.round(pt)}%, quá mức ${giam}%`, c.payment_method === 'cash' && 'Thu toàn tiền mặt', c.reject_count > 0 && `Đã trả lại ${c.reject_count} lần${c.reject_reason ? `: ${c.reject_reason}` : ''}`, lau(c.created_at)] } }),
    ...thu.map(p => ({ l: 'thu', id: p.id, ten: p.customer_name, ma: p.contract_no, tien: Number(p.total), who: p.received_by_name, at: p.created_at || p.received_at, cs: p.clinic_id, r: p, cho: p.can_i_verify, lech: p.verify_status === 'lech', ly: p.verify_note, co: [!p.can_i_verify && MINH, lau(p.created_at)] })),
    ...coc.map(d => ({ l: 'coc', id: d.id, ten: d.customer_name, kh: d.customer_id, ma: d.code, tien: d.amount, who: d.received_by_name, at: d.created_at || d.received_at, cs: d.clinic_id, r: d, cho: d.can_i_verify, lech: d.verify_status === 'lech', ly: d.verify_note, co: [!d.can_i_verify && MINH, lau(d.created_at)] })),
    ...chi.map(e => ({ l: 'chi', id: e.id, ten: e.title, ma: e.code, tien: e.amount, who: e.requested_by_name, at: e.created_at, cs: e.clinic_id, r: e, cho: true, co: [e.is_urgent && 'Chi gấp', lau(e.created_at)] })),
    ...hoan.map(r => ({ l: 'hoan', id: r.id, ten: r.customer_name, kh: r.customer_id, ma: r.code, tien: r.amount, who: r.user_name, at: r.created_at, cs: r.clinic_id, r, cho: true, co: [lau(r.created_at)] })),
    ...buoi.map(a => ({ l: 'buoi', id: a.id, ten: a.customer_name, kh: a.customer_id, ma: a.code, tien: null, who: a.user_name, at: a.created_at, cs: a.clinic_id, r: a, cho: true, co: [lau(a.created_at)] })),
  ]
  return l.map(x => ({ ...x, k: `${x.l}${x.id}`, co: x.co.filter(Boolean) })).sort((a, b) => new Date(b.at) - new Date(a.at))
}
const so = a => (a.r.change > 0 ? '+' : '−') + Math.abs(a.r.change)
const giaTri = v => (v.l === 'buoi' ? `${so(v)} buổi` : vnd(v.tien))

export default function CanXuLy({ clinics, onDoi }) {
  const can = useCan(), giam = useSetting('pay.discount_flag', 30), [loai, setLoai] = useState(''), [cs, setCs] = useState(null), [chon, setChon] = useState('')
  const hd = can('contracts.approve'), tt = can('payments.verify'), kc = can('deposits.confirm')
  const [d, tai, hong] = useTai(async () => {
    const o = f => f.then(mang), phu = f => o(f).catch(() => []), hn = homNay()
    const [don, thu, coc, coc2, chi, hoan, buoi] = await Promise.all([hd ? o(getContracts({ approval_status: 'pending_kt' })) : [], tt ? o(getPendingPayments()) : [], kc ? o(getDeposits({ verify_status: 'cho_xac_nhan' })) : [], kc ? o(getDeposits({ verify_status: 'lech' })) : [],
      phu(getExpenses({ from: hn, to: hn })), phu(getRefunds({ to_approve: 1 })), phu(getAdjustments({ to_approve: 1 }))])
    return { don, thu, coc: [...coc, ...coc2], chi: chi.filter(e => e.can_i_approve), hoan, buoi }
  }, `${hd}${tt}${kc}`)
  const all = useMemo(() => (d ? gom(d, giam) : []).filter(v => !cs || v.cs === cs), [d, giam, cs]), cho = all.filter(v => !v.lech), lech = all.filter(v => v.lech), xem = cho.filter(v => !loai || v.l === loai), v = all.find(x => x.k === chon) ?? xem[0]
  useEffect(() => { if (d) onDoi?.() }, [d]) // eslint-disable-line react-hooks/exhaustive-deps
  /** Xong một việc thì mở luôn việc kế, không phải bấm lại. */
  const xong = useCallback(() => { const i = xem.findIndex(x => x.k === v?.k); setChon((xem[i + 1] ?? xem[i - 1])?.k ?? ''); tai() }, [xem, v, tai])
  if (hong) return <Body><Failed onRetry={tai} /></Body>
  if (!d) return <Body><Loading /></Body>
  const dem = k => cho.filter(x => x.l === k).length
  return <Body>
    <div className="kh-fx"><Seg label="Loại việc" value={loai} onChange={k => { setLoai(k); setChon('') }} options={[['', `Tất cả ${cho.length}`], ...Object.entries(LOAI).filter(([k]) => k === loai || dem(k)).map(([k, [l]]) => [k, `${l} ${dem(k)}`])]} /><CoSoPick list={clinics} value={cs} onChange={x => { setCs(x); setChon('') }} />{cho.length > 0 && <span className="kh-mu">Tổng {vnd(tong(xem, 'tien'))}</span>}</div>
    {!all.length ? <section className="kh-card"><Empty title="Hết việc cần duyệt" /></section> : <div className="kt-hai">
      <section className="kh-card kt-ds" aria-label="Việc chờ duyệt">
        {xem.map(x => <Dong key={x.k} v={x} on={x.k === v?.k} onClick={() => setChon(x.k)} />)}
        {!xem.length && <div className="kh-bd kh-mu">Không còn việc nào ở mục này.</div>}
        {lech.length > 0 && !loai && <><div className="kt-nhom rd"><b>Báo lệch, chờ người ghi sửa</b><span>{lech.length}</span></div>{lech.map(x => <Dong key={x.k} v={x} on={x.k === v?.k} onClick={() => setChon(x.k)} />)}</>}
      </section>
      {v ? <ChiTiet key={v.k} v={v} clinics={clinics} giam={giam} onXong={xong} onDoi={tai} /> : <section className="kh-card"><Empty title="Chọn một việc ở bên trái" /></section>}
    </div>}
  </Body>
}

const Dong = ({ v, on, onClick }) => <button type="button" className={`kt-d${on ? ' on' : ''}`} aria-pressed={on} onClick={onClick}>
  <span className="kt-d1"><b>{v.ten}</b><Tag plain tone={LOAI[v.l][1]}>{LOAI[v.l][0]}</Tag><b className="kh-r">{giaTri(v)}</b></span>
  <span className="kh-mu kh-sm">{[v.ma, v.who, lucVN(v.at)].filter(Boolean).join(', ')}</span>{(v.lech ? v.ly : v.co[0]) && <span className="kh-sm kh-bad">{v.lech ? v.ly : v.co[0]}</span>}</button>

const DUYET = { don: 'Duyệt đơn', thu: 'Xác nhận thu', coc: 'Xác nhận cọc', chi: 'Duyệt chi', hoan: 'Duyệt hoàn', buoi: 'Duyệt' }
function ChiTiet({ v, clinics, giam, onXong, onDoi }) {
  const { l, r } = v, canThay = useSetting('pay.need_seen', true) && ['don', 'thu', 'coc'].includes(l), [thay, setThay] = useState(false), [note, setNote] = useState(''), [hoi, setHoi] = useState(false), [busy, setBusy] = useState(false), [hoan, setHoan] = useState(l === 'hoan' ? r.amount : 0)
  const ma = l === 'don' ? r.id : l === 'thu' ? r.contract ?? r.contract_id : null, [o] = useTai(() => (ma ? getOrder(ma).then(x => x.data) : null), ma)
  const khach = l === 'don' ? cach(r).length ? cach(r) : cach(o ?? {}) : l === 'thu' ? cach(r) : l === 'coc' ? (cach(r).length ? cach(r) : [`${r.method === 'cash' ? 'Tiền mặt' : 'Chuyển khoản'} ${vnd(r.amount)}`]) : []
  const tm = khach.length > 0 && khach.every(x => x.startsWith('Tiền mặt')), it = l === 'hoan' && r.can_lower && hoan < r.amount
  const duyet = async () => {
    setBusy(true)
    try {
      if (l === 'don') await approveContract(r.id, { notes: note })
      if (l === 'thu') await verifyPayment(r.id, { action: 'confirm', note })
      if (l === 'coc') await verifyDeposit(r.id, { action: 'xac_nhan' })
      if (l === 'chi') await approveExpense(r.id, { note })
      if (l === 'hoan') await actRefund(r.id, 'approve', it ? { amount: hoan, reason: note.trim() } : {})
      if (l === 'buoi') await actAdjustment(r.id, 'approve')
      toast.success(`${l === 'thu' || l === 'coc' ? 'Đã xác nhận' : 'Đã duyệt'} ${v.ma}`); onXong()
    } catch (e) { showErr(e); setBusy(false); if (e.response?.status === 400) onDoi() }
  }
  const lui = async ly => {
    if (l === 'don') await rejectContract(r.id, { reason: ly })
    if (l === 'thu') await verifyPayment(r.id, { action: 'flag', note: ly })
    if (l === 'coc') await verifyDeposit(r.id, { action: 'lech', note: ly })
    if (l === 'chi') await rejectExpense(r.id, { reason: ly })
    if (l === 'hoan') await actRefund(r.id, 'reject', { reason: ly })
    if (l === 'buoi') await actAdjustment(r.id, 'reject', { reason: ly })
    toast.success(`Đã gửi lại ${v.who || 'người ghi'}`); onXong()
  }
  const chuLui = l === 'thu' || l === 'coc' ? 'Báo lệch' : l === 'chi' || l === 'hoan' || l === 'buoi' ? 'Từ chối' : 'Trả lại', cs = clinics.find(c => c.id === v.cs)?.name, tra = l === 'don' && o ? Number(o.declared) || 0 : 0
  const buoc = r.steps ?? r.approvals?.map(a => ({ label: a.label, status: a.status, by_name: a.approver_name }))
  return <section className="kh-card" aria-label={`Chi tiết ${v.ma}`}><div className="kh-bd kh-stk" style={{ gap: 12 }}>
    <div className="kh-fx" style={{ alignItems: 'flex-start' }}><div style={{ flex: 1, minWidth: 0 }}><div className="kh-fx"><Khach id={v.kh} ten={v.ten} /><Tag plain tone={LOAI[l][1]}>{LOAI[l][0]}</Tag></div><div className="kh-mu">{ma ? <OrderNo id={ma} no={v.ma} onChanged={onDoi} /> : l === 'hoan' && r.contract_id ? <>{v.ma}, đơn <OrderNo id={r.contract_id} no={r.contract_no} onChanged={onDoi} /></> : v.ma}, {v.who ? `${v.who} gửi ` : ''}{lucVN(v.at)}{cs ? `, ${cs}` : ''}</div></div><b className="kt-tien">{giaTri(v)}</b></div>
    {v.lech ? <div className="kh-note wa">Đã báo lệch: {v.ly}. Chờ {v.who || 'người ghi'} sửa phiếu rồi mới xác nhận tiếp được.</div> : v.co.map(c => <div key={c} className="kh-note wa">{c}</div>)}
    {l === 'don' && (o ? <table className="kt-b"><thead><tr><th>Dịch vụ, hàng</th><th>Số lượng</th><th>Giá niêm yết</th><th>Giảm</th><th>Thành tiền</th></tr></thead><tbody>{o.lines.map(x => { const g = Number(x.price); return <tr key={x.id}><td>{x.name}{x.is_gift && <> <Tag>Tặng</Tag></>}</td><td>{x.qty}</td><td>{vnd(x.price)}</td><td className={g && x.discount / g * 100 > giam ? 'kh-bad' : ''}>{Number(x.discount) ? `${vnd(x.discount)} (${phan(x.discount, g)})` : '—'}</td><td><b>{x.is_gift ? 'Miễn phí' : vnd(x.amount)}</b></td></tr> })}</tbody></table> : <div className="kh-mu">Đang tải chi tiết đơn…</div>)}
    <div className="kt-o">
      {khach.length > 0 && <span>Khách trả<b>{khach.map(x => <div key={x}>{x}</div>)}</b></span>}
      {l === 'don' && o && <span>Còn nợ sau khi duyệt<b>{vnd(Math.max(0, v.tien - tra - tong(o.deposits, 'amount')))}</b></span>}
      {l === 'don' && <span>Người bán<b>{r.nguoi_ban_name || r.created_by_name}</b></span>}
      {l === 'thu' && o && <span>Còn nợ sau lần thu này<b>{vnd(o.con_no)}</b></span>}
      {l === 'thu' && <span>Ngày thu<b>{ngayVN(r.received_at)}</b></span>}
      {l === 'thu' && r.card_ref && <span>Mã giao dịch thẻ<b>{r.card_ref}</b></span>}
      {l === 'coc' && <><span>Người nhận<b>{r.nguoi_nhan_name || v.who}</b></span><span>Ngày nhận<b>{ngayVN(r.received_at)}</b></span></>}
      {l === 'coc' && r.so_phieu && <span>Số phiếu<b>{r.so_phieu}</b></span>}
      {l === 'chi' && <><span>Loại chi<b>{r.category_label}</b></span><span>Trả bằng<b>{r.payment_method_label}</b></span><span>Hoá đơn VAT<b>{r.co_hoa_don_vat ? 'Có' : 'Không'}</b></span>{(r.payee_name || r.supplier_name) && <span>Người nhận<b>{r.supplier_name || r.payee_name}</b></span>}{r.payee_account && <span>Tài khoản nhận<b>{r.payee_account}, {r.payee_bank}</b></span>}{r.due_date && <span>Cần chi trước<b>{ngayVN(r.due_date)}</b></span>}{r.program_name && <span>Chương trình<b>{r.program_name}</b></span>}</>}
      {l === 'hoan' && <><span>Trả lại<b>{r.kind === 'deposit' ? 'Tiền cọc' : r.items?.length ? r.items.map(i => <div key={i.course}>{i.k} buổi {i.name}</div>) : 'Tiền của đơn đã huỷ'}</b></span><span>Trả bằng<b>{r.method_display}{r.payee ? `, ${r.payee}` : ''}</b></span>{r.fee > 0 && <span>Phòng khám giữ lại<b>{vnd(r.fee)}</b></span>}</>}
      {l === 'buoi' && <><span>Gói<b>{r.service_name}, {r.contract_no}</b></span><span>Đang còn<b>{r.left} buổi</b></span><span>Duyệt xong còn<b>{r.left + r.change} buổi</b></span></>}
    </div>
    {(r.reason || (l === 'thu' && r.note)) && <div className="kh-note">{r.reason || r.note}</div>}
    {l === 'chi' && r.chung_tu?.length > 0 && <div className="kh-fx">{r.chung_tu.map((u, i) => <a key={u} className="kh-btn s" href={u} target="_blank" rel="noreferrer">Tệp {i + 1}</a>)}{r.chung_tu_note && <span className="kh-mu">{r.chung_tu_note}</span>}</div>}
    {buoc?.length > 0 && <ApprovalSteps steps={buoc} />}
    {!v.lech && l === 'hoan' && r.can_lower && <Field label="Số tiền hoàn" help={hoan > r.amount ? 'Chỉ giảm được, không tăng.' : it ? 'Giảm thì ghi lý do ở ô ghi chú. Phần giảm phòng khám giữ lại.' : 'Chỉ giảm được, không tăng.'}><input className="kh-in" inputMode="numeric" value={hoan.toLocaleString('vi-VN')} onChange={e => setHoan(Number(e.target.value.replace(/\D/g, '').slice(0, 12)))} /></Field>}
    {!v.lech && (l === 'don' || l === 'thu' || l === 'chi' || it) && <Field label={it ? 'Lý do giảm' : 'Ghi chú'} need={it}><input className="kh-in" maxLength={255} value={note} onChange={e => setNote(e.target.value)} /></Field>}
    {!v.lech && canThay && v.cho && (khach.length > 0 || l !== 'don') && <Check checked={thay} onChange={setThay}>{tm ? 'Đã nhận đủ tiền mặt từ người ghi' : khach.some(x => x.startsWith('Tiền mặt')) ? 'Đã nhận đủ tiền mặt và thấy tiền trong sao kê' : 'Đã thấy tiền trong sao kê'}</Check>}
    {!v.lech && <div className="kh-fx"><Btn disabled={busy || !v.cho} onClick={() => setHoi(true)}>{chuLui}</Btn><span className="kh-r"><Btn p disabled={busy || !v.cho || (canThay && !thay && (khach.length > 0 || l !== 'don')) || (l === 'hoan' && (hoan > r.amount || (it && !note.trim())))} onClick={duyet}>{busy ? 'Đang lưu…' : DUYET[l]}</Btn></span></div>}
    {hoi && <LyDo title={`${chuLui} ${v.ma}`} label={chuLui === 'Báo lệch' ? 'Lệch thế nào' : 'Lý do'} submitText={chuLui} danger onClose={() => setHoi(false)} onSubmit={lui} note={`${v.who || 'Người ghi'} nhận được lý do này${l === 'hoan' ? '. Buổi đang khoá được mở lại, muốn hoàn thì lập phiếu mới' : l === 'buoi' ? '. Số buổi của khách giữ nguyên' : ' và sửa lại'}.`} />}
  </div></section>
}
