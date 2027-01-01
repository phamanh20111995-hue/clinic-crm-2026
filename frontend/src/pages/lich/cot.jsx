/* Các cột của danh sách lịch hẹn. Mỗi bộ phận có thứ tự và cột mở sẵn riêng, ai cũng tự bật tắt thêm được. */
import InlineCourseCell from '../../components/common/InlineCourseCell'
import MachineMultiSelect from '../../components/common/MachineMultiSelect'
import { Tag } from '../../components/khung'
import { DongHo, TT, TTTag, chonNguoi, chonPhong, dongHo, gio, ketThuc, lyDo, maTT, ngay, tenSale, vnd, xongLuc } from './chung'

export const THU_TU = {
  ltan: ['kh g tt loai dv hn ptv btv sale pdt bdt ktv may goi no nguon nhom tinh data qt tele cskh ads hd', 'ma yte nguoidat den bd ve lydo ghichu'],
  bs: ['kh g tt loai yte dv hn goi ptv pdt btv bdt ktv may ghichu', 'nhom ma sale den bd ve lydo'],
  tele: ['kh g tt loai qt nguon data tele sale nguoidat lydo tinh', 'dv ads nhom cskh ma ptv btv den ve ghichu hd'],
  sale: ['kh g tt loai dv qt sale btv ptv lydo no hd nguon nhom', 'goi hn tele cskh nguoidat tinh data ma den ve ghichu'],
  cskh: ['kh g tt loai dv hn goi bdt ktv cskh no lydo nguoidat', 'nhom sale tele nguon tinh ma den ve ghichu pdt'],
  mkt: ['kh g tt loai nguon ads qt nhom tinh data hd nguoidat lydo', 'dv sale tele cskh ma ghichu ptv btv'],
}
const TUA = { cho_xac_nhan: ['Tua chờ', 'wa xs'], da_xac_nhan: ['Tua xác nhận', 'ok xs'], tu_choi: ['Tua từ chối', 'rd xs'] }
const HD = { draft: ['Nháp', ''], pending_kt: ['Chờ duyệt', 'wa'], approved: ['Đã duyệt', 'ok'], rejected: ['Từ chối', 'rd'] }
const G = v => v || '—', Tua = ({ a, vai }) => { const t = TUA[a.tua_status?.[vai]]; return t ? <div><Tag plain tone={t[1]}>{t[0]}</Tag></div> : null }

