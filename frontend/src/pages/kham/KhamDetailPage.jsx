/* Trang Buổi khám: một lượt của khách, từ lúc đến tới lúc về. */
import GhiKhieuNai from '../khieunai/GhiKhieuNai'
import { LuuY } from '../khieunai/chung'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import toast from 'react-hot-toast'
import { IconChevronLeft, IconPlus, IconSettings } from '@tabler/icons-react'
import { getBuoi, suaDong, boDong } from '../../api/kham'
import { khachDen, sangDieuTri } from '../../api/lich'
import IntakeQRCard from '../../components/customer/IntakeQRCard'
import { Body, Btn, Card, Empty, Failed, Loading, Menu, Modal, Page, Tag, showErr } from '../../components/khung'
import { useCan, useVisitTypes } from '../../store/configStore'
import { dmy, today } from '../../utils/timeRange'
import AnhTab from '../customer-detail/tabs/AnhTab'
import BieuMauTT51Tab from '../customer-detail/tabs/BieuMauTT51Tab'
import GoiTheTab from '../customer-detail/tabs/GoiTheTab'
import TaiChinhTab from '../customer-detail/tabs/TaiChinhTab'
import useKhach from '../customer-detail/useKhach'
import { FIELD, show } from '../cai-dat/NhatKyPage'
import FormLich from '../lich/FormLich'
import { KetThuc, LuiLai, XepPhong } from '../lich/Hop'
import { Chon, Kho, LUI, Nut, TT, TTTag, buocToi, chonNguoi, gio, ketThuc, lau, ngay, tenSale, useNguonLuc, vnd } from '../lich/chung'
import ChotHDModal from '../sale/modals/ChotHDModal'
import ChoMay from './ChoMay'
import GoiCon from './GoiCon'
import GhiChu, { useGhiChu } from './GhiChu'
import HoanThanh from './HoanThanh'
import { InPhieu } from './InPhieu'
import SoDo from './SoDo.jsx'
import VatTu from './VatTu'
import '../lich/lich.css'
import './kham.css'

const CU = { tongquan: 'buoi', sodatri: 'sodo', goiTT: 'goi', benhan: 'buoi', donthuoc: 'buoi' }      // địa chỉ cũ
const tuoi = (dob, sex) => [{ M: 'nam', F: 'nữ' }[sex], dob && `${new Date().getFullYear() - +dob.slice(0, 4)} tuổi`].filter(Boolean).join(' ')

