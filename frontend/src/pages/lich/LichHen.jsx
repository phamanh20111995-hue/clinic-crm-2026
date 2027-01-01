/* Màn Lịch hẹn, dùng chung cho Lễ tân, Bác sĩ KTV, Marketing. bp quyết định cột, thẻ, ô số mở sẵn; quyền quyết định nút. */
import GhiKhieuNai from '../khieunai/GhiKhieuNai'
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import toast from 'react-hot-toast'
import { IconAdjustmentsHorizontal, IconDownload, IconFilter, IconNote, IconPlus, IconSettings } from '@tabler/icons-react'
import { getDayNote, getUiPrefs, saveUiPrefs } from '../../api/letan'
import { ganSale, getLich, khachDen, sangDieuTri, suaLich } from '../../api/lich'
import TimeFilter from '../../components/common/TimeFilter'
import useTimeRange from '../../components/common/useTimeRange'
import { Body, Btn, Check, DataTable, Failed, HeadActions, Kanban, Kpis, Loading, Menu, Popup, SavedViews, Search, Seg, showErr, useUrlState, xepCot } from '../../components/khung'
import useAuthStore from '../../store/authStore'
import { useCan, useCatalog, useScope, useVisitTypes } from '../../store/configStore'
import { isDay } from '../../utils/timeRange'
import { toExcel } from '../../utils/toExcel'
import DayNoteModal from '../letan/modals/DayNoteModal'
import { COT, Kho, LUI, TT, baoTrung, buocToi, cotCua, dongHo, ganNguoi, gio, ketThuc, maTT, ngay, tenNguoi, useNguonLuc, vnd } from './chung'
import { THU_TU, cacCot } from './cot'
import FormLich from './FormLich'
import HoanThanh from '../kham/HoanThanh'
import { KetThuc, LuiLai, XepPhong } from './Hop'
import LuoiLich, { khoang } from './LuoiLich'
import PhongNhanSu from './PhongNhanSu'
import The from './The'
import './lich.css'

