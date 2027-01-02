/* Bảng khách dùng chung cho Tele, Trực page, Sale, CSKH, Khách hàng. bp quyết định cột, ô số, bộ lọc; quyền quyết định nút và cột. */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { IconDownload, IconFilter } from '@tabler/icons-react'
import { updateAppointment } from '../../api/appointments'
import { getNguoi } from '../../api/calls'
import { getCustomer, getCustomers, updateCustomer, updateCustomerFrom } from '../../api/customers'
import { getClosed } from '../../api/don'
import { getAllUsers, getServices, getUiPrefs, saveUiPrefs } from '../../api/letan'
import { getProgramChoices } from '../../api/marketing2'
import TimeFilter, { Compare, OutsideNote } from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Btn, DataTable, Failed, Kanban, Loading, Menu, SavedViews, Search, Seg, Tag, showErr, useUrlState, xepCot } from '../../components/khung'
import useAuthStore from '../../store/authStore'
import useConfigStore, { catalogOptions, useCan, useCatalog, useScope, useVisitTypes } from '../../store/configStore'
import { addDays } from '../../utils/timeRange'
import { toExcel } from '../../utils/toExcel'
import CustomerFormModal from '../customers/CustomerFormModal'
import DatLichCho from '../lich/DatLichCho'
import ChotHDModal from '../sale/modals/ChotHDModal'
import { BUOC, CAN, CS, GIOI, THU_TU, TIEN, TINH, cacCot, maCan } from './cotKhach'
import { KhungGoi, LOAI, XinHoan, chepSo, lucGi } from './GhiGoi'
import GhiKhieuNai from '../khieunai/GhiKhieuNai'
import GiaoKhach from './GiaoKhach'
import { QUYEN } from './ViecHomNay'
import './goi.css'

const NEN = { q: '', xem: 'ds', o: '', nv: '', tt: '', viec: '', nguon: '', nhom: '', ct: '', tinh: '', gt: '', dv: '', data: '', buoc: '', cg: '', xep: '', trang: '1' }
const MOC = [['tao', 'Ngày để số'], ['hen', 'Ngày hẹn'], ['den', 'Ngày đến']]
/** Bấm ô số thì lọc bằng đúng điều kiện đã đếm. */
const O = {
  tele: { chua: { status: 'chua_goi', is_customer: false }, nong: { data_type: 'nong', is_customer: false }, hen: { hen: 'tele' }, dat: { status: 'dat_lich' } },
  sale: { cho: { step: 'cho' }, cc: { step: 'cc' }, don: { don: true }, mua: { step: 'mua' }, hen: { hen: 'sale' } },
  cskh: { can: { can: 'all' }, theo: { care_status: 'dang_theo' }, kn: { care_status: 'khieu_nai' }, het: { can: 'low' } },
  kh: { moi: { moi: true }, can: { can: 'all' }, no: { no: true } }, truc: {},
}
const COT_KB = {
  tele: [['moi', 'Chưa gọi', ''], ['theo', 'Đang theo', 'wa'], ['dat', 'Đã đặt lịch', 'bl'], ['den', 'Đã đến', 'ok'], ['ko', 'Không thành', 'rd']],
  sale: Object.entries(BUOC).map(([k, [l, t]]) => [k, l, t]), cskh: Object.entries(CS).map(([k, [l, t]]) => [k, l, t]),
}
const CAP_KB = 200, XEP = { status: 'status', data_type: 'data_type', call_count: 'call_count', step: 'step', full_name: 'full_name', source: 'source', customer_group: 'customer_group', province: 'province', care_status: 'care_status', created_at: 'created_at' }

