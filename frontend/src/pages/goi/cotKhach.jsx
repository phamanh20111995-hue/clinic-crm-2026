/* Các cột của bảng khách. Mỗi bộ phận có thứ tự và cột mở sẵn riêng; ai cũng tự bật tắt, đổi chỗ được. */
import InlineCourseCell from '../../components/common/InlineCourseCell'
import InlineDateTimeCell from '../../components/common/InlineDateTimeCell'
import InlineMultiSelectCell from '../../components/common/InlineMultiSelectCell'
import { Tag } from '../../components/khung'
import { catalogOptions } from '../../store/configStore'
import { fmtPhone } from '../../utils/format'
import { LOAI, lucGi } from './GhiGoi'

export const TINH = ['Hà Nội','TP. Hồ Chí Minh','Hải Phòng','Đà Nẵng','Cần Thơ','Huế','Tuyên Quang','Lào Cai','Thái Nguyên','Phú Thọ','Bắc Ninh','Hưng Yên','Ninh Bình','Quảng Trị','Quảng Ngãi','Gia Lai','Khánh Hòa','Lâm Đồng','Đắk Lắk','Đồng Nai','Tây Ninh','Vĩnh Long','Đồng Tháp','Cà Mau','An Giang','Cao Bằng','Điện Biên','Hà Tĩnh','Lai Châu','Lạng Sơn','Nghệ An','Quảng Ninh','Thanh Hóa','Sơn La']
export const CS = { dang_theo: ['Đang theo liệu trình', 'bl'], khieu_nai: ['Khiếu nại', 'rd'], tam_dung: ['Tạm dừng', 'wa'], hen_quay_lai: ['Hẹn quay lại', 'vi'], ngung: ['Ngừng liệu trình', ''], hoan_thanh: ['Hoàn thành', 'ok'] }
export const BUOC = { cho: ['Sắp tư vấn', 'bl'], cc: ['Chưa chốt', 'wa'], don: ['Có đơn chưa duyệt', 'vi'], mua: ['Đã mua', 'ok'] }
export const CAN = { complaint: ['Xử lý khiếu nại gấp', 'rd'], react: ['Hỏi phản ứng sau khi làm', 'rd'], missed: ['Lỡ hẹn, gọi lại', 'rd'], care: ['Hỏi thăm sau buổi', 'bl'], review: ['Đánh giá, mời mua tiếp', 'vi'], book: ['Nhắc đặt lịch', 'wa'], callback: ['Gọi theo hẹn', 'vi'], winback: ['Mời quay lại làm tiếp', 'wa'], risk: ['Nguy cơ rơi', 'rd'], expire: ['Gói sắp hết hạn', 'rd'], low: ['Sắp hết gói', 'wa'], wait: ['Chờ đến hẹn', 'vi'], ok: ['Ổn', 'ok'], muted: ['Không nhắc', ''] }
export const maCan = x => (x?.label === 'Hoi phan ung sau khi lam' ? 'react' : x?.kind)
export const GIOI = { M: 'Nam', F: 'Nữ' }
const HD = { draft: ['Nháp', ''], pending_kt: ['Chờ duyệt', 'wa'], approved: ['Đã duyệt', 'ok'], rejected: ['Từ chối', 'rd'], cancelled: ['Đã huỷ', ''] }
const dmy = v => (v ? String(v).slice(0, 10).split('-').reverse().join('/') : '—'), G = v => v || '—', vnd = n => (n == null ? '—' : `${Number(n).toLocaleString('vi-VN')}đ`)

/** Mở sẵn | ẩn sẵn. */
export const THU_TU = {
  tele: ['full_name status data_type hen_goi call_count services_interest_names source program_name appointment_date appointment_time tele_name customer_group province created_at round1_value round1_paid round1_debt', 'gender sale_name cskh_name ads_name last_bs_name last_ktv_name hd_status unsold_reason created_by_name'],
  truc: ['full_name status data_type services_interest_names source program_name appointment_date appointment_time tele_name ads_name customer_group province gender created_at', 'hen_goi call_count sale_name cskh_name last_bs_name last_ktv_name created_by_name'],
  sale: ['full_name step services_interest_names hen_goi unsold_reason appointment_date appointment_time hd_status total_value total_paid total_debt upsale_value sale_name customer_group source', 'program_name province gender data_type status call_count tele_name cskh_name ads_name last_bs_name last_ktv_name created_at round1_value round1_paid round1_debt created_by_name'],
  cskh: ['full_name can_lien_he care_status buoi_con_lai last_treat_date last_care_date appointment_date appointment_time next_course hen_goi services_bought_names total_debt sale_name cskh_name last_bs_name customer_group', 'source program_name province gender services_interest_names last_ktv_name hd_status created_at total_value total_paid upsale_value'],
  kh: ['full_name customer_group care_status buoi_con_lai last_treat_date can_lien_he appointment_date appointment_time total_value total_paid total_debt upsale_value hd_status sale_name cskh_name tele_name', 'source program_name province gender services_interest_names services_bought_names last_care_date last_bs_name last_ktv_name ads_name data_type status round1_value round1_paid round1_debt created_at created_by_name'],
}
export const TIEN = ['round1_value', 'round1_paid', 'round1_debt', 'total_value', 'total_paid', 'total_debt', 'upsale_value']
const QUYEN = { round1_value: 'customers.view_round1', round1_paid: 'customers.view_round1', round1_debt: 'customers.view_round1', total_value: 'customers.view_money', total_paid: 'customers.view_money', upsale_value: 'customers.view_money', total_debt: 'customers.view_debt' }

