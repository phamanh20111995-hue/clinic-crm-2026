/* Khung một phiếu khiếu nại: khách nói, ý kiến bác sĩ, đền bù, kết quả, quá trình. Chân khung ghi rõ còn thiếu gì mới đóng được. */
import { useCallback, useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { getOrder } from '../../api/contracts'
import { chonKN, getKN, lamKN, rutDenBu, suaKN, xoaKN } from '../../api/khieunai'
import RefundDialog from '../../components/orders/RefundDialog'
import { Btn, Card, Check, Drawer, Failed, Field, Loading, Menu, Modal, Tag, errText, showErr } from '../../components/khung'
import { catalogOptions, useCan, useCatalog } from '../../store/configStore'
import { Tien } from '../ketoan/chung'
import { ngayGio } from '../lich/chung'
import GhiKhieuNai from './GhiKhieuNai'
import { DANH_GIA, MUC, Nut, TT, conLai, tenBuoi, tenKhach } from './chung'

const OFFER = { pending: 'wa', approved: 'ok', rejected: 'rd' }
/** Ô chữ tự lưu khi rời ô. */
function OChu({ value, onSave, rows, label, ...rest }) {
  const [v, setV] = useState(value), [sua, setSua] = useState(false), T = rows ? 'textarea' : 'input'
  useEffect(() => { if (!sua) setV(value) }, [value, sua])
  return <T className="kh-in" rows={rows} aria-label={label} value={v} onFocus={() => setSua(true)} onChange={e => setV(e.target.value)} onBlur={() => { setSua(false); if (v.trim() !== value) onSave(v) }} {...rest} />
}

function Giao({ k, onLam, onClose }) {
  const [ds, setDs] = useState(null), [ai, setAi] = useState(k.assignee?.id ?? 0)
  useEffect(() => { chonKN().then(r => setDs(r.data.people)).catch(showErr) }, [])
  return <Modal title="Giao người xử lý" submitText="Giao" width={460} onClose={onClose} ready={!!ai && ai !== k.assignee?.id} onSubmit={() => onLam('assign', { user: ai }, 'Đã giao, báo người nhận')}>
    <div>{k.code}, {tenKhach(k)}</div>{!ds ? <Loading /> : <Nut label="Người xử lý" value={ai} onChange={setAi} options={ds.map(u => [u.id, `${u.name}, đang giữ ${u.held}`])} />}</Modal>
}
function XinYKien({ k, onLam, onClose }) {
  const [ds, setDs] = useState(null), [ai, setAi] = useState(k.doctor?.id ?? 0)
  useEffect(() => { chonKN().then(r => setDs(r.data.doctors)).catch(showErr) }, [])
  return <Modal title="Xin ý kiến bác sĩ" submitText="Gửi" width={460} onClose={onClose} ready={!!ai} onSubmit={() => onLam('ask-doctor', { doctor: ai }, 'Đã báo bác sĩ')}>{!ds ? <Loading /> : ds.length ? <Nut label="Bác sĩ" value={ai} onChange={setAi} options={ds.map(u => [u.id, u.name])} /> : <div className="kh-mu">Chưa có tài khoản bác sĩ nào.</div>}</Modal>
}
function DenBu({ k, onLam, onHoan, onClose }) {
  const kieu = [k.can.sessions && ['buoi', 'Tặng buổi'], ['giam', 'Giảm giá'], k.can.refund && ['hoan', 'Hoàn tiền']].filter(Boolean)
  const [o, setO] = useState(null), [f, setF] = useState({ kind: kieu[0][0], course: 0, count: 1, amount: '', note: '', order: 0 }), set = v => setF(x => ({ ...x, ...v }))
  useEffect(() => { chonKN({ customer: k.customer.id }).then(r => { setO(r.data); setF(x => ({ ...x, course: r.data.courses.length === 1 ? r.data.courses[0].id : 0, order: r.data.orders.length === 1 ? r.data.orders[0].id : 0 })) }).catch(e => { showErr(e); onClose() }) }, [k.customer.id])   // eslint-disable-line react-hooks/exhaustive-deps
  const gui = () => (f.kind === 'hoan' ? onHoan(f.order) : onLam('offer', f.kind === 'buoi' ? { kind: 'buoi', course: f.course, count: +f.count, note: f.note } : { kind: 'giam', amount: +f.amount, note: f.note }, 'Đã gửi duyệt'))
  return <Modal title="Xin đền bù" submitText={f.kind === 'hoan' ? 'Lập phiếu hoàn' : 'Gửi duyệt'} width={520} onClose={onClose} onSubmit={gui} ready={!!o && (f.kind === 'buoi' ? f.course && +f.count > 0 : f.kind === 'giam' ? +f.amount >= 1000 : f.order)}>
    <Nut label="Hình thức" value={f.kind} onChange={kind => set({ kind })} options={kieu} />
    {!o ? <Loading /> : f.kind === 'buoi' ? <>{o.courses.length ? <div className="kh-f"><span>Cộng vào gói<em> *</em></span><Nut label="Gói" value={f.course} onChange={course => set({ course })} options={o.courses.map(c => [c.id, `${c.name}, còn ${c.left}`])} /></div> : <div className="kh-note wa">Khách chưa có gói nào để cộng buổi. Chọn Giảm giá.</div>}
      <Field label="Số buổi tặng" need><input type="number" min={1} max={20} className="kh-in" style={{ maxWidth: 110 }} value={f.count} onChange={e => set({ count: e.target.value })} /></Field></>
      : f.kind === 'giam' ? <Field label="Giảm bao nhiêu (đồng)" need><Tien value={f.amount} onChange={amount => set({ amount })} /></Field>
        : o.orders.length ? <div className="kh-f"><span>Đơn nào<em> *</em></span><Nut label="Đơn" value={f.order} onChange={order => set({ order })} options={o.orders.map(c => [c.id, c.no])} /></div> : <div className="kh-note wa">Khách chưa có đơn đã duyệt để hoàn.</div>}
    {f.kind !== 'hoan' && <Field label="Ghi chú cho người duyệt"><input className="kh-in" maxLength={200} value={f.note} onChange={e => set({ note: e.target.value })} /></Field>}
    <div className="kh-note">{f.kind === 'hoan' ? 'Mở phiếu Hoàn tiền của đơn. Duyệt và chi theo luồng Hoàn tiền.' : f.kind === 'buoi' ? 'Duyệt xong thì buổi tặng tự cộng vào gói của khách.' : 'Duyệt xong thì lúc lập đơn tới của khách có nút dùng mức giảm này.'}</div>
  </Modal>
}
/** Bác sĩ cho ý kiến: dùng trong phiếu và ở màn Bác sĩ. */
export function ChoYKien({ k, onXong }) {
  const [d, setD] = useState(''), [t, setT] = useState(''), [ban, setBan] = useState(false)
  const gui = async () => { setBan(true); try { const r = await lamKN(k.id, 'opinion', { verdict: d, opinion: t.trim() }); toast.success('Đã gửi người phụ trách'); onXong(r.data) } catch (e) { showErr(e) } finally { setBan(false) } }
  return <div className="kh-stk"><div className="kh-f"><span>Đánh giá<em> *</em></span><Nut label="Đánh giá" value={d} onChange={setD} options={DANH_GIA} /></div>
    <Field label="Hướng xử lý, dặn khách" need><textarea className="kh-in" rows={2} maxLength={2000} placeholder="Ví dụ: ngưng tẩy da chết 7 ngày, bôi phục hồi, hẹn khám lại" value={t} onChange={e => setT(e.target.value)} /></Field>
    <div className="kh-fx"><span className="kh-r"><Btn p disabled={!d || !t.trim() || ban} onClick={gui}>Gửi ý kiến</Btn></span></div></div>
}

export default function Phieu({ id, onClose, onChanged }) {
  const nav = useNavigate(), can = useCan(), goc = useCatalog('complaint_cause'), [k, setK] = useState(null), [loi, setLoi] = useState(''), [hop, setHop] = useState(null), [them, setThem] = useState(''), [ban, setBan] = useState(false)
  const tai = useCallback(() => { setLoi(''); getKN(id).then(r => setK(r.data)).catch(e => setLoi(errText(e, 'Không mở được phiếu'))) }, [id])
  useEffect(() => { setK(null); tai() }, [tai])
  const nhan = (r, msg) => { setK(r); if (msg) toast.success(msg); onChanged?.(r) }
  const lam = (viec, d, msg) => lamKN(id, viec, d).then(r => nhan(r.data, msg)), bam = async (viec, d, msg) => { setBan(true); try { await lam(viec, d, msg); return true } catch (e) { showErr(e) } finally { setBan(false) } }
  const o = d => suaKN(id, d).then(r => nhan(r.data)).catch(e => { showErr(e); tai() })
  const hoan = async don => { const r = await getOrder(don); setHop({ k: 'hoan', don: r.data }) }
  const hoanXong = async r => { if (r?.data?.id && await bam('offer', { kind: 'hoan', refund: r.data.id }, 'Đã gắn phiếu hoàn vào khiếu nại')) return; tai() }
  const khung = (head, body, foot) => <div className="kh"><Drawer label={k ? `${k.code}, ${tenKhach(k)}` : 'Khiếu nại'} head={head} foot={foot} onClose={onClose}>{body}</Drawer></div>
  if (loi) return khung(<h2>Khiếu nại</h2>, <div className="kh-emp"><b>{loi}</b><Btn onClick={tai}>Tải lại</Btn></div>)
  if (!k) return khung(<h2>Khiếu nại</h2>, <Loading />)
  const kn = k.kind === 'khieu_nai', xong = k.status === 'xong', sua = k.can.handle && !xong, v = k.visit, buoc = id_ => nav(`/kham/${id_}`)
  const thongTin = [['Mã', k.code], ['Khách', k.customer ? <button type="button" className="kh-lnk" onClick={() => nav(`/customers/${k.customer.id}?from=cskh`)}>{k.customer.name}</button> : `${k.contact}, chưa có hồ sơ`], k.phone && ['Điện thoại', <a key="t" href={`tel:${k.phone}`}>{k.phone}</a>], v && ['Buổi', <button key="b" type="button" className="kh-lnk" style={{ textAlign: 'left' }} onClick={() => buoc(v.id)}>{tenBuoi(v)}</button>], v?.people.length > 0 && ['Người làm', v.people.join(', ')],
    ['Kênh', k.channel_name || 'chưa rõ'], ['Nhận lúc', `${ngayGio(k.received_at)}${k.by ? `, ${k.by.name}` : ''}`], kn && !xong && ['Hạn xử lý', <span key="h" className={k.late ? 'kh-bad' : ''}>{ngayGio(k.due_at)}, {conLai(k)}</span>], xong && ['Xong lúc', `${ngayGio(k.closed_at)}, ${conLai(k)}`],
    kn && ['Liên hệ lần đầu', k.contacted_at ? ngayGio(k.contacted_at) : <span key="l" className="kh-bad">chưa</span>], kn && ['Phụ trách', k.assignee?.name ?? <span key="p" className="kh-bad">chưa giao</span>], xong && k.follow_on && ['Hỏi lại khách', k.followed_at ? `đã hỏi ${ngayGio(k.followed_at)}` : k.follow_on.split('-').reverse().join('/')]].filter(Boolean)
  const head = <><h2>{tenKhach(k)}</h2>{kn ? <><Tag tone={TT[k.status][1]}>{TT[k.status][0]}</Tag><Tag plain tone={MUC[k.level][1]}>{MUC[k.level][0]}</Tag>{k.nth > 1 && <Tag plain tone="rd">Khiếu nại lần {k.nth}</Tag>}</> : <Tag plain tone="bl">Góp ý</Tag>}
    <span className="kh-r kh-fx">{k.can.edit && !xong && <Btn onClick={() => setHop({ k: 'sua' })}>Sửa phiếu</Btn>}{k.can.delete && <Menu label="Thao tác phiếu" items={[['Xoá phiếu', () => setHop({ k: 'xoa' })]]} />}</span></>
  const foot = <footer className="kn-f">{xong ? <><span className="kh-mu">Đã xong. Khách còn phản hồi thì mở lại.</span>{k.can.handle && <span className="kh-r"><Btn disabled={ban} onClick={() => bam('reopen', {}, 'Đã mở lại, tính hạn từ bây giờ')}>Mở lại</Btn></span>}</>
    : <><span className={k.missing.length ? 'kh-mu' : 'kh-good'}>{k.missing.length ? `Còn ${k.missing.join(', ')}.` : 'Đủ điều kiện đóng phiếu.'}</span>{sua && <span className="kh-r"><Btn p disabled={ban || k.missing.length > 0} onClick={() => bam('close', {}, 'Đã đóng phiếu')}>Đánh dấu xong</Btn></span>}</>}</footer>
  return <>{khung(head, <div className="kn-d"><div className="kh-stk">
    <Card title="Khách nói" extra={<span className="kh-r kh-fx">{k.types.map(t => <Tag key={t.code} plain>{t.name}</Tag>)}</span>}><div className="kh-bd kh-stk"><div className="kn-pre">{k.content}</div>{k.photos.length > 0 && <div className="kn-a">{k.photos.map(a => <a key={a.id} href={a.url} target="_blank" rel="noreferrer"><img src={a.thumb} alt="Ảnh khách gửi" /></a>)}</div>}</div></Card>
    {kn && <Card title="Ý kiến bác sĩ" extra={k.wait_doctor && <span className="kh-r"><Tag tone="wa">Chờ {k.doctor?.name ?? 'chọn bác sĩ'}</Tag></span>}><div className="kh-bd kh-stk">
      {k.opinion ? <div className="kn-pre"><b>{k.verdict_name}.</b> {k.opinion} <span className="kh-mu">{k.doctor?.name}, {ngayGio(k.opinion_at)}</span></div> : k.can.opinion ? <ChoYKien k={k} onXong={nhan} /> : <div className="kh-mu">{!k.need_doctor ? 'Ca này không bắt buộc.' : k.doctor ? 'Đã báo bác sĩ.' : 'Chưa biết bác sĩ nào làm, chọn bác sĩ để hỏi.'}</div>}
      {sua && <div><Btn s p={k.need_doctor && !k.doctor} onClick={() => setHop({ k: 'yk' })}>{k.opinion ? 'Hỏi lại bác sĩ' : k.need_doctor && k.doctor ? 'Đổi bác sĩ' : 'Xin ý kiến bác sĩ'}</Btn></div>}</div></Card>}
    {kn && k.offers && <Card title="Đền bù cho khách"><div className="kh-bd kh-stk">{k.offers.map(x => <div key={x.id}><div className="kh-fx"><b>{x.kind_name}</b><span>{x.what}</span><span className="kh-r kh-fx"><Tag tone={OFFER[x.state]}>{x.status}</Tag>{x.can_withdraw && <button type="button" className="kh-lnk kh-sm" onClick={() => rutDenBu(x.id).then(tai).catch(showErr)}>Rút</button>}</span></div>{x.close_note && <div className="kh-sm kh-bad">{x.close_note}</div>}</div>)}
      {sua && k.customer ? <div><Btn s onClick={() => setHop({ k: 'den' })}>Xin đền bù</Btn></div> : !k.offers.length && <span className="kh-mu">{k.customer ? 'Không có.' : 'Khách chưa có hồ sơ nên chưa đền bù được.'}</span>}</div></Card>}
    <Card title="Kết quả: đã làm gì, đã hứa gì"><div className="kh-bd kh-stk">{sua ? <OChu rows={2} label="Kết quả" maxLength={4000} value={k.result} placeholder="Ví dụ: bác sĩ khám lại miễn phí, lần tới dặn kỹ hơn trước khi làm" onSave={result => o({ result })} /> : <div className={k.result ? 'kn-pre' : 'kh-mu'}>{k.result || 'Chưa có.'}</div>}
      {kn && (sua ? <Field label="Nguyên nhân"><select className="kh-in" value={k.cause} onChange={e => o({ cause: e.target.value })}><option value="">Chọn nguyên nhân</option>{catalogOptions(goc, k.cause).map(x => <option key={x.value} value={x.value}>{x.label}</option>)}</select></Field> : k.cause_name && <div className="kh-mu">Nguyên nhân: {k.cause_name}</div>)}
      {k.customer && (sua ? <div className={`kh-note${k.remind ? ' wa' : ''}`}><Check checked={k.remind} onChange={remind => o({ remind })}><b>Lưu ý khi khách quay lại</b></Check>{k.remind && <div style={{ marginTop: 6 }}><OChu label="Câu nhắc" maxLength={300} value={k.remind_text} onSave={remind_text => o({ remind_text })} /><small className="kh-mu">{k.reminded_at ? `Đã làm lúc ${ngayGio(k.reminded_at)}.` : 'Hiện lúc đặt lịch, khách đến, trước khi làm, tới khi có người bấm Đã làm.'}</small></div>}</div>
        : k.remind && <div className="kh-note"><b>Lưu ý khi khách quay lại:</b> {k.remind_text}{k.reminded_at && `. Đã làm lúc ${ngayGio(k.reminded_at)}`}</div>)}</div></Card></div>
    <div className="kh-stk"><Card><div className="kh-bd kn-i">{thongTin.flatMap(([a, b]) => [<span key={a}>{a}</span>, <b key={`${a}.`}>{b}</b>])}</div>
      {kn && !xong && <div className="kh-bd kh-fx" style={{ paddingTop: 0 }}>{sua && !k.contacted_at && <Btn s p disabled={ban} onClick={() => bam('contacted', {}, 'Đã ghi lần liên hệ đầu')}>Đã liên hệ khách</Btn>}{k.can.assign && <Btn s p={!k.assignee} onClick={() => setHop({ k: 'giao' })}>{k.assignee ? 'Giao lại' : 'Giao người'}</Btn>}</div>}</Card>
      <Card title="Quá trình xử lý"><div className="kh-bd kh-stk"><form className="kh-fx" style={{ flexWrap: 'nowrap' }} onSubmit={async e => { e.preventDefault(); if (them.trim() && await bam('log', { text: them.trim() })) setThem('') }}><input className="kh-in" maxLength={1000} aria-label="Thêm cập nhật" placeholder="Đã làm gì, ai đang xem" value={them} onChange={e => setThem(e.target.value)} /><button className="kh-btn" disabled={!them.trim() || ban}>Thêm</button></form>
        {k.logs.map(l => <div key={l.id}><span className="kh-mu kh-sm">{ngayGio(l.at)}, {l.who}</span><div className="kn-pre">{l.text}</div></div>)}</div></Card></div></div>, foot)}
    {hop?.k === 'sua' && <GhiKhieuNai p={k} onClose={() => setHop(null)} onDone={r => nhan(r)} />}
    {hop?.k === 'giao' && <Giao k={k} onLam={lam} onClose={() => setHop(null)} />}
    {hop?.k === 'yk' && <XinYKien k={k} onLam={lam} onClose={() => setHop(null)} />}
    {hop?.k === 'den' && <DenBu k={k} onLam={lam} onHoan={hoan} onClose={() => setHop(h => (h?.k === 'den' ? null : h))} />}
    {hop?.k === 'hoan' && <RefundDialog order={hop.don} reason0={`Đền bù ${k.code}`} onClose={() => setHop(null)} onDone={hoanXong} />}
    {hop?.k === 'xoa' && <Xoa k={k} onClose={() => setHop(null)} onDone={() => { onChanged?.(null); onClose() }} />}</>
}
function Xoa({ k, onClose, onDone }) {
  const [ly, setLy] = useState('')
  return <Modal title={`Xoá ${k.code}`} danger submitText="Xoá" ready={!!ly.trim()} onClose={onClose} onSubmit={() => xoaKN(k.id, ly.trim()).then(() => { toast.success('Đã xoá phiếu'); onDone() })}><div>Chỉ xoá khi ghi nhầm. Phiếu đã xử lý thì đánh dấu xong.</div><Field label="Lý do" need><input className="kh-in" autoFocus maxLength={300} value={ly} onChange={e => setLy(e.target.value)} /></Field></Modal>
}