const SAP = [['gio', 'Giờ hẹn'], ['khach', 'Tên khách'], ['tt', 'Trạng thái'], ['moi', 'Cập nhật gần nhất']]
const SO = {
  gio: (a, b) => a.scheduled_at.localeCompare(b.scheduled_at), khach: (a, b) => a.customer_name.split(' ').at(-1).localeCompare(b.customer_name.split(' ').at(-1), 'vi'),
  tt: (a, b) => Object.keys(TT).indexOf(maTT(a)) - Object.keys(TT).indexOf(maTT(b)), moi: (a, b) => (b.status_changed_at || b.created_at).localeCompare(a.status_changed_at || a.created_at),
}
const LOC = { ttl: 'Trạng thái', nguon: 'Nguồn', nhom: 'Nhóm khách', data: 'Loại data', nv: 'BS / KTV', sale: 'Sale', dv: 'Dịch vụ', mc: 'Khách mới, cũ' }
const BP = { tele: 'leads.call', sale: 'sale.call', cskh: 'care.call' }          // màn của bộ phận gọi khách: mở sẵn khách của mình
const BASE = { xem: '', kieu: 'ngay', q: '', lt: '', toi: '', o: '', ttl: '', nguon: '', nhom: '', data: '', nv: '', sale: '', dv: '', mc: '', sx: 'gio', nguoc: '', xep: '' }
const plain = s => (s || '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/đ/gi, 'd').toLowerCase()
const nho = bp => { try { const v = localStorage.getItem(bp === 'ltan' ? 'letan_homnay_view' : `lich_${bp}`); return { danhsach: 'ds', kanban: 'bang', lich: 'lich', ds: 'ds', bang: 'bang' }[v] } catch { return null } }

export default function LichHen({ bp = 'ltan', man = 'lich' }) {
  const rieng = useScope(BP[bp] ?? 'leads.call') === 'mine' && !!BP[bp]
  const kho = useNguonLuc(), can = useCan(), v = useVisitTypes(), rules = useCatalog('wait_rule'), me = useAuthStore(s => s.user?.id), nav = useNavigate(), mine = useScope('appointments.read') === 'mine'
  const [f0, set, datLai] = useUrlState(BASE), f = { ...f0, xem: f0.xem || nho(bp) || (bp === 'mkt' || BP[bp] ? 'ds' : 'bang') }
  const [cu] = useState(() => new URLSearchParams(window.location.search).get('date'))           // địa chỉ cũ ?date=
  const t = useTimeRange(bp === 'mkt' ? 'lichmkt' : BP[bp] ? `lich${bp}` : 'lichhen', { def: bp === 'mkt' ? 'mo' : BP[bp] ? 'wk' : 'today', initial: isDay(cu) ? `${cu}_${cu}` : undefined }), many = t.all || t.a !== t.b
  const [data, setData] = useState(null), [failed, setFailed] = useState(false), [now, setNow] = useState(Date.now()), [stamp, setStamp] = useState(0)
  const [hop, setHop] = useState(null), [loc, setLoc] = useState(false), [open, setOpen] = useState([])
  const treat = v.isTreat, rows = data?.results ?? []

  // ---- tuỳ chọn hiển thị, theo tài khoản
  const key = bp === 'ltan' ? 'letan_board' : `lich_${bp}`
  const [pre, setPre] = useState({ cols: { chuaChot: true, huy: false, khongDen: false }, refresh_sec: 10, full: false, group: false, an: null, thuTu: null })
  useEffect(() => { let on = true; getUiPrefs().then(r => { const b = (r.data ?? r)?.[key]; if (on && b) setPre(p => ({ ...p, ...b, cols: { ...p.cols, ...b.cols } })) }).catch(() => {}); return () => { on = false } }, [key])
  const nhoPre = x => { setPre(p => ({ ...p, ...x })); saveUiPrefs({ [key]: x }).catch(() => {}) }
  const truoc = useRef(null)        // khoảng ngày trước khi mở Lịch, để rời Lịch thì trả lại
  const doiXem = xem => { if (xem === 'lich' && f.xem !== 'lich') truoc.current = t.range; else if (xem !== 'lich' && f.xem === 'lich') t.setRange(truoc.current ?? [t.now, t.now]); set({ xem }); try { localStorage.setItem(bp === 'ltan' ? 'letan_homnay_view' : `lich_${bp}`, { ds: 'danhsach', bang: 'kanban', lich: 'lich' }[xem]) } catch { /* trình duyệt chặn lưu thì thôi */ } }

  // ---- tải: màn Phòng luôn xem hôm nay
  const turn = useRef(0), phong = man === 'phong', params = phong ? { date: t.now } : t.all ? { from: '2000-01-01' } : many ? t.params : { date: t.a }, pkey = JSON.stringify(params)
  const load = useCallback(() => { const n = ++turn.current; return getLich(JSON.parse(pkey)).then(r => { if (n === turn.current) { setData(r.data); setFailed(false) } }).catch(() => n === turn.current && setFailed(true)) }, [pkey])
  useEffect(() => { setData(null); load() }, [load])
  const song = (phong || t.has(t.now)) && rows.length <= 200, sec = phong ? 30 : pre.refresh_sec
  useEffect(() => { if (!song || !sec) return; const h = setInterval(() => !document.hidden && load(), sec * 1000); return () => clearInterval(h) }, [load, song, sec])
  useEffect(() => { const h = setInterval(() => setNow(Date.now()), 30000); return () => clearInterval(h) }, [])

  // ---- lịch lưới: khoảng thời gian đi theo kiểu lịch
  const [a0, b0] = t.range, neo = a0 && a0 <= t.now && b0 >= t.now ? t.now : a0 || t.now, muon = khoang(f.kieu, neo).join()
  useEffect(() => { if (!phong && f.xem === 'lich' && t.range.join() !== muon) t.setRange(muon.split(',')) }, [f.xem, f.kieu, muon, phong])  
  const [ghi, setGhi] = useState(false)            // ngày đang xem đã có ghi chú chưa
  useEffect(() => { if (phong || bp === 'mkt') return; let on = true; getDayNote(neo).then(r => on && setGhi(!!(r.data?.thong_bao))).catch(() => {}); return () => { on = false } }, [neo, stamp, phong, bp])
  const doiKieu = kieu => { set({ kieu }); t.setRange(khoang(kieu, neo)) }
  const doiNgay = (d, kieu) => { const k = kieu ?? f.kieu; if (kieu) set({ kieu }); t.setRange(khoang(k, d)) }

  // ---- lọc
  const gt = { ttl: a => [maTT(a)], nguon: a => [a.customer_detail?.source_display], nhom: a => [a.customer_detail?.customer_group], data: a => [a.customer_detail?.data_type_display], nv: a => [a.doctor, a.bs_dieu_tri, a.ktv].map(String), sale: a => [String(a.sale ?? ''), String(a.customer_detail?.sale ?? '')], dv: a => a.service_names, mc: a => [a.is_new ? 'moi' : 'cu'] }
  const uniq = k => [...new Set(rows.flatMap(gt[k]).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'vi')).map(x => [x, x])
  const luaChon = { ttl: () => Object.entries(TT).map(([k, x]) => [k, x[0]]), nv: () => [...kho.bs, ...kho.ktv].map(u => [String(u.id), tenNguoi(u)]), sale: () => kho.sale.map(u => [String(u.id), tenNguoi(u)]), mc: () => [['moi', 'Khách mới'], ['cu', 'Khách cũ']] }
  const cuaKhach = a => a.customer_detail?.[bp] === me || ganNguoi(a, me)
  const cuaToi = BP[bp] ? (rieng && f.toi !== 'het' ? rows.filter(cuaKhach) : rows) : f.toi && !mine ? rows.filter(a => ganNguoi(a, me)) : rows
  const tre = a => a.status !== 'consulting' && a.status !== 'in_progress' && !!dongHo(a, now, rules)?.tre
  const O = bp === 'bs' ? { '': ['Lịch hẹn', a => a.status !== 'cancelled'], cho: ['Đang chờ vào', a => ['confirmed', 'waiting_consult', 'waiting_treat'].includes(a.status), 'wa'], lam: ['Đang làm', a => ['consulting', 'in_progress'].includes(a.status), 'bl'], xong: ['Hoàn thành', a => a.status === 'done', 'ok'], tua: ['Tua chờ xác nhận', a => Object.values(a.tua_status || {}).includes('cho_xac_nhan'), 'wa'] }
    : { '': ['Lịch hẹn', a => a.status !== 'cancelled'], den: ['Đã đến', a => !['pending', 'cancelled'].includes(a.status)], dt: ['Đang điều trị', a => a.status === 'in_progress', 'bl'], xong: ['Hoàn thành', a => a.status === 'done', 'ok'], tre: ['Đang trễ', tre, 'rd'], huy: ['Huỷ, không đến', a => a.status === 'cancelled'] }
  const NHAN = { kn: ['Khiếu nại', a => a.visit_type === 'khieu_nai' && a.status !== 'cancelled', 'rd'], ktru: ['Không trừ buổi', a => a.status === 'done' && treat(a.visit_type) && !a.treatment_course_ids?.length, 'wa'], ...(bp !== 'bs' && { tua: ['Tua chờ', a => Object.values(a.tua_status || {}).includes('cho_xac_nhan'), 'wa'] }), tuatc: ['Tua từ chối', a => Object.values(a.tua_status || {}).includes('tu_choi'), 'rd'] }
  const dangLoc = Object.keys(LOC).filter(k => f[k]).length, q = plain(f.q.trim()), so = f.q.replace(/\s/g, '')
  const shown = useMemo(() => cuaToi.filter(a => (!f.lt || a.visit_type === f.lt) && (!f.o || (O[f.o] ?? NHAN[f.o])?.[1](a)) && Object.keys(LOC).every(k => !f[k] || gt[k](a).includes(f[k])) && (!q || plain(a.customer_name).includes(q) || a.customer_phone?.includes(so) || plain(a.code).includes(q))).sort((a, b) => SO[f.sx](a, b) * (f.nguoc ? -1 : 1) || a.scheduled_at.localeCompare(b.scheduled_at)), [data, JSON.stringify(f), me, now, kho.ready])  
  const stt = useMemo(() => { const n = {}, m = {}; [...rows].filter(a => maTT(a) !== 'cancelled').sort((a, b) => a.id - b.id).forEach(a => { const d = ngay(a.scheduled_at); m[a.id] = n[d] = (n[d] || 0) + 1 }); return m }, [data])  

  // ---- thao tác
  const thay = useCallback(a => { setData(d => d && { ...d, results: d.results.some(x => x.id === a.id) ? d.results.map(x => (x.id === a.id ? { ...x, ...a } : x)) : d.results }); setStamp(n => n + 1); load() }, [load])
  const goi = async (fn, ok) => { try { const r = await fn(); thay(r.data); const w = baoTrung(r); w ? toast(w, { duration: 6000 }) : ok && toast.success(ok) } catch (e) { showErr(e) } }
  const kham = a => nav(`/kham/${a.id}`), moHop = (type, a, x) => setHop({ type, a, ...x })
  const buoc = (a, k) => ({ den: () => goi(() => khachDen(a.id), `${a.customer_name} vào hàng chờ`), chodt: () => goi(() => sangDieuTri(a.id), `${a.customer_name}: chờ điều trị`), tv: () => moHop('xep', a, { sang: 'consulting' }), dt: () => moHop('xep', a, { sang: 'in_progress' }), ve: () => moHop('ve', a) })[k]()
  const nut = (a, p) => { const b = buocToi(a, treat); return b && a.can_edit && can('appointments.reception') && can(b[2]) && (a.status !== 'pending' || ngay(a.scheduled_at) <= t.now) ? <Btn s p={p && a.status !== 'pending' && b[1] !== 'chodt'} onClick={e => { e.stopPropagation(); buoc(a, b[1]) }}>{b[0]}</Btn> : null }
  const tiep = a => setHop({ type: 'form', khach: { id: a.customer, name: a.customer_name, phone: a.customer_phone }, moi: { visit_type: a.status === 'chua_chot' ? 'tu_van' : a.visit_type, services: a.services, courses: a.treatment_course_ids } })
  const menu = a => {
    const sua = a.can_edit && can('appointments.update'), het = ketThuc(a), b = buocToi(a, treat), ket = sua && !het && (bp !== 'bs' || can('appointments.reception')), chay = ['consulting', 'in_progress'].includes(a.status)
    const copy = () => navigator.clipboard?.writeText(a.customer_phone).then(() => toast.success('Đã chép số điện thoại'), () => toast.error('Trình duyệt không cho chép'))
    return [['Mở buổi khám', () => kham(a)], ['Hồ sơ khách', () => nav(`/customers/${a.customer}?from=${{ bs: 'bskt', mkt: 'marketing', ltan: 'letan' }[bp] ?? bp}`)], a.customer_phone && bp !== 'bs' && ['Chép số điện thoại', copy],
      sua && a.status !== 'chua_chot' && a.status !== 'cancelled' && a.status !== 'done' && ['Sửa lịch', () => moHop('form', a)], sua && !het && ['Xếp phòng, người', () => moHop('xep', a)],
      sua && b && can(b[2]) && [b[0], () => buoc(a, b[1])], sua && !chay && !het && b?.[1] !== 'dt' && a.status !== 'pending' && ['Vào điều trị luôn', () => buoc(a, 'dt')], sua && a.status === 'consulting' && b?.[1] !== 've' && can('appointments.checkout') && ['Hoàn thành', () => buoc(a, 've')],
      sua && (a.status === 'done' ? can('appointments.reopen') : LUI(a)) && [het ? 'Mở lại' : 'Lùi lại', () => moHop('lui', a)],
      ket && a.status !== 'pending' && ['Chưa chốt', () => moHop('ket', a, { sang: 'chua_chot' })], ket && ['Khách huỷ', () => moHop('ket', a, { sang: 'cancelled' })], ket && a.status === 'pending' && ['Không đến', () => moHop('ket', a, { sang: 'khong_den' })],
      het && can('appointments.create') && ['Đặt lịch tiếp', () => tiep(a)], can('complaints.create') && ['Ghi khiếu nại', () => moHop('kn', a)]]
  }
  const tac = a => <Menu label={`Thao tác ${a.code} ${a.customer_name}`} items={menu(a)} />
  const sua = async (a, x) => { if ('sale' in x && x.sale && can('assign.sale')) { const r = await ganSale(a.id, x.sale); toast.success('Đã gán Sale'); return thay(r.data) } const r = await suaLich(a.id, x); thay(r.data); const w = baoTrung(r); w ? toast(w, { duration: 6000 }) : toast.success('Đã lưu') }
  const doiTT = (a, x) => {
    const cu2 = maTT(a); if (x === cu2) return
    if (['cancelled', 'khong_den', 'chua_chot'].includes(x)) return a.status === 'done' ? toast.error('Khách đã về. Mở lại lượt này trước.') : moHop('ket', a, { sang: x })
    if (x === 'done') return ['consulting', 'in_progress'].includes(a.status) ? buoc(a, 've') : toast.error('Khách chưa vào tư vấn hay điều trị nên chưa hoàn thành được.')
    if (['consulting', 'in_progress'].includes(x) && !['done', 'in_progress'].includes(a.status)) return moHop('xep', a, { sang: x })
    if (a.status === 'done') return moHop('lui', a)
    return goi(() => suaLich(a.id, { status: x }), `${a.customer_name}: ${TT[x][0].toLowerCase()}`)
  }
  const tha = (a, den) => {
    if (['chua_chot', 'cancelled', 'khong_den'].includes(den)) return ketThuc(a) ? toast('Lượt này đã kết thúc. Mở lại trước rồi đổi.') : moHop('ket', a, { sang: den })
    const thu = { dat: 0, tv: 1, dt: 2, xong: 3 }, tu = cotCua(a, treat)
    if (!(tu in thu) || thu[den] < thu[tu]) return moHop('lui', a)
    if (den === 'tv') return moHop('xep', a, { sang: 'consulting' })
    if (den === 'dt') return moHop('xep', a, { sang: 'in_progress' })
    return ['consulting', 'in_progress'].includes(a.status) ? buoc(a, 've') : toast('Khách chưa vào tư vấn hay điều trị nên chưa hoàn thành được.')
  }
  const dat = moi => setHop({ type: 'form', moi })

  // ---- danh sách
  const [mo, an] = THU_TU[bp], lam = cacCot({ khoa: bp === 'bs', kho, v, can, rules, now, nhieuNgay: many, moKham: kham, sua, doiTT })
  const columns = `${mo} ${an}`.split(' ').map(lam).filter(Boolean), hidden = pre.an ?? an.split(' ')
  const excel = async () => {
    const { renderToStaticMarkup } = await import('react-dom/server')
    const chu = x => { const d = new DOMParser().parseFromString(renderToStaticMarkup(<>{x}</>), 'text/html').body.textContent.replace(/\s+/g, ' ').trim(); return d === '—' ? '' : d }
    const raw = { kh: a => a.customer_name, g: a => `${gio(a.scheduled_at)} ${ngay(a.scheduled_at).split('-').reverse().join('/')}`, tt: a => TT[maTT(a)][0], hn: a => a.treatment_course_names.join(', '), may: a => a.machine_names.join(', '), no: a => +(a.customer_detail?.total_debt || 0) }
    const cs = xepCot(columns, pre.thuTu).filter(c => !hidden.includes(c.key))
    toExcel(`lich-hen-${t.all ? 'tat-ca' : many ? `${t.a}_${t.b}` : t.a}`, ['Mã lịch', ...(bp === 'bs' ? [] : ['Số điện thoại']), ...cs.map(c => c.label)], shown.map(a => [a.code, ...(bp === 'bs' ? [] : [a.customer_phone]), ...cs.map(c => (raw[c.key] ? raw[c.key](a) : chu(c.render(a))))]))
  }

  const dong = () => setHop(null), xong = a => { thay(a); setHop(null) }
  const boXem = Object.fromEntries(Object.entries(f0).filter(([k]) => !['q'].includes(k)))
  if (phong) return <Kho.Provider value={kho}><Body>{!data || !kho.ready ? (failed ? <Failed onRetry={load} /> : <Loading />) : <PhongNhanSu rows={rows} now={now} moKham={kham} toi={a => nut(a)} />}</Body>{hop?.type === 'xep' && <XepPhong a={hop.a} sang={hop.sang} rows={rows} onClose={dong} onDone={xong} />}{hop?.type === 've' && <HoanThanh a={hop.a} onClose={dong} onDone={thay} />}</Kho.Provider>
  return <Kho.Provider value={kho}><Body>
    <HeadActions>
      {can('settings.update') && bp !== 'mkt' && !BP[bp] && <Btn title="Mở đúng trang trong Cài đặt" onClick={() => nav('/cai-dat?trang=quy-dinh-lich')}><IconSettings size={16} />Cài đặt</Btn>}
      {bp !== 'mkt' && !BP[bp] && <Btn onClick={() => moHop('note')}><IconNote size={16} />Ghi chú ngày{ghi && <i className="lh-cham" title="Đã có ghi chú" />}</Btn>}
      {can('appointments.create') && bp !== 'mkt' && <Btn p onClick={() => setHop({ type: 'form' })}><IconPlus size={16} />{can('appointments.reception') ? 'Khách đến, đặt lịch' : 'Đặt lịch'}</Btn>}
    </HeadActions>
    <div className="kh-kpi lh-kpi">{Object.entries(O).map(([k, [l, fn, tone]]) => { const n = cuaToi.filter(fn).length; return <button type="button" key={k} aria-pressed={f.o === k} className={`${n ? tone || '' : ''}${f.o === k && k ? ' dc' : ''}`} onClick={() => { set({ o: f.o === k ? '' : k }); if (k === 'huy' && f.o !== k && !pre.cols.huy) nhoPre({ cols: { ...pre.cols, huy: true, khongDen: true } }) }}><span>{l}</span><b>{n}</b></button> })}{bp !== 'bs' && data?.collected != null && <div title="Tiền thu của mọi đơn trong khoảng này, trừ phiếu lệch"><span>Đã thu</span><b>{vnd(data.collected)}</b></div>}</div>
    <div className="kh-fx">
      <Seg label="Cách xem" value={f.xem} onChange={doiXem} options={[['ds', 'Danh sách'], ['bang', 'Bảng'], ['lich', 'Lịch']]} />
      {f.xem === 'lich' && <Seg label="Kiểu lịch" value={f.kieu} onChange={doiKieu} options={[['ngay', 'Ngày'], ['nv', 'Nhân viên'], ['tuan', 'Tuần'], ['thang', 'Tháng']]} />}
      <Search value={f.q} onChange={x => set({ q: x })} placeholder="Tìm tên, SĐT, mã lịch" />
      <select className="kh-in w0" aria-label="Loại lượt" value={f.lt} onChange={e => set({ lt: e.target.value })}><option value="">Mọi loại lượt</option>{v.options(f.lt).map(o => <option key={o.value} value={o.value}>{o.label}</option>)}</select>
      <TimeFilter t={t} future todayButton />
      {rieng && !mine && <Seg label="Lịch của ai" value={f.toi === 'het' ? 'het' : ''} onChange={toi => set({ toi })} options={[['', 'Khách của tôi'], ['het', 'Mọi khách']]} />}
      {!mine && bp !== 'mkt' && !BP[bp] && <Check checked={f.toi} onChange={x => set({ toi: x ? '1' : '' })}>Chỉ của tôi</Check>}
      <span className="kh-fx" style={{ flex: '1 1 auto' }}>{Object.entries(NHAN).map(([k, [l, fn, tone]]) => { const n = cuaToi.filter(fn).length; return (n > 0 || f.o === k) && <button type="button" key={k} className={`kh-tag ${tone}${f.o === k ? ' on' : ''}`} aria-pressed={f.o === k} onClick={() => set({ o: f.o === k ? '' : k })}>{l} {n}</button> })}
        <span className="kh-r kh-fx"><Btn aria-pressed={loc} onClick={() => setLoc(!loc)}><IconFilter size={15} />Bộ lọc{dangLoc > 0 && ` ${dangLoc}`}</Btn>
          {f.xem !== 'lich' && <Popup width={250} button={mo2 => <Btn onClick={mo2}><IconAdjustmentsHorizontal size={15} />Hiển thị</Btn>}>{() => <>
            {f.xem === 'bang' && <>{SAP.map(([k, l]) => <label key={k}><input type="radio" name="sx" checked={f.sx === k} onChange={() => set({ sx: k })} />{l}</label>)}<label><input type="checkbox" checked={!!f.nguoc} onChange={e => set({ nguoc: e.target.checked ? '1' : '' })} />Đảo chiều</label><hr /><label><input type="checkbox" checked={pre.full} onChange={e => nhoPre({ full: e.target.checked })} />Thẻ đầy đủ</label>{COT.filter(c => c.tuy).map(c => <label key={c.key}><input type="checkbox" checked={!!pre.cols[c.tuy]} onChange={e => nhoPre({ cols: { ...pre.cols, [c.tuy]: e.target.checked } })} />Cột {c.label}</label>)}</>}
            {f.xem === 'ds' && <label><input type="checkbox" checked={pre.group} onChange={e => nhoPre({ group: e.target.checked })} />Nhóm theo trạng thái</label>}<hr />
            <label>Tự làm mới<select className="kh-in w0" style={{ height: 28 }} aria-label="Tự động làm mới" value={pre.refresh_sec} onChange={e => nhoPre({ refresh_sec: +e.target.value })}>{[[0, 'Tắt'], [10, '10 giây'], [30, '30 giây'], [60, '60 giây']].map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label></>}</Popup>}
          <SavedViews name={`lich_${bp}`} state={boXem} onApply={datLai} /></span></span>
    </div>
    {loc && <div className="kh-card kh-bd"><div className="lh-loc">{Object.entries(LOC).map(([k, l]) => <label key={k} className="kh-f"><span>{l}</span><select className="kh-in" aria-label={l} value={f[k]} onChange={e => set({ [k]: e.target.value })}><option value="">Tất cả</option>{(luaChon[k] ?? (() => uniq(k)))().map(([x, y]) => <option key={x} value={x}>{y}</option>)}</select></label>)}</div>{dangLoc > 0 && <div style={{ marginTop: 10 }}><Btn s onClick={() => set(Object.fromEntries(Object.keys(LOC).map(k => [k, ''])))}>Xoá lọc</Btn></div>}</div>}
    {data && data.count > rows.length && <div className="kh-note wa">Khoảng này có {data.count.toLocaleString('vi-VN')} lịch, đang hiện {rows.length.toLocaleString('vi-VN')} lịch muộn nhất. Chọn khoảng ngắn hơn để xem đủ.</div>}
    {!data ? failed ? <Failed onRetry={load} /> : <Loading />
      : f.xem === 'ds' ? <DataTable pin perPage={50} columns={columns} rows={shown} hidden={hidden} onHidden={x => nhoPre({ an: x })} order={pre.thuTu} onOrder={x => nhoPre({ thuTu: x })} sort={f.xep} onSort={xep => set({ xep })} empty="Không có lịch nào khớp." actions={a => <span style={{ display: 'inline-flex', gap: 4, alignItems: 'center' }}>{nut(a)}{tac(a)}</span>}
        foot={<Btn s onClick={excel}><IconDownload size={15} />Xuất Excel</Btn>} group={pre.group ? { keys: COT.map(c => c.key), of: a => cotCua(a, treat), label: k => COT.find(c => c.key === k)?.label } : undefined} />
        : f.xem === 'lich' ? <LuoiLich kieu={f.kieu} d={neo} setD={doiNgay} rows={shown} now={now} moKham={kham} stamp={stamp} onNote={() => moHop('note')} dat={can('appointments.create') && bp !== 'mkt' ? moi => (new Date(`${moi.day}T${moi.time}`) < Date.now() ? toast('Giờ này đã qua.') : dat(moi)) : undefined} />
          : <Kanban columns={COT.filter(c => !c.tuy || pre.cols[c.tuy])} items={shown} colOf={a => cotCua(a, treat)} canDrag={a => a.can_edit && can('appointments.update') && a.status !== 'done'} onDrop={tha}
            card={(a, drag) => <The key={a.id} a={a} drag={drag} stt={stt[a.id]} now={now} khoa={bp === 'bs'} full={pre.full} open={open.includes(a.id)} onOpen={() => setOpen(o => (o.includes(a.id) ? o.filter(x => x !== a.id) : [...o, a.id]))} nhieuNgay={many} onClick={() => kham(a)} menu={tac(a)} main={nut(a, true)} />} />}
    {hop?.type === 'form' && kho.ready && <FormLich key={hop.a?.id ?? 'moi'} a={hop.a} khach={hop.khach} moi={hop.moi} onClose={dong} onDone={xong} onOpen={async id => { const x = rows.find(y => y.id === id) ?? await getLich({ from: t.now, to: '2099-12-31' }).then(r => r.data.results.find(y => y.id === id)).catch(() => null); x ? setHop({ type: 'form', a: x }) : toast.error('Không mở được lịch đó') }} />}
    {hop?.type === 'xep' && kho.ready && <XepPhong a={hop.a} sang={hop.sang} rows={rows} onClose={dong} onDone={xong} />}
    {hop?.type === 've' && <HoanThanh a={hop.a} onClose={() => setHop(h => (h?.type === 've' ? null : h))} onDone={thay} onForm={can('appointments.create') ? moi => setHop({ type: 'form', khach: { id: hop.a.customer, name: hop.a.customer_name, phone: hop.a.customer_phone }, moi }) : undefined} />}
    {hop?.type === 'ket' && <KetThuc a={hop.a} sang={hop.sang} onClose={() => setHop(h => (h?.type === 'ket' ? null : h))} onDone={thay} onNext={can('appointments.create') ? tiep : undefined} />}
    {hop?.type === 'lui' && <LuiLai a={hop.a} onClose={dong} onDone={xong} />}
    {hop?.type === 'kn' && <GhiKhieuNai san={{ khach: { id: hop.a.customer, name: hop.a.customer_name }, buoi: hop.a.id }} onClose={dong} onDone={() => load?.()} />}
    {hop?.type === 'note' && <DayNoteModal date={neo} onClose={dong} onSaved={() => setStamp(n => n + 1)} />}
  </Body></Kho.Provider>
}