export default function KhamDetailPage() {
  const { id } = useParams(), nav = useNavigate(), [sp, setSp] = useSearchParams(), kho = useNguonLuc(), can = useCan(), vt = useVisitTypes()
  const t0 = sp.get('tab') || 'buoi', tab = CU[t0] ?? t0
  const [v, setV] = useState(null), [loi, setLoi] = useState(null), [hop, setHop] = useState(null), [mocSD, setMocSD] = useState(0), hang = useRef(Promise.resolve()), [daMo, setDaMo] = useState(tab === 'sodo')
  const luot = useRef(0), tai = useCallback(() => { const n = ++luot.current; return getBuoi(id).then(r => { if (n === luot.current) { setV(r.data); setLoi(null) } }).catch(e => n === luot.current && setLoi([403, 404].includes(e.response?.status) ? 'quyen' : 'mang')) }, [id])
  useEffect(() => { setV(null); tai() }, [tai])
  const xong = v ? ketThuc(v) : true
  useEffect(() => { if (xong) return; const h = setInterval(() => !document.hidden && tai(), 30000); return () => clearInterval(h) }, [xong, tai])
  useEffect(() => { if (tab === 'sodo') setDaMo(true) }, [tab])
  const [ghi, taiGhi] = useGhiChu(v?.customer), khachH = useKhach(['anh', 'goi', 'bieumau'].includes(tab) ? v?.customer : null), { khach, don } = khachH
  const doiTab = k => { if (k === 'buoi') tai(); setSp(k === 'buoi' ? {} : { tab: k }, { replace: true }) }, sdt = !can('appointments.record') || can('customers.update')
  const buoi = useMemo(() => v && { id: v.id, ngay: ngay(v.scheduled_at), khoa: !v.can_edit || (ketThuc(v) && ngay(v.scheduled_at) !== today()) }, [v?.id, v?.scheduled_at, v?.can_edit, v?.status])
  const tabs = [{ key: 'buoi', label: 'Buổi này' }, can('charts.read') && { key: 'sodo', label: `Sơ đồ${mocSD ? ` ${mocSD}` : ''}` }, { key: 'anh', label: 'Ảnh, video' }, { key: 'goi', label: can('contracts.read') ? 'Gói, thanh toán' : 'Gói' }, { key: 'bieumau', label: 'Biểu mẫu' }].filter(Boolean).map(t => ({ ...t, title: 'Buổi khám' }))
  const page = c => <Page title={can('appointments.reception') ? 'Lễ tân' : 'Lịch hẹn'} groups={[{ key: 'k', label: 'Buổi khám', tabs }]} tab={tabs.some(t => t.key === tab) ? tab : 'buoi'} onTab={doiTab}
    actions={<><Btn onClick={() => (window.history.state?.idx > 0 ? nav(-1) : nav('/letan'))}><IconChevronLeft size={16} />Quay lại</Btn>{can('settings.update') && <Btn onClick={() => nav('/cai-dat?trang=buoi-kham')}><IconSettings size={16} />Cài đặt</Btn>}</>}><Body>{c}</Body></Page>
  if (loi === 'quyen') return page(<Empty title="Không xem được buổi khám này">Buổi không còn, hoặc khách ngoài phạm vi bạn được xem.</Empty>)
  if (loi && !v) return page(<Failed onRetry={tai} />)
  if (!v || !kho.ready) return page(<Loading />)

  // ---- thao tác
  const dong = () => setHop(null), nhan = () => { tai(); taiGhi() }, goi = async (fn, ok) => { try { await fn(); ok && toast.success(ok) } catch (e) { showErr(e) } finally { nhan() } }
  const sua = v.can_edit && can('appointments.update'), b = buocToi(v, vt.isTreat), dtri = vt.isTreat(v.visit_type), khachGon = { id: v.customer, name: v.customer_name, phone: v.customer_phone }
  const buoc = k => ({ den: () => goi(() => khachDen(v.id), `${v.customer_name} vào hàng chờ`), chodt: () => goi(() => sangDieuTri(v.id), `${v.customer_name}: chờ điều trị`), tv: () => setHop({ k: 'xep', sang: 'consulting' }), dt: () => setHop({ k: 'xep', sang: 'in_progress' }), ve: () => setHop({ k: 've' }) })[k]()
  const doiDong = (x, ok) => { hang.current = hang.current.then(() => ghiDong(x, ok)); return hang.current }      // lưu lần lượt, rời ô rồi bấm nút ngay thì không giẫm nhau
  const ghiDong = async (x, ok) => { try { const r = await suaDong(v.id, x); setV(o => ({ ...o, lines: r.data.lines.map(l => ({ zones: [], ...o.lines.find(y => y.service === l.service), ...l })) })); ok && toast.success(ok); tai(); return true } catch (e) { showErr(e); tai() } }
  const lenDon = dongDV => setHop({ k: 'don', dongDV })
  const chuaDen = v.status === 'pending' && ngay(v.scheduled_at) > today(), sauForm = moi => setHop({ k: 'form', moi })
  const menu = [sua && !xong && ['Sửa lịch', () => setHop({ k: 'form', a: v })], sua && !xong && ['Xếp phòng, người', () => setHop({ k: 'xep' })], v.can_edit && ['Phiếu khách tự khai (QR)', () => setHop({ k: 'qr' })], ['In phiếu', () => setHop({ k: 'in' })], can('complaints.create') && ['Ghi khiếu nại', () => setHop({ k: 'kn' })], ['Hàng chờ máy', () => setHop({ k: 'may' })],
    sua && (v.status === 'done' ? can('appointments.reopen') : LUI(v)) && [xong ? 'Mở lại' : 'Lùi lại', () => setHop({ k: 'lui' })], sua && v.status === 'consulting' && b?.[1] !== 've' && can('appointments.checkout') && ['Hoàn thành', () => setHop({ k: 've' })],
    sua && !xong && v.status !== 'pending' && can('appointments.reception') && ['Chưa chốt', () => setHop({ k: 'ket', sang: 'chua_chot' })], sua && !xong && can('appointments.reception') && ['Khách huỷ', () => setHop({ k: 'ket', sang: 'cancelled' })],
    xong && can('appointments.create') && ['Đặt lịch tiếp', () => sauForm({ visit_type: v.visit_type, services: v.services, courses: v.treatment_course_ids })]]

  // ---- hành trình
  const tv = [...v.log].reverse().find(l => l.changes?.status?.[1] === 'consulting'), i = { pending: 0, confirmed: 1, waiting_consult: 1, consulting: 2, waiting_treat: 3, in_progress: 3, done: 4 }[v.status] ?? -1
  const chang = [['Đặt lịch', gio(v.created_at) + ' ' + dmy(ngay(v.created_at)).slice(0, 5), v.booked_by_name, true], ['Đến', gio(v.arrived_at), v.arrived_at && tv && `chờ ${lau(Math.max(0, Math.round((new Date(tv.created_at) - new Date(v.arrived_at)) / 6e4)))}`, !!v.arrived_at],
    (tv || v.room || v.doctor || !dtri) && ['Tư vấn', gio(tv?.created_at), [v.room_name, v.doctor_name, tenSale(v)].filter(Boolean).join(', '), !!tv && i !== 2, 2],
    (dtri || v.started_at) && ['Điều trị', gio(v.started_at), [v.treatment_room_name, v.bs_dieu_tri_name, v.ktv_name, v.machine_names?.join(', ')].filter(Boolean).join(', '), !!v.started_at && i !== 3, 3],
    ['Hoàn thành', v.checked_out_at && v.status === 'done' ? gio(v.checked_out_at) : v.started_at && !xong ? `dự kiến ${gio(+new Date(v.started_at) + v.minutes * 6e4)}` : '', '', v.status === 'done', 4]].filter(Boolean)
  const dau = <section className="kh-card hs-dk"><div className="kh-fx"><span className="kh-av hs-dai">{v.customer_name.trim().split(/\s+/).at(-1)[0]}</span><div style={{ minWidth: 0 }}>
    <div className="kh-fx"><button type="button" className="kh-lnk hs-ten" onClick={() => nav(`/customers/${v.customer}?from=${can('appointments.reception') ? 'letan' : 'bskt'}`)}>{v.customer_name}</button><TTTag a={v} />{!dtri && <Tag plain>{v.visit_type_display}</Tag>}{v.customer_detail?.customer_group && <Tag tone="vi">{v.customer_detail.customer_group}</Tag>}{+v.customer_detail?.total_debt > 0 && <Tag tone="wa" plain>Còn nợ {vnd(v.customer_detail.total_debt)}</Tag>}</div>
    <div className="kh-mu">{[v.code, `${gio(v.scheduled_at)} ${dmy(ngay(v.scheduled_at))}`, v.number && `số thứ tự ${v.number}`, sdt && v.customer_phone, tuoi(v.dob, v.gender), v.visits ? `lần đến thứ ${v.visits + 1}` : 'khách mới'].filter(Boolean).join(', ')}</div></div>
    <span className="kh-r kh-fx">{!v.can_edit && <Tag plain>Buổi của người khác, chỉ xem</Tag>}<Menu label="Thao tác buổi khám" items={menu} />{sua && b && can(b[2]) && !chuaDen && <Btn p onClick={() => buoc(b[1])}>{b[0]}</Btn>}</span></div>
    {(v.alerts.length > 0 || v.unasked > 0) && <div className={`kh-fx ${v.alerts.length ? 'hs-cb' : ''}`}>{v.alerts.length > 0 && <><b>Lưu ý y tế</b>{v.alerts.map(x => <Tag key={x} tone="rd">{x}</Tag>)}</>}{v.unasked > 0 && <button type="button" className="kh-lnk" onClick={() => nav(`/customers/${v.customer}?tab=tiensu`)}>{v.alerts.length ? 'Còn ' : 'Tiền sử: còn '}{v.unasked} câu chưa hỏi</button>}</div>}
    {!xong && <LuuY list={v.reminds} bam={v.status !== 'pending'} />}
    {tab === 'buoi' && <ol className="hs-cg" style={{ '--n': chang.length }}>{chang.map(([t, g, n, x, buoc], k) => { const qua = x || i > (buoc ?? k); return <li key={t} className={`${qua ? 'x' : ''}${buoc === i && !xong ? ' nay' : i <= 1 && k === i && !xong ? ' nay' : ''}`}><b>{t}</b><span>{g || (qua || buoc === i ? 'không ghi giờ' : xong ? 'không có' : 'chưa')}</span><small>{n}</small></li> })}</ol>}
    {xong && v.status !== 'done' && (v.end_reason_name || v.cancel_note) && <div className="kh-note">{TT[v.status][0]}: {[v.end_reason_name, v.cancel_note].filter(Boolean).join(', ')}</div>}</section>

  const L = v.last, ghiCua = (ghi || []).filter(g => g.appointment === v.id && g.channel === 'dieu_tri')
  return <Kho.Provider value={kho}>{page(<>{dau}
    {tab === 'buoi' && <div className="hs-bk">
      <div className="kh-stk"><Card title={L ? `Lần trước, ${dmy(ngay(L.at))}` : 'Lần trước'}><div className="kh-bd kh-stk">{!L ? <span className="kh-mu">Khách chưa có buổi điều trị nào trước đây.</span> : <>
        <div>{L.services.map(s => <div key={s.name}><b>{s.name}</b></div>)}<div className="kh-mu kh-sm">{[...L.people, L.room].filter(Boolean).join(', ')}</div></div>
        {L.services.some(s => Object.keys(s.params).length > 0) && <div className="hs-tsl">{L.services.flatMap(s => Object.entries(s.params).map(([k, x]) => [<span key={s.name + k}>{k}</span>, <b key={s.name + k + 'b'}>{x}</b>]))}</div>}
        {L.note && <div className="kh-note" style={{ whiteSpace: 'pre-wrap' }}>{L.note}</div>}<div><button type="button" className="kh-lnk" onClick={() => nav(`/kham/${L.id}`)}>Mở buổi đó</button></div></>}</div></Card>
        <Card title="Gói còn buổi" extra={<button type="button" className="kh-lnk kh-r" onClick={() => doiTab('goi')}>Xem tất cả</button>}><div className="kh-bd kh-stk"><GoiCon ds={v.courses} /></div></Card></div>
      <div className="kh-stk"><Card title="Dịch vụ trong buổi" extra={<span className="kh-r kh-fx"><span className="kh-mu">{v.lines.filter(l => l.done).length}/{v.lines.length} đã làm</span>{sua && !xong && <Btn s onClick={() => setHop({ k: 'them' })}><IconPlus size={14} />Thêm dịch vụ</Btn>}</span>}>
        {v.lines.map(l => <Dong key={l.service} l={l} v={v} dtri={dtri} kho={kho} sua={sua && !xong} lam={sua && !xong && can('appointments.record')} doi={doiDong} lenDon={lenDon} moMay={() => setHop({ k: 'may' })} moSoDo={() => doiTab('sodo')} tai={tai} bo={async () => { try { const r = await boDong(v.id, l.service); setV(o => ({ ...o, lines: o.lines.filter(x => r.data.lines.some(y => y.service === x.service)) })); tai() } catch (e) { showErr(e) } }} />)}
        {!v.lines.length && <div className="kh-bd kh-mu">Chưa chọn dịch vụ nào.</div>}</Card></div>
      <div className="kh-stk"><Card title="Ghi chú"><GhiChu khach={v.customer} ds={ghi} tai={taiGhi} kenh={['dieu_tri', 'cham_soc', 'noi_bo']} buoi={v.id} khoa={!v.can_edit} /></Card>
        {(v.next || v.next_plan) && <Card title="Buổi sau"><div className="kh-bd">{v.next ? <button type="button" className="kh-lnk" onClick={() => nav(`/kham/${v.next.id}`)}>{gio(v.next.at)} {dmy(ngay(v.next.at))}</button> : v.next_plan === 'goi' ? 'Khách chưa chốt ngày, CSKH nhắc đặt lịch.' : 'Không cần hẹn.'}</div></Card>}
        <NhatKy log={v.log} /></div></div>}
    {daMo && can('charts.read') && <div className="kh-stk" hidden={tab !== 'sodo'} style={tab === 'sodo' ? undefined : { display: 'none' }}><SoDo khach={khachGon} buoi={buoi} onDon={lenDon} onDem={setMocSD} /></div>}
    {['anh', 'goi', 'bieumau'].includes(tab) && (khachH.loi ? <Failed onRetry={khachH.tai} /> : !khach ? <Loading /> : tab === 'anh' ? <AnhTab customer={khach} buoi={v.id} canUpload={can('customers.photos') && v.can_edit} onChanged={khachH.tai} />
      : tab === 'goi' ? <><GoiTheTab customer={khach} contracts={don} canBook={can('appointments.create')} canMoney={can('contracts.read')} onDon={lenDon} />{can('contracts.read') && <TaiChinhTab contracts={don} customer={khach} onChanged={khachH.tai} />}</>
        : <BieuMauTT51Tab customer={khach} appointmentId={id} viewOnly={!v.can_edit} />)}
    {hop?.k === 'form' && <FormLich key={hop.a?.id ?? 'moi'} a={hop.a} khach={hop.a ? undefined : khachGon} moi={hop.moi} onClose={dong} onDone={() => { dong(); nhan() }} />}
    {hop?.k === 'xep' && <XepPhong a={v} sang={hop.sang} rows={[]} onClose={dong} onDone={() => { dong(); nhan() }} />}
    {hop?.k === 've' && <HoanThanh a={v} onClose={() => setHop(h => (h?.k === 've' ? null : h))} onDone={nhan} onForm={sauForm} />}
    {hop?.k === 'ket' && <KetThuc a={v} sang={hop.sang} onClose={() => setHop(h => (h?.k === 'ket' ? null : h))} onDone={nhan} onNext={can('appointments.create') ? () => sauForm({ visit_type: 'tu_van', services: v.services }) : undefined} />}
    {hop?.k === 'lui' && <LuiLai a={v} onClose={dong} onDone={() => { dong(); nhan() }} />}
    {hop?.k === 'may' && <ChoMay nay={v.id} onClose={dong} />}
    {hop?.k === 'in' && <InPhieu v={v} ghi={ghiCua} onClose={dong} />}
    {hop?.k === 'kn' && <GhiKhieuNai san={{ khach: { id: v.customer, name: v.customer_name }, buoi: v.id }} onClose={dong} onDone={() => tai()} />}
    {hop?.k === 'qr' && <IntakeQRCard customerId={v.customer} asModal onView={() => nav(`/customers/${v.customer}?tab=tiensu`)} onClose={() => { dong(); tai() }} />}
    {hop?.k === 'them' && <ThemDV v={v} kho={kho} onClose={dong} them={doiDong} />}
    {hop?.k === 'don' && <ChotHDModal defaultCustomer={{ id: v.customer, customer_name: v.customer_name, customer_phone: v.customer_phone }} defaultLines={hop.dongDV} onClose={dong} onDone={() => { dong(); nhan(); khachH.tai() }} />}
  </>)}</Kho.Provider>
}