/** o, setO: ô số đang bấm ở đầu màn. lai: số tăng thì tải lại. onDoi: có thay đổi, để đầu màn tính lại số. */
export default function BangKhach(p) { const san = useConfigStore(s => !!s.perms); useCan(); return san ? <Bang {...p} /> : <Loading /> }      // quyền tải xong mới biết mở sẵn khách của ai
function Bang({ bp, base = {}, lai, giauTien, onDoi, so }) {
  const nav = useNavigate(), can = useCan(), me = useAuthStore(s => s.user?.id), v = useVisitTypes(), docHet = useScope('customers.read') === 'all', goiSc = useScope(QUYEN[bp] ?? 'leads.call')
  const cuaMinh = docHet && goiSc === 'mine' && bp in QUYEN                      // xem được mọi khách nhưng việc là khách của mình: mở sẵn "của tôi"
  const [f, set, datLai] = useUrlState({ ...NEN, nv: cuaMinh ? String(me) : '' }), trang = +f.trang || 1, loc = x => set({ trang: '1', ...x })
  const data = ['tele', 'truc'].includes(bp), t = useTimeRange(`kh-${bp}`, { def: data ? 'mo' : 'all', bases: bp === 'cskh' ? [MOC[1], MOC[2], MOC[0]] : MOC })
  const dm = { lead_status: useCatalog('lead_status'), source: useCatalog('source'), group: useCatalog('group') }
  const [d, setD] = useState(null), [hong, setHong] = useState(false), [cu, setCu] = useState(null), [sot, setSot] = useState(0), [ban, setBan] = useState(false)
  const [chon, setChon] = useState([]), [hop, setHop] = useState(null), [mo, setMo] = useState(false), [tim, setTim] = useState(f.q)
  const [dichVu, setDichVu] = useState([]), [ctrinh, setCtrinh] = useState([]), [ho, setHo] = useState([])
  useEffect(() => { getServices().then(r => setDichVu(r.data?.results ?? r.data ?? [])).catch(() => {}); getProgramChoices().then(r => setCtrinh(r.data.items)).catch(() => {}); getAllUsers().then(r => setHo(r.data?.results ?? r.data ?? [])).catch(() => {}) }, [])
  const nguoi = useMemo(() => { const l = (...r) => ho.filter(u => r.includes(u.role)).map(u => [String(u.id), u.display_name ?? u.email]); return { tele: l('TELE', 'LEAD_TELE'), sale: l('SALE', 'LEAD_SALE'), cskh: l('CSKH', 'LEAD_CSKH'), ads: l('MKT', 'LEAD_MKT') } }, [ho])
  const [nvLoc, setNvLoc] = useState([])
  useEffect(() => { if (bp in QUYEN && ['team', 'all'].includes(goiSc)) getNguoi(bp).then(r => setNvLoc(r.data.map(p => [String(p.id), p.name]))).catch(() => {}) }, [bp, goiSc])

  // ---- cột theo tài khoản
  const key = `khach_${bp}`, [pre, setPre] = useState({ an: null, thuTu: null, so: 50 })
  useEffect(() => { let on = true; getUiPrefs().then(r => { const b = (r.data ?? r)?.[key]; if (on && b) setPre(p => ({ ...p, ...b })) }).catch(() => {}); return () => { on = false } }, [key])
  const nho = x => { setPre(p => ({ ...p, ...x })); saveUiPrefs({ [key]: x }).catch(() => {}) }

  // ---- tải
  useEffect(() => { const h = setTimeout(() => tim !== f.q && loc({ q: tim }), 350); return () => clearTimeout(h) }, [tim])    
  useEffect(() => { setTim(f.q) }, [f.q])
  const kb = f.xem === 'kb' && COT_KB[bp], [viecLoai, viecMa] = f.viec.split(':'), dungNV = bp in QUYEN ? (f.nv === '-' ? { unassigned_role: bp } : f.nv ? { [bp]: f.nv } : {}) : f.nv === '-' ? {} : f.nv ? { assigned_to: f.nv } : {}
  const loi = { ...base, ...(f.tt && { status: f.tt }), ...(f.nguon && { source: f.nguon }), ...(f.nhom && { customer_group: f.nhom }), ...(f.ct && { program: f.ct }), ...(f.tinh && { province: f.tinh }), ...(f.gt && { gender: f.gt }), ...(f.dv && { services_interest: f.dv }), ...(f.data && { data_type: f.data }), ...(f.buoc && { step: f.buoc }), ...(f.cg && { unassigned_role: f.cg }), ...dungNV, ...(viecLoai === 'cl' ? { can: viecMa } : viecLoai === 'cs' ? { care_status: viecMa } : {}), ...(O[bp][f.o] ?? {}), ...(f.q && { search: f.q }) }
  const moiLuc = !!(f.q || f.o), [sk, sd] = f.xep.split(':'), xep = XEP[sk] ? { ordering: `${sd === 'desc' ? '-' : ''}${XEP[sk]}` } : {}
  const q0 = JSON.stringify({ ...loi, ...xep }), qt = JSON.stringify(moiLuc ? {} : { basis: t.base, ...t.params }), qp = JSON.stringify(t.prevParams && !moiLuc ? { basis: t.base, ...t.prevParams } : null), luot = useRef(0)
  const tai = useCallback(async (im) => {
    const n = ++luot.current, p = JSON.parse(q0), khoang = JSON.parse(qt), truoc = JSON.parse(qp); if (!im) setBan(true)
    try {
      const r = await getCustomers({ ...p, ...khoang, page: kb ? 1 : trang, page_size: kb ? CAP_KB : pre.so })
      if (n !== luot.current) return
      setD(r.data); setHong(false); setCu(null); setSot(0)
      if (truoc) getCustomers({ ...p, ...truoc, page: 1, page_size: 1 }).then(x => n === luot.current && setCu(x.data.count)).catch(() => {})
      if (data && khoang.basis === 'tao' && khoang.from && !p.status) getCustomers({ ...p, status: 'chua_goi', created_before: addDays(khoang.from, -1), page: 1, page_size: 1 }).then(x => n === luot.current && setSot(x.data.count)).catch(() => {})
    } catch (e) { if (n !== luot.current) return; if (e?.response?.status === 404 && trang > 1) set({ trang: '1' }); else setHong(true) } finally { if (n === luot.current) setBan(false) }
  }, [q0, qt, qp, trang, pre.so, !!kb])    
  useEffect(() => { tai() }, [tai])
  useEffect(() => { if (lai) tai(true) }, [lai])    
  useEffect(() => { setChon([]) }, [q0, qt, f.xem])
  const boTrang = useRef(t.params); useEffect(() => { if (JSON.stringify(boTrang.current) !== JSON.stringify(t.params)) { boTrang.current = t.params; if (trang > 1) set({ trang: '1' }) } }, [t.params])    

  // ---- sửa: chỉ dòng vừa sửa đổi, bảng không tải lại
  const motDong = async c => { const r = await getCustomers({ ids: c.id, page_size: 1 }); const x = r.data.results?.[0]; setD(o => o && { ...o, results: o.results.map(y => (y.id === c.id ? x ?? y : y)) }); onDoi?.() }
  const sua = async (c, x) => { await updateCustomer(c.id, x); toast.success('Đã lưu'); await motDong(c) }
  const hen = async (c, { date, time }) => {
    await updateCustomerFrom(c.id, { appointment_date: date || null, appointment_time: time || '' }, bp === 'cskh' ? 'cskh' : null); toast.success('Đã lưu lịch hẹn'); await motDong(c)
    if (date) getClosed({ date, time: time || undefined }).then(r => r.data.closed && toast(`Ngày này ${r.data.closed.clinic || 'cơ sở'} đóng cửa: ${r.data.closed.name}. Lịch vẫn được lưu.`, { icon: '⚠️', duration: 7000 })).catch(() => {})
  }
  const goiToi = (c, id, x) => updateAppointment(id, { treatment_course_ids: x }).then(() => motDong(c))
  const tu = bp === 'kh' ? '' : `?from=${bp}`, hoSo = c => nav(`/customers/${c.id}${tu}`)
  const [m0, a0] = THU_TU[bp], lam = cacCot({ bp, can, dm, v, nguoi, dichVu, mo: hoSo, sua, hen, goiToi })
  const columns = `${m0} ${a0}`.split(' ').filter(k => !giauTien || !TIEN.includes(k)).map(lam).filter(Boolean), hidden = pre.an ?? a0.split(' ')
  const goiDuoc = bp in QUYEN && !!goiSc, duocGoi = c => goiDuoc && (goiSc !== 'mine' || c[bp] === me), choGiao = can(`assign.${bp}`), gon = c => ({ id: c.id, name: c.full_name, phone: c.phone })
  const excel = async ids => {
    try {
      const { renderToStaticMarkup } = await import('react-dom/server')
      const l = (await getCustomers({ ...JSON.parse(q0), ...(ids ? { ids: ids.join(',') } : JSON.parse(qt)), page: 1, page_size: 1000 })).data
      const chu = x => { const s = new DOMParser().parseFromString(renderToStaticMarkup(<>{x}</>), 'text/html').body.textContent.replace(/\s+/g, ' ').trim(); return s === '—' ? '' : s }
      const cs = xepCot(columns, pre.thuTu).filter(c => !hidden.includes(c.key)), sdt = can('col.phone')
      toExcel(`khach-${bp}-${t.all || moiLuc ? 'tat-ca' : `${t.a}_${t.b}`}`, [cs[0].label, ...(sdt ? ['Số điện thoại'] : []), ...cs.slice(1).map(c => c.label)], l.results.map(r => { const g = c => (c.raw ? c.raw(r) : chu(c.render(r))); return [g(cs[0]), ...(sdt ? [r.phone] : []), ...cs.slice(1).map(g)] }))
      if (l.count > 1000) toast(`File có 1.000 khách đầu trên ${l.count.toLocaleString('vi-VN')}. Chọn khoảng ngắn hơn để lấy đủ.`, { duration: 7000 })
    } catch (e) { showErr(e, 'Không xuất được file') }
  }
  const treat = v.active.find(x => x.data?.treat)?.code
  const menu = c => [['Hồ sơ khách', () => hoSo(c)], duocGoi(c) && ['Ghi kết quả gọi', () => setHop({ k: 'goi', c })], duocGoi(c) && ['Hẹn gọi lại', () => setHop({ k: 'goi', c, san: 'hen' })],
    can('appointments.create') && ['Đặt lịch', () => setHop({ k: 'dat', c })], can('complaints.create') && ['Ghi khiếu nại', () => setHop({ k: 'kn', c })], can('col.phone') && ['Chép số điện thoại', () => chepSo(c.phone)], can('customers.update') && ['Sửa thông tin', () => getCustomer(c.id).then(r => setHop({ k: 'sua', c: r.data })).catch(e => showErr(e, 'Không mở được hồ sơ'))],
    ['sale', 'cskh', 'kh'].includes(bp) && can('contracts.create') && ['Tạo hoá đơn', () => setHop({ k: 'don', c })], choGiao && ['Giao người phụ trách', () => setHop({ k: 'giao', l: [c] })],
    bp === 'tele' && duocGoi(c) && !c.is_customer && c.status !== 'hoan_so' && ['Xin hoàn số', () => setHop({ k: 'hoan', c })]]
  const queue = useMemo(() => new Set(dm.lead_status.filter(s => s.data?.queue).map(s => s.code)), [dm.lead_status])
  const nut = c => (bp === 'tele' && choGiao && !c.tele && !c.sale && !c.is_customer && queue.has(c.status) ? <Btn s onClick={() => setHop({ k: 'giao', l: [c] })}>Giao Tele</Btn> : duocGoi(c) && !(bp === 'tele' && ['dat_lich', 'hoan_so'].includes(c.status)) ? <Btn s onClick={() => setHop({ k: 'goi', c })}>Ghi kết quả gọi</Btn> : null)
  const thao = c => <span style={{ display: 'inline-flex', gap: 4, alignItems: 'center' }}>{nut(c)}<Menu label={`Thao tác ${c.full_name}`} items={menu(c)} /></span>
  const doi = () => { tai(true); onDoi?.(); setChon([]) }, dong = () => setHop(null)

  // ---- bảng kéo thả
  const cotCua = c => (bp === 'cskh' ? c.care_status : bp === 'sale' ? c.step : ['mua', 'don', 'cc'].includes(c.step) ? 'den' : c.status === 'chua_goi' ? 'moi' : c.status === 'dat_lich' ? 'dat' : queue.has(c.status) || c.hen_goi?.tele ? 'theo' : 'ko')
  const tha = async (c, k) => {
    if (bp === 'cskh' && k === 'khieu_nai') return can('complaints.create') ? setHop({ k: 'kn', c }) : toast('Bạn không có quyền ghi khiếu nại.')
    if (bp === 'cskh') { try { await sua(c, { care_status: k }) } catch (e) { showErr(e) } return }
    if (k === 'dat' && can('appointments.create')) return setHop({ k: 'dat', c })
    if (['theo', 'ko'].includes(k)) return setHop({ k: 'goi', c, san: k === 'theo' ? 'hen' : undefined })
    toast(k === 'den' ? 'Khách đến thì lễ tân bấm ở màn Lễ tân, thẻ tự sang.' : 'Không kéo về cột này được.')
  }
  const the = (c, drag) => <article key={c.id} className="kh-kc" {...drag} onClick={() => hoSo(c)}><h4>{c.full_name}</h4><Menu label={`Thao tác ${c.full_name}`} items={menu(c)} />{can('col.phone') && <div className="kh-mu kh-sm">{c.phone}</div>}
    <div className="kh-fx" style={{ gap: 5 }}>{c.services_interest_names?.slice(0, 2).map(s => <Tag key={s} plain>{s}</Tag>)}{bp !== 'cskh' && c.data_type === 'nong' && <Tag plain tone="rd xs">{LOAI.nong[0]}</Tag>}{c.hen_goi?.[bp] && <Tag plain tone={new Date(c.hen_goi[bp].at) <= new Date() ? 'rd xs' : 'wa xs'}>Gọi {lucGi(c.hen_goi[bp].at)}</Tag>}{bp === 'cskh' && !['ok', 'muted'].includes(maCan(c.can_lien_he)) && <Tag plain tone={`${CAN[maCan(c.can_lien_he)]?.[1]} xs`}>{CAN[maCan(c.can_lien_he)]?.[0]}</Tag>}{c.next_appt && !c.next_appt.is_past && <Tag plain tone="bl xs">Hẹn {c.next_appt.time} {c.next_appt.date.slice(5).split('-').reverse().join('/')}</Tag>}</div>
    {bp === 'sale' && c.unsold_reason && <div className="kh-sm">{c.unsold_reason}</div>}<div className="kh-kf" onClick={e => e.stopPropagation()}><span className="kh-mu kh-sm">{c[`${bp}_name`] || 'Chưa giao'}</span>{nut(c)}</div></article>

  // ---- bộ lọc
  const oSo = so?.filter(Boolean) ?? [], LOC = [bp !== 'cskh' && bp !== 'kh' && ['tt', 'Trạng thái data', catalogOptions(dm.lead_status, f.tt).map(o => [o.value, o.label])], bp !== 'cskh' && bp !== 'kh' && ['data', 'Loại data', Object.entries(LOAI).map(([k, x]) => [k, x[0]])], bp === 'sale' && ['buoc', 'Bước bán hàng', Object.entries(BUOC).map(([k, x]) => [k, x[0]])],
    ['nguon', 'Nguồn', catalogOptions(dm.source, f.nguon).map(o => [o.value, o.label])], ctrinh.length > 0 && ['ct', 'Chương trình', ctrinh.map(p => [String(p.id), p.name])], ['nhom', 'Nhóm khách', catalogOptions(dm.group, f.nhom, 'name').map(o => [o.value, o.label])], ['tinh', 'Tỉnh, thành', TINH.map(x => [x, x])], ['gt', 'Giới tính', Object.entries(GIOI)], ['dv', 'Dịch vụ quan tâm', dichVu.map(s => [String(s.id), s.name])],
    ['cg', 'Chưa phân công', [['tele', 'Chưa có Tele'], ['sale', 'Chưa có Sale'], ['cskh', 'Chưa có CSKH'], ['ads', 'Chưa có Ads']]]].filter(Boolean)
  const dangLoc = LOC.filter(([k]) => f[k]).length, ngoai = bp in QUYEN ? nvLoc : ho.filter(u => ['TELE', 'LEAD_TELE', 'SALE', 'LEAD_SALE', 'CSKH', 'LEAD_CSKH', 'MKT', 'LEAD_MKT'].includes(u.role)).map(u => [String(u.id), u.display_name ?? u.email])
  const boXem = Object.fromEntries(Object.entries(f).filter(([k]) => !['q', 'trang'].includes(k)))
  return <>
    {oSo.length > 0 && <div className="kh-kpi go-kpi">{oSo.map(({ k, label, value, tone = '', tien }) => k === undefined ? <div key={label} className={tone}><span>{label}</span><b className={tien ? 't' : ''}>{value}</b></div> : <button type="button" key={label} aria-pressed={f.o === k} className={`${value ? tone : ''}${f.o === k && k ? ' dc' : ''}`} onClick={() => loc({ o: f.o === k ? '' : k })}><span>{label}</span><b className={tien ? 't' : ''}>{value}</b></button>)}</div>}
    <div className="kh-fx">
      {COT_KB[bp] && <Seg label="Cách xem" value={f.xem} onChange={xem => set({ xem, trang: '1' })} options={[['ds', 'Danh sách'], ['kb', 'Bảng']]} />}
      <Search value={tim} onChange={setTim} placeholder="Tìm tên, SĐT" />
      {cuaMinh ? <Seg label="Khách của ai" value={f.nv === String(me) ? 'toi' : 'het'} onChange={x => loc({ nv: x === 'toi' ? String(me) : '' })} options={[['toi', 'Của tôi'], ['het', 'Mọi khách']]} />
        : ngoai.length > 0 && <select className="kh-in w0" aria-label="Người phụ trách" value={f.nv} onChange={e => loc({ nv: e.target.value })}><option value="">Mọi người phụ trách</option>{ngoai.map(([k, l]) => <option key={k} value={k}>{l}</option>)}{bp in QUYEN && <option value="-">Chưa giao</option>}</select>}
      {['cskh', 'kh'].includes(bp) && <select className="kh-in w0" aria-label="Việc cần làm, tình trạng" value={f.viec} onChange={e => loc({ viec: e.target.value })}><option value="">Mọi tình trạng</option><optgroup label="Việc cần làm">{['care', 'react', 'book', 'risk', 'missed', 'complaint', 'review', 'winback', 'callback', 'expire', 'low'].map(k => <option key={k} value={`cl:${k}`}>{CAN[k][0]}</option>)}</optgroup><optgroup label="Tình trạng">{Object.entries(CS).map(([k, x]) => <option key={k} value={`cs:${k}`}>{x[0]}</option>)}</optgroup></select>}
      <TimeFilter t={t} future compare searching={moiLuc} /><Compare t={t} now={d?.count ?? 0} prev={cu} />
      <span className="kh-r kh-fx"><Btn aria-pressed={mo} onClick={() => setMo(!mo)}><IconFilter size={15} />Bộ lọc{dangLoc > 0 && ` ${dangLoc}`}</Btn><SavedViews name={key} state={boXem} onApply={datLai} /></span>
    </div>
    {mo && <div className="kh-card kh-bd"><div className="go-loc">{LOC.map(([k, l, o]) => <label key={k} className="kh-f"><span>{l}</span><select className="kh-in" aria-label={l} value={f[k]} onChange={e => loc({ [k]: e.target.value })}><option value="">Tất cả</option>{o.map(([x, y]) => <option key={x} value={x}>{y}</option>)}</select></label>)}</div>{dangLoc > 0 && <div style={{ marginTop: 10 }}><button type="button" className="kh-lnk" onClick={() => loc(Object.fromEntries(LOC.map(([k]) => [k, ''])))}>Bỏ lọc</button></div>}</div>}
    <OutsideNote n={sot} what="khách chưa gọi" onShow={() => { loc({ tt: 'chua_goi' }); t.showAll() }} />
    {chon.length > 0 && <div className="kh-note go-chon kh-fx"><b>Đã chọn {chon.length} khách</b>{choGiao && <Btn s p onClick={() => setHop({ k: 'giao', l: d.results.filter(c => chon.includes(c.id)), ids: chon })}>Giao người phụ trách</Btn>}<Btn s onClick={() => excel(chon)}>Xuất Excel</Btn><button type="button" className="kh-lnk kh-r" onClick={() => setChon([])}>Bỏ chọn</button></div>}
    {hong ? <Failed onRetry={() => { setHong(false); tai() }} /> : !d ? <Loading />
      : kb ? <>{d.count > CAP_KB && <div className="kh-note wa">Đang hiện {CAP_KB} trên {d.count.toLocaleString('vi-VN')} khách. Lọc bớt để thấy đủ.</div>}<Kanban columns={kb.map(([k, label, tone]) => ({ key: k, label, tone }))} items={d.results} colOf={cotCua} card={the} canDrag={c => bp !== 'sale' && can('customers.update') && (bp === 'cskh' || (duocGoi(c) && cotCua(c) !== 'den'))} onDrop={tha} /></>
        : <div className="kh-fill" style={{ display: 'flex', flexDirection: 'column', opacity: ban ? .55 : 1 }}><DataTable pin columns={columns} rows={d.results} hidden={hidden} onHidden={x => nho({ an: x })} order={pre.thuTu} onOrder={x => nho({ thuTu: x })} sort={f.xep} onSort={x => loc({ xep: x })} actions={thao} empty="Không có khách nào khớp." picked={choGiao || bp !== 'truc' ? chon : undefined} onPick={choGiao || bp !== 'truc' ? setChon : undefined}
          server={{ page: trang, size: pre.so, count: d.count, onPage: n => set({ trang: String(n) }), onSize: so => { nho({ so }); set({ trang: '1' }) } }} foot={<Btn s onClick={() => excel()}><IconDownload size={15} />Xuất Excel</Btn>} /></div>}
    {hop?.k === 'goi' && <KhungGoi dept={bp} khach={gon(hop.c)} san={hop.san} onClose={dong} onXong={doi} />}
    {hop?.k === 'dat' && <DatLichCho khach={gon(hop.c)} moi={{ visit_type: bp === 'cskh' && treat ? treat : 'tu_van', services: bp === 'cskh' ? [] : hop.c.services_interest ?? [] }} onClose={dong} onDone={doi} />}
    {hop?.k === 'don' && <ChotHDModal defaultCustomer={{ id: hop.c.id, customer_name: hop.c.full_name, customer_phone: hop.c.phone }} onClose={dong} onDone={doi} />}
    {hop?.k === 'giao' && <GiaoKhach dept={bp} khach={hop.ids ? hop.ids.map(i => ({ id: i, owner: hop.l.find(c => c.id === i)?.[bp] })) : hop.l.map(c => ({ id: c.id, owner: c[bp] }))} thuHoi={hop.l.some(c => c[bp])} onClose={dong} onDone={doi} />}
    {hop?.k === 'kn' && <GhiKhieuNai san={{ khach: gon(hop.c), kenh: 'dien_thoai' }} onClose={dong} onDone={doi} />}
    {hop?.k === 'hoan' && <XinHoan khach={gon(hop.c)} onClose={dong} onDone={doi} />}
    {hop?.k === 'sua' && <CustomerFormModal customer={hop.c} onClose={dong} onSaved={doi} />}
  </>
}
