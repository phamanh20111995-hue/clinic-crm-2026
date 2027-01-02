/* Hồ sơ khách. Mở từ mọi bộ phận; quyền quyết định thấy gì. ?from=truc: mở từ Trực page, không hiện tiền. */
import { useCallback, useEffect, useState } from 'react'
import { useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { IconChevronLeft, IconPencil, IconPlus, IconRefresh } from '@tabler/icons-react'
import { Body, Btn, Card, Empty, Failed, Kpis, Loading, Menu, Page, Tag } from '../../components/khung'
import { getCustomerCourses } from '../../api/customerDetail'
import { useCan, useCatalog } from '../../store/configStore'
import { dmy } from '../../utils/timeRange'
import { Album } from '../anh/KhoAnh'
import CustomerFormModal from '../customers/CustomerFormModal'
import DatLichCho from '../lich/DatLichCho'
import { ngay, vnd } from '../lich/chung'
import GhiChu, { useGhiChu } from '../kham/GhiChu'
import SoDo from '../kham/SoDo.jsx'
import { conNgay } from './hanGoi'
import useTienSu from './useTienSu'
import ChotHDModal from '../sale/modals/ChotHDModal'
import GhiNhanhModal from './modals/GhiNhanhModal'
import MergeModal from './modals/MergeModal'
import AnhTab from './tabs/AnhTab'
import BieuMauTT51Tab from './tabs/BieuMauTT51Tab'
import GoiTheTab from './tabs/GoiTheTab'
import GhiKhieuNai from '../khieunai/GhiKhieuNai'
import TaiChinhTab from './tabs/TaiChinhTab'
import TienSuTab from './tabs/TienSuTab'
import TongQuanTab from './tabs/TongQuanTab'
import useKhach from './useKhach'
import '../lich/lich.css'
import '../kham/kham.css'

const truoc = s => { const n = Math.floor((Date.now() - new Date(s)) / 864e5); return n <= 0 ? 'Hôm nay' : n === 1 ? 'Hôm qua' : `${n} ngày trước` }
export default function CustomerDetailPage() {
  const id = +useParams().id, nav = useNavigate(), [sp, setSp] = useSearchParams(), can = useCan(), truc = sp.get('from') === 'truc'
  const { khach: c, don, loi, tai } = useKhach(id), [ts, taiTS] = useTienSu(id), [ghi, taiGhi] = useGhiChu(id), [hop, setHop] = useState(null), [moc, setMoc] = useState(0), [daMo, setDaMo] = useState(sp.get('tab') === 'sodo'), [stamp, setStamp] = useState(0)
  const nhom = useCatalog('lead_status'), tien = !truc && can('customers.view_money'), no = !truc && can('customers.view_debt'), sdt = !can('appointments.record') || can('customers.update')
  const [goi, setGoi] = useState(null), taiGoi = useCallback(() => { getCustomerCourses(id).then(r => setGoi(r.data?.results ?? r.data ?? [])).catch(() => setGoi(o => o || false)) }, [id])
  useEffect(() => { setGoi(null); taiGoi() }, [taiGoi])
  const lai = useCallback(() => { tai(); taiTS(); taiGhi(); taiGoi(); setStamp(n => n + 1) }, [tai, taiTS, taiGhi, taiGoi]), dong = () => setHop(null)
  const tabs = [['tongquan', 'Tổng quan'], ['tiensu', 'Tiền sử'], can('charts.read') && ['sodo', `Sơ đồ${moc ? ` ${moc}` : ''}`], ['anh', 'Ảnh'], ['goi', 'Gói và buổi'], !truc && can('contracts.read') && ['thanhtoan', 'Thanh toán'], ['bieumau', 'Biểu mẫu'], ['tuongtac', 'Tương tác']].filter(Boolean).map(([key, label]) => ({ key, label, title: 'Hồ sơ khách' }))
  const t0 = sp.get('tab'), tab = tabs.some(t => t.key === t0) ? t0 : 'tongquan'
  const sang = k => { if (k === 'sodo') setDaMo(true); const p = new URLSearchParams(sp); k === 'tongquan' ? p.delete('tab') : p.set('tab', k); setSp(p, { replace: true }) }
  const page = x => <Page title="Hồ sơ khách" groups={[{ key: 'k', label: 'Hồ sơ khách', tabs }]} tab={tab} onTab={sang} actions={<><Btn onClick={() => (window.history.state?.idx > 0 ? nav(-1) : nav('/'))}><IconChevronLeft size={16} />Quay lại</Btn><Btn onClick={lai}><IconRefresh size={16} />Tải lại</Btn></>}><Body>{x}</Body></Page>
  if (loi === 'quyen' && can('photos.all')) return page(<Album id={id} onClose={() => (window.history.state?.idx > 0 ? nav(-1) : nav('/'))} trong={<Empty title="Không xem được hồ sơ này">Khách không còn, hoặc ngoài phạm vi bạn được xem.</Empty>} />)
  if (loi === 'quyen') return page(<Empty title="Không xem được hồ sơ này">Khách không còn, hoặc ngoài phạm vi bạn được xem.</Empty>)
  if (loi) return page(<Failed onRetry={tai} />)
  if (!c) return page(<Loading />)
  const gon = { id: c.id, name: c.full_name, phone: c.phone }, tt = nhom.find(s => s.code === c.status), lenDon = dongDV => setHop({ k: 'don', dongDV }), lanDen = c.luot_den || {}
  const dangNo = don.filter(x => x.approval_status === 'approved' && Number(x.con_no ?? 0) > 0 && x.due_date).sort((a, b) => a.due_date.localeCompare(b.due_date)), qua = dangNo.filter(x => conNgay(x.due_date) < 0).length, gt = tien && goi && goi.some(g => g.value != null) ? goi.filter(g => g.buoi_con_lai > 0).reduce((s, g) => s + Number(g.value ?? 0), 0) : null
  return page(<>
    <section className="kh-card hs-dk"><div className="kh-fx"><span className="kh-av hs-dai">{(c.full_name || '?').trim().split(/\s+/).at(-1)[0]}</span><div style={{ minWidth: 0 }}><div className="kh-fx"><b className="hs-ten">{c.full_name}</b>{c.customer_group && <Tag tone="vi">{c.customer_group}</Tag>}{(tt || c.status_display) && <Tag color={tt?.color}>{tt?.name ?? c.status_display}</Tag>}{c.data_type_display && <Tag plain tone={{ nong: 'rd', am: 'wa' }[c.data_type] ?? ''}>{c.data_type_display}</Tag>}{c.care_status === 'khieu_nai' && <Tag tone="rd">Khiếu nại</Tag>}</div>
      <div className="kh-mu">{[`Mã KH ${c.id}`, sdt && c.phone, [{ M: 'nam', F: 'nữ' }[c.gender], c.dob && `${new Date().getFullYear() - +c.dob.slice(0, 4)} tuổi`].filter(Boolean).join(' '), c.source_display, `khách từ ${dmy(ngay(c.created_at))}`].filter(Boolean).join(', ')}</div></div>
      <span className="kh-r kh-fx"><Menu label="Thao tác hồ sơ" items={[['Ghi nhanh', () => setHop({ k: 'ghi' })], can('complaints.create') && ['Ghi khiếu nại', () => setHop({ k: 'kn' })], can('customers.merge') && ['Gộp với khách khác', () => setHop({ k: 'gop' })], !truc && can('contracts.create') && ['Tạo hoá đơn', () => lenDon()]]} />{can('customers.update') && <Btn onClick={() => setHop({ k: 'sua' })}><IconPencil size={16} />Sửa</Btn>}{can('appointments.create') && <Btn p onClick={() => setHop({ k: 'dat' })}><IconPlus size={16} />Đặt lịch</Btn>}</span></div>
      {ts && (ts.alerts.length > 0 || ts.unasked > 0) && <div className={`kh-fx ${ts.alerts.length ? 'hs-cb' : ''}`}>{ts.alerts.length > 0 && <><b>Lưu ý y tế</b>{ts.alerts.map(x => <Tag key={x} tone="rd">{x}</Tag>)}</>}{ts.unasked > 0 && tab !== 'tiensu' && <button type="button" className="kh-lnk" onClick={() => sang('tiensu')}>{ts.alerts.length ? 'Còn ' : 'Tiền sử: còn '}{ts.unasked} câu chưa hỏi</button>}</div>}</section>
    {['tongquan', 'goi', 'thanhtoan'].includes(tab) && <Kpis items={[tien && { label: 'Đã chi tiêu', value: c.total_paid == null ? '—' : vnd(c.total_paid), sub: c.total_paid == null ? 'ngoài phạm vi của bạn' : `${don.length} đơn hàng` }, no && { label: 'Công nợ', value: c.total_debt == null ? '—' : vnd(c.total_debt), sub: c.total_debt == null ? 'ngoài phạm vi của bạn' : +c.total_debt > 0 ? (qua ? `${qua} đơn quá hẹn trả` : dangNo[0] ? `hẹn trả ${dmy(dangNo[0].due_date)}` : 'còn nợ') : 'không nợ', tone: +c.total_debt > 0 ? 'wa' : '' },
      { label: 'Buổi còn lại', value: c.buoi_con_lai ?? 0, sub: gt > 0 ? `giá trị ${vnd(gt)}` : undefined }, { label: 'Lượt đến', value: lanDen.count ?? 0, sub: lanDen.last_date ? `lần cuối ${dmy(ngay(lanDen.last_date))}` : 'chưa đến' }, { label: 'Liên hệ gần nhất', value: c.last_care_date ? truoc(c.last_care_date) : '—', sub: c.last_care_date ? dmy(ngay(c.last_care_date)) : 'chưa liên hệ' }].filter(Boolean)} />}
    {tab === 'tongquan' && <TongQuanTab khach={c} goi={goi} onGhiKN={() => setHop({ k: 'kn' })} onChanged={tai} sdt={sdt} ghi={ghi} sang={sang} stamp={stamp} />}
    {tab === 'tiensu' && <TienSuTab khach={id} onChanged={taiTS} />}
    {(daMo || tab === 'sodo') && can('charts.read') && <div className="kh-stk" style={tab === 'sodo' ? undefined : { display: 'none' }}><SoDo khach={gon} onDon={truc ? undefined : lenDon} onDem={setMoc} /></div>}
    {tab === 'anh' && <AnhTab customer={c} canUpload={can('customers.photos')} onChanged={tai} />}
    {tab === 'goi' && <GoiTheTab key={stamp} customer={c} contracts={don} canBook={can('appointments.create')} canMoney={!truc && can('contracts.read')} onDon={truc ? undefined : lenDon} onChanged={() => { tai(); taiGoi() }} />}
    {tab === 'thanhtoan' && <TaiChinhTab contracts={don} customer={c} onChanged={lai} />}
    {tab === 'bieumau' && <BieuMauTT51Tab customer={c} />}
    {tab === 'tuongtac' && <Card title="Tương tác"><GhiChu khach={id} ds={ghi} tai={() => { taiGhi(); tai() }} kenh={['khai_thac', 'cham_soc', 'dieu_tri', 'noi_bo']} /></Card>}
    {hop?.k === 'sua' && <CustomerFormModal customer={c} onClose={dong} onSaved={lai} />}
    {hop?.k === 'dat' && <DatLichCho khach={gon} onClose={dong} onDone={lai} />}
    {hop?.k === 'kn' && <GhiKhieuNai san={{ khach: gon }} onClose={dong} onDone={lai} />}
    {hop?.k === 'ghi' && <GhiNhanhModal customer={c} onClose={dong} onDone={lai} />}
    {hop?.k === 'gop' && <MergeModal customer={c} onClose={dong} onMerged={() => { dong(); lai() }} />}
    {hop?.k === 'don' && <ChotHDModal defaultCustomer={{ id: c.id, customer_name: c.full_name, customer_phone: c.phone }} defaultLines={hop.dongDV} onClose={dong} onDone={() => { dong(); lai() }} />}
  </>)
}