/** Một dịch vụ trong buổi. Ô thông số lưu khi rời ô, chỉ gửi ô vừa sửa. */
function Dong({ l, v, dtri, kho, sua, lam, doi, bo, lenDon, moMay, moSoDo, tai }) {
  const can = useCan(), chay = ['consulting', 'in_progress'].includes(v.status), het = ketThuc(v), g = v.courses.find(c => c.id === l.courses[0]), chon = v.courses.filter(c => c.service === l.service && (c.usable && c.left > 0 || l.courses.includes(c.id))), [xoa, setXoa] = useState(false)
  const ten = [...new Set([...l.param_names, ...Object.keys(l.params)])], co = ten.filter(k => l.params[k]).length, cu = l.last?.params, hoatDong = (kho.machines.length > 0 && l.machines.length > 0)
  return <div className="hs-dv"><div className="kh-fx"><b>{l.name}</b><Tag tone={l.done ? 'ok' : ''} plain={!l.done}>{l.done ? 'Đã làm' : het ? 'Không làm' : 'Chưa làm'}</Tag>{l.minutes > 0 && <span className="kh-mu">{l.minutes} phút</span>}<span className="kh-r kh-fx">{lam && chay && <Btn s p={!l.done} onClick={() => doi({ service: l.service, done: !l.done })}>{l.done ? 'Bỏ đánh dấu' : 'Đã làm xong'}</Btn>}{sua && can('appointments.create') && <Menu label={`Thao tác ${l.name}`} items={[['Bỏ khỏi buổi', () => setXoa(true)]]} />}</span></div>
    <div className="hs-lu"><label><span>Người làm</span>{sua ? <Chon label={`Người làm ${l.name}`} value={l.worker ?? ''} trong="Chưa chọn" onChange={x => doi({ service: l.service, worker: x ? +x : null })} options={[...chonNguoi(kho.bs), ...chonNguoi(kho.ktv, kho.bs.some(u => u.id === l.worker) ? null : l.worker, l.worker_name)]} /> : <b>{l.worker_name || 'chưa chọn'}</b>}</label>
      <label><span>Trừ vào gói</span>{sua && can('appointments.create') && chon.length > 0 ? <Chon label={`Trừ vào gói ${l.name}`} value={l.courses[0] ?? ''} trong="Không trừ gói" onChange={x => doi({ service: l.service, course: x ? +x : null })} options={chon.map(c => [c.id, `${c.contract}, còn ${c.left}/${c.total}`])} /> : <b>{g ? `${g.contract}, còn ${g.left}/${g.total}` : 'Không trừ gói'}</b>}</label>
      <label><span>Máy</span>{hoatDong ? <span><b>{l.machines.map(m => m.name).join(', ')}</b> {l.queue > 0 && v.status === 'waiting_treat' ? <button type="button" className="kh-lnk" onClick={moMay}>chờ, thứ {l.queue}</button> : v.status === 'in_progress' && l.machines.some(m => v.machines.includes(m.id)) && <Tag tone="bl" plain>đang dùng</Tag>}</span> : <b className="kh-mu">Không cần</b>}</label></div>
    {!l.courses.length && !het && dtri && <div className="kh-note wa">{chon.length ? 'Chưa chọn gói để trừ buổi.' : <>{v.courses.some(c => c.service === l.service && c.con_lai > 0) ? 'Gói dịch vụ này đã hết hạn, xin gia hạn ở Gói và buổi.' : 'Khách không còn gói dịch vụ này.'} {can('contracts.create') ? <Btn s onClick={() => lenDon([{ service_id: l.service, name: l.name, sessions: 1 }])}>Lên đơn</Btn> : 'Nhờ Sale lên đơn, hoặc ghi lý do khi khách về.'}</>}</div>}
    {can('charts.read') && (l.zones.length > 0 || (!het && dtri)) && <div className="kh-fx kh-sm"><span className="kh-mu">Vùng</span>{l.zones.length ? [...new Set(l.zones)].join(', ') : <span className="kh-mu">chưa đánh dấu</span>}<button type="button" className="kh-lnk" onClick={moSoDo}>{l.zones.length || !can('charts.update') ? 'Xem sơ đồ' : 'Đánh dấu'}</button></div>}
    {(ten.length > 0) && <div className="hs-tso"><div className="kh-fx kh-sm"><b>Thông số</b><span className="kh-mu">{co}/{ten.length} ô</span>{lam && cu && <span className="kh-r"><Btn s onClick={() => doi({ service: l.service, params: Object.fromEntries(Object.entries(cu).filter(([k]) => l.param_names.includes(k))) }, `Đã chép thông số ngày ${dmy(ngay(l.last.at))}, sửa lại nếu khác`)}>Chép lần trước {dmy(ngay(l.last.at)).slice(0, 5)}</Btn></span>}</div>
      <div className="hs-tsg">{ten.map(k => <label key={k}><span>{k}</span>{lam ? <OSo key={`${k}${l.params[k] ?? ''}`} ten={k} v={l.params[k] ?? ''} goi={cu?.[k] ? `lần trước ${cu[k]}` : ''} luu={x => doi({ service: l.service, params: { [k]: x } })} /> : <b>{l.params[k] || '—'}</b>}</label>)}</div></div>}
    <VatTu l={l} v={v} sua={v.can_edit && can('appointments.record') && can('appointments.update')} tai={tai} />
    {xoa && <Modal title={`Bỏ ${l.name} khỏi buổi?`} danger submitText="Bỏ" width={440} onClose={() => setXoa(false)} onSubmit={bo}><div>Thông số đã ghi của dịch vụ này cũng mất. Gói của khách không bị trừ.</div></Modal>}</div>
}
function OSo({ ten, v, goi, luu }) {
  const [x, setX] = useState(v), xong = () => { if (x.trim() !== v) luu(x.trim()) }
  return <input className="kh-in" aria-label={ten} maxLength={60} value={x} placeholder={goi} onChange={e => setX(e.target.value)} onBlur={xong} onKeyDown={e => { if (e.key === 'Enter') e.currentTarget.blur(); if (e.key === 'Escape') setX(v) }} />
}
function ThemDV({ v, kho, onClose, them }) {
  const co = i => v.courses.find(c => c.service === i && c.usable && c.left > 0), l = kho.services.filter(s => s.is_active !== false && !v.lines.some(x => x.service === s.id)).sort((a, b) => !!co(b.id) - !!co(a.id))
  return <Modal title="Thêm dịch vụ vào buổi" onClose={onClose}><div className="kh-chip">{l.map(s => <Nut key={s.id} onClick={async () => { if (await them({ service: s.id, add: true, ...(co(s.id) && { course: co(s.id).id }) }, `Đã thêm ${s.name}`)) onClose() }}>{s.name}{co(s.id) && `, còn ${co(s.id).left} buổi`}</Nut>)}{!l.length && <span className="kh-mu" style={{ width: 'auto' }}>Mọi dịch vụ đã có trong buổi.</span>}</div></Modal>
}
function NhatKy({ log }) {
  const [het, setHet] = useState(false)
  return <Card title="Nhật ký buổi này"><div className="kh-bd kh-stk">{log.slice(0, het ? 99 : 4).map(l => <div key={l.id} className="kh-sm"><span className="kh-mu">{gio(l.created_at)} {dmy(ngay(l.created_at)).slice(0, 5)}, {l.actor_name || 'Hệ thống'}</span><div>{l.summary}{l.reason && `, ${l.reason}`}</div>{Object.entries(l.changes ?? {}).filter(([k]) => k !== 'status').map(([k, c]) => Array.isArray(c) && <div key={k} className="kh-mu">{FIELD[k] ?? k}: {String(show(c[0], k))} → {String(show(c[1], k))}</div>)}</div>)}
    {!log.length && <span className="kh-mu">Chưa có.</span>}{log.length > 4 && <div><button type="button" className="kh-lnk" onClick={() => setHet(!het)}>{het ? 'Thu gọn' : `Xem cả ${log.length} dòng`}</button></div>}</div></Card>
}