export function cacCot({ khoa, kho, v, can, rules, now, nhieuNgay, moKham, sua, doiTT }) {
  const mo = a => a.can_edit && can('appointments.update') && !ketThuc(a), dt = a => mo(a) && ['waiting_treat', 'in_progress'].includes(a.status)
  const luu = (k, so = true) => (a, x) => sua(a, { [k]: x === '' ? null : so ? +x : x }), trong = o => [['', 'Bỏ trống'], ...o]
  const nguoi = (k, ten, l, ok, vai) => ({ render: a => <>{G(a[ten])}<Tua a={a} vai={vai} /></>, sort: a => a[ten], edit: { can: ok, value: a => a[k], type: a => trong(chonNguoi(kho[l], a[k], a[ten])), save: luu(k) } })
  const phong = (k, ten, treat, ok) => ({ render: a => (a[ten] ? <>{a[ten]}{a[k + '_floor'] && <div className="kh-mu kh-sm">{a[k + '_floor']}</div>}</> : '—'), sort: a => a[ten], edit: { can: ok, value: a => a[k], type: a => trong(chonPhong(kho.rooms, a.clinic, treat, a[k], a[ten])), save: luu(k) } })
  const d = k => ({ render: a => G(a.customer_detail?.[k]), sort: a => a.customer_detail?.[k] })
  const C = {
    kh: ['Khách hàng', { lock: true, render: a => <><button type="button" className="kh-lnk" onClick={() => moKham(a)}>{a.customer_name}</button> {a.is_new && <Tag plain tone="bl xs">Mới</Tag>} {a.is_walkin && <Tag plain tone="xs">Vãng lai</Tag>}{!khoa && <div className="kh-mu kh-sm">{a.customer_phone}</div>}</>, sort: a => a.customer_name.split(' ').at(-1), min: 150 }],
    g: ['Giờ hẹn', { render: a => <><span style={{ whiteSpace: 'nowrap' }}><b>{gio(a.scheduled_at)}</b> <span className="kh-mu">đến {xongLuc(a)}</span></span>{nhieuNgay && <div className="kh-mu kh-sm">{ngay(a.scheduled_at).split('-').reverse().join('/')}</div>}</>, sort: a => a.scheduled_at }],
    tt: ['Trạng thái', { render: a => { const c = dongHo(a, now, rules); return <><TTTag a={a} />{c && <div className="kh-sm" style={{ marginTop: 3 }}><DongHo c={c} /></div>}</> }, sort: a => Object.keys(TT).indexOf(maTT(a)),
      edit: { can: a => a.can_edit && can('appointments.update') && (a.status !== 'done' || can('appointments.reopen')), value: maTT, type: a => Object.entries(TT).filter(([k]) => (k !== 'done' || a.status === 'done' || can('appointments.checkout')) && (k !== 'confirmed' || a.status === 'confirmed')).map(([k, x]) => [k, x[0]]), save: async (a, x) => doiTT(a, x) } }],
    loai: ['Loại lượt', { render: a => { const t = v.of(a.visit_type); return <b style={{ color: t?.c }}>{t?.label ?? a.visit_type_display}</b> }, sort: a => a.visit_type, edit: { can: mo, value: a => a.visit_type, type: a => v.options(a.visit_type).map(o => [o.value, o.label]), save: luu('visit_type', false) } }],
    dv: ['Dịch vụ', { render: a => G(a.service_names.join(', ') || a.service_name), min: 130 }],
    hn: ['Điều trị hôm nay', { min: 130, render: a => (v.isTreat(a.visit_type) ? <InlineCourseCell customerId={a.customer} value={a.treatment_course_ids ?? []} labels={a.treatment_course_names} visitType={a.visit_type} disabled={!dt(a)} onSave={ids => sua(a, { treatment_course_ids: ids })} /> : '—') }],
    ptv: ['Phòng tư vấn', phong('room', 'room_name', false, mo)], btv: ['BS tư vấn', nguoi('doctor', 'doctor_name', 'bs', mo, 'BS_TU_VAN')],
    sale: ['Sale', { ...nguoi('sale', 'sale_name', 'sale', a => mo(a) && can('assign.sale') && a.visit_type === 'tu_van', 'SALE'), render: a => <>{G(tenSale(a))}<Tua a={a} vai="SALE" /></>, sort: tenSale }],
    pdt: ['Phòng điều trị', phong('treatment_room', 'treatment_room_name', true, dt)], bdt: ['BS điều trị', nguoi('bs_dieu_tri', 'bs_dieu_tri_name', 'bs', dt, 'BS_DIEU_TRI')], ktv: ['KTV điều trị', nguoi('ktv', 'ktv_name', 'ktv', dt, 'KTV')],
    may: ['Máy', { render: a => (dt(a) ? <MachineMultiSelect value={a.machines} names={a.machine_names} roomId={a.treatment_room} onChange={ids => sua(a, { machines: ids })} /> : G(a.machine_names.join(', '))) }],
    goi: ['Buổi còn lại', { num: true, render: a => a.customer_detail?.buoi_con_lai ?? '—', sort: a => a.customer_detail?.buoi_con_lai }],
    no: ['Công nợ', can('customers.view_debt') && { num: true, render: a => (+a.customer_detail?.total_debt > 0 ? <span className="kh-bad">{vnd(a.customer_detail.total_debt)}</span> : '—'), sort: a => +(a.customer_detail?.total_debt || 0) }],
    nguon: ['Nguồn', d('source_display')], nhom: ['Nhóm KH', d('customer_group')], tinh: ['Tỉnh/thành', d('province')], data: ['Loại data', d('data_type_display')], tele: ['Tele', d('tele_name')], cskh: ['CSKH', d('cskh_name')], ads: ['Ads', d('ads_name')],
    qt: ['DV quan tâm', { min: 130, render: a => G(a.customer_detail?.services_interest_names?.join(', ')) }],
    hd: ['Tình trạng HĐ', { render: a => { const h = HD[a.customer_detail?.hd_status]; return h ? <Tag tone={h[1]}>{h[0]}</Tag> : '—' } }],
    ma: ['Mã lịch', { render: a => a.code, sort: a => a.id }], yte: ['Cảnh báo y tế', { render: a => (a.alerts.length ? <Tag tone="rd">{a.alerts.join(', ')}</Tag> : '—') }],
    nguoidat: ['Người đặt', { render: a => G(a.booked_by_name), sort: a => a.booked_by_name }], den: ['Đến lúc', { render: a => G(gio(a.arrived_at)), sort: a => a.arrived_at }], bd: ['Bắt đầu', { render: a => G(gio(a.started_at)), sort: a => a.started_at }], ve: ['Về lúc', { render: a => G(gio(a.checked_out_at)), sort: a => a.checked_out_at }],
    lydo: ['Lý do', { min: 130, render: a => G(lyDo(a) || a.no_session_reason) }], ghichu: ['Ghi chú', { min: 160, render: a => <span style={{ whiteSpace: 'pre-wrap' }}>{G(a.notes)}</span>, edit: { can: mo, value: a => a.notes, type: 'text', save: (a, x) => sua(a, { notes: x }) } }],
  }
  return k => { const [label, o] = C[k]; return o && { key: k, label, ...o } }
}