/** sua(khách, {ô: giá trị}), hen(khách, {date, time}), goiToi(khách, id lịch, [gói]). nguoi: {tele: [[id, tên]]...} */
export function cacCot({ bp, can, dm, v, nguoi, dichVu, mo, sua, hen, goiToi }) {
  const data = ['tele', 'truc'].includes(bp) && can('customers.update'), cs = bp === 'cskh' && can('customers.update')
  const chon = (k, o, ok = data, so) => ({ can: () => ok, value: c => c[k] ?? '', type: c => (typeof o === 'function' ? o(c) : o), save: (c, x) => sua(c, { [k]: x === '' ? (so ? null : '') : so ? +x : x }) })
  const giao = (k, l) => [l, { render: c => G(c[`${k}_name`]), edit: chon(k, c => { const o = nguoi[k] ?? []; return [['', 'Chưa giao'], ...o, ...(c[k] && !o.some(x => +x[0] === c[k]) ? [[String(c[k]), c[`${k}_name`] || 'Đã nghỉ']] : [])] }, can(`assign.${k}`), true) }]
  const tien = (l, tone) => k => [l, { num: true, render: c => <span className={tone === 'rd' && c[k] > 0 ? 'kh-bad' : tone === 'ok' ? 'kh-good' : undefined}>{vnd(c[k])}</span>, raw: c => c[k] ?? '' }]
  const lich = (k, l) => [l, { raw: c => (k === 'date' ? dmy(c.next_appt?.date) : c.next_appt?.time) || '', render: c => {
    const a = c.next_appt, d = a?.date || c.appointment_date || '', cu = a?.is_past
    return data || cs ? <InlineDateTimeCell date={d} time={a?.time || ''} displayDate={k === 'date' && d ? dmy(d) : ''} hideTime={k === 'date'} accent="#6d28d9" onSave={x => hen(c, x)} /> : <span className={cu ? 'kh-mu' : ''}>{k === 'date' ? dmy(d) : G(a?.time)}</span> } }]
  const C = {
    full_name: ['Khách hàng', { lock: true, sort: c => c.full_name, raw: c => c.full_name, render: c => <><button type="button" className="kh-lnk" style={{ whiteSpace: 'nowrap' }} onClick={() => mo(c)}>{c.full_name}</button>{can('col.phone') && <div className="kh-mu kh-sm" style={{ whiteSpace: 'nowrap' }}>{fmtPhone(c.phone)}</div>}</> }],
    status: ['Trạng thái', { sort: c => c.status, render: c => <Tag color={dm.lead_status.find(x => x.code === c.status)?.color || '#6b7280'}>{c.status_display}</Tag>, edit: chon('status', c => catalogOptions(dm.lead_status, c.status).map(o => [o.value, o.label])) }],
    data_type: ['Loại data', { sort: c => c.data_type, render: c => <Tag plain tone={LOAI[c.data_type]?.[1]}>{LOAI[c.data_type]?.[0] ?? '—'}</Tag>, edit: chon('data_type', Object.entries(LOAI).map(([k, x]) => [k, x[0]])) }],
    hen_goi: ['Hẹn gọi lại', { render: c => { const h = c.hen_goi?.[bp === 'truc' || bp === 'kh' ? 'tele' : bp]; return h ? <span title={h.note} style={{ whiteSpace: 'nowrap' }}>{lucGi(h.at)}{new Date(h.at) <= new Date() && <> <Tag plain tone="rd xs">Tới giờ</Tag></>}</span> : '—' } }],
    call_count: ['Tele đã gọi', { sort: c => c.call_count, render: c => (c.call_count ? `${c.call_count} lần` : '—') }],
    step: ['Bước bán hàng', { sort: c => c.step, render: c => (BUOC[c.step] ? <Tag plain tone={BUOC[c.step][1]}>{BUOC[c.step][0]}</Tag> : '—') }],
    unsold_reason: ['Lý do chưa chốt', { min: 150, render: c => G(c.unsold_reason) }],
    services_interest_names: ['Quan tâm', { min: 120, raw: c => c.services_interest_names?.join(', '), render: c => { const t = G(c.services_interest_names?.join(', ')); return data ? <InlineMultiSelectCell accent="#6d28d9" value={c.services_interest || []} displayValue={t} options={dichVu.map(s => ({ value: s.id, label: s.name }))} onSave={x => sua(c, { services_interest: x })} /> : t } }],
    services_bought_names: ['Đã mua', { min: 120, render: c => G(c.services_bought_names?.join(', ')) }],
    source: ['Nguồn', { sort: c => c.source, render: c => G(c.source_display ?? c.source), edit: chon('source', c => catalogOptions(dm.source, c.source).map(o => [o.value, o.label])) }],
    program_name: ['Chương trình', { min: 120, render: c => G(c.program_name) }],
    customer_group: ['Nhóm khách', { sort: c => c.customer_group, render: c => (c.customer_group ? <Tag color={dm.group.find(x => x.name === c.customer_group)?.color || '#6b7280'}>{c.customer_group}</Tag> : '—'), edit: chon('customer_group', c => [['', 'Chưa chọn'], ...catalogOptions(dm.group, c.customer_group || '', 'name').map(o => [o.value, o.label])]) }],
    province: ['Tỉnh, thành', { sort: c => c.province, render: c => G(c.province), edit: chon('province', [['', 'Chưa chọn'], ...TINH.map(x => [x, x])]) }],
    gender: ['Giới tính', { render: c => GIOI[c.gender] ?? '—', edit: chon('gender', [['', 'Chưa chọn'], ...Object.entries(GIOI)]) }],
    care_status: ['Tình trạng', { sort: c => c.care_status, render: c => <Tag plain tone={CS[c.care_status]?.[1]}>{CS[c.care_status]?.[0] ?? '—'}</Tag>, edit: chon('care_status', Object.entries(CS).filter(([k]) => k !== 'khieu_nai').map(([k, x]) => [k, x[0]]), cs) }],
    can_lien_he: ['Cần liên hệ', { render: c => { const x = CAN[maCan(c.can_lien_he)]; return x ? <Tag plain tone={x[1]}>{x[0]}</Tag> : '—' } }],
    buoi_con_lai: ['Buổi còn lại', { num: true, render: c => (c.so_buoi_total ? `${c.buoi_con_lai}/${c.so_buoi_total}` : '—') }],
    last_treat_date: ['Điều trị gần nhất', { render: c => dmy(c.last_treat_date) }], last_care_date: ['Chăm sóc gần nhất', { render: c => dmy(c.last_care_date) }],
    appointment_date: lich('date', 'Ngày hẹn'), appointment_time: lich('time', 'Giờ hẹn'),
    next_course: ['Dịch vụ buổi tới', { min: 130, raw: c => c.next_appt?.treatment_course_names?.join(', '), render: c => { const a = c.next_appt; return a?.id && !a.is_past && v.isTreat(a.visit_type) ? <InlineCourseCell customerId={c.id} value={a.treatment_course_ids ?? []} labels={a.treatment_course_names ?? []} visitType={a.visit_type} accent="#6d28d9" disabled={!cs} onSave={x => goiToi(c, a.id, x)} /> : <span className="kh-mu">chưa có lịch</span> } }],
    tele_name: giao('tele', 'Tele'), sale_name: giao('sale', 'Sale'), cskh_name: giao('cskh', 'CSKH'), ads_name: giao('ads', 'Ads'),
    last_bs_name: ['Bác sĩ gần nhất', { render: c => G(c.last_bs_name) }], last_ktv_name: ['KTV gần nhất', { render: c => G(c.last_ktv_name) }],
    hd_status: ['Tình trạng đơn', { render: c => { const h = c.hd_status, x = HD[h?.latest]; return x ? <Tag plain tone={x[1]}>{x[0]}{h.pending_count > 1 ? `, ${h.pending_count} chờ` : ''}</Tag> : '—' } }],
    round1_value: tien('Đơn vòng 1')('round1_value'), round1_paid: tien('Đã thu vòng 1', 'ok')('round1_paid'), round1_debt: tien('Còn nợ vòng 1', 'rd')('round1_debt'),
    total_value: tien('Tổng đơn')('total_value'), total_paid: tien('Đã thu', 'ok')('total_paid'), total_debt: tien('Còn nợ', 'rd')('total_debt'), upsale_value: tien('Mua thêm')('upsale_value'),
    created_at: ['Ngày để số', { sort: c => c.created_at, render: c => <span style={{ whiteSpace: 'nowrap' }}>{lucGi(c.created_at)}</span>, raw: c => new Date(c.created_at).toLocaleString('vi-VN') }], created_by_name: ['Người tạo', { render: c => G(c.created_by_name) }],
  }
  return k => { const [label, o] = C[k]; return k === 'full_name' || can(QUYEN[k] ?? `col.${k}`) ? { key: k, label, ...o } : null }
}
