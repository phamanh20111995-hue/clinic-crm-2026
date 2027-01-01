/* Thẻ lịch hẹn trên bảng. Cùng một khung, mỗi bộ phận thấy thông tin mình cần. */
import { Tag } from '../../components/khung'
import { useCatalog, useVisitTypes } from '../../store/configStore'
import { LuuY } from '../khieunai/chung'
import { DongHo, TT, dongHo, gio, ketThuc, lyDo, maTT, ngayGio, noiLam, xongLuc } from './chung'

function Chang({ a, treat }) {
  const lv = { confirmed: 1, waiting_consult: 1, consulting: 1, waiting_treat: 2, in_progress: 2, done: 3 }[a.status] ?? 0
  const tv = [a.room_name, a.doctor_name, a.sale_name].filter(Boolean), dt = [a.treatment_room_name, a.bs_dieu_tri_name, a.ktv_name, ...a.machine_names].filter(Boolean)
  const l = [(tv.length > 0 || (lv === 1 && !treat)) && ['Tư vấn', tv, lv > 1], treat && lv > 1 && ['Điều trị', dt, lv > 2]].filter(Boolean)
  return l.length > 0 && <ol className="lh-ch">{l.map(([n, o, x]) => <li key={n} className={x ? 'x' : ''}><b>{n}</b> {o.join(', ') || <span className="kh-mu">chưa xếp</span>}</li>)}</ol>
}

/** khoa: người điều trị (không số điện thoại, không nợ, có ghi chú lần trước). */
export default function The({ a, stt, now, khoa, full, open, onOpen, nhieuNgay, menu, main, onClick, drag }) {
  const rules = useCatalog('wait_rule'), groups = useCatalog('group'), v = useVisitTypes(), t = v.of(a.visit_type), treat = v.isTreat(a.visit_type)
  const c = dongHo(a, now, rules), d = a.customer_detail ?? {}, het = ketThuc(a), noi = noiLam(a, v.isTreat), all = full || open
  const hai = !full && a.status !== 'pending' && !['cancelled'].includes(a.status) && treat && (a.room || a.doctor)
  return <article className={`kh-kc${c?.tone === 'rd' ? ' late' : ''}${drag?.['data-drag'] ? ' drag' : ''}`} tabIndex={0} onClick={onClick} onKeyDown={e => { if (e.key === 'Enter' && e.target === e.currentTarget) onClick() }} {...drag}>
    {menu}
    <h4>{stt && <i className="lh-stt">{stt}</i>} {nhieuNgay ? ngayGio(a.scheduled_at) : gio(a.scheduled_at)} {a.customer_name}</h4>
    <div className="kh-fx" style={{ gap: 4 }}><Tag color={t?.c ?? '#475569'}>{t?.label ?? a.visit_type_display}</Tag>{a.is_new && d.customer_group?.toLowerCase() !== 'khách mới' && <Tag plain tone="bl xs">Khách mới</Tag>}{d.customer_group && <Tag color={groups.find(g => g.name === d.customer_group)?.color || '#5b21b6'}>{d.customer_group}</Tag>}{a.is_walkin && <Tag plain tone="xs">Vãng lai</Tag>}{!khoa && +d.total_debt > 0 && <Tag plain tone="wa xs">Còn nợ</Tag>}</div>
    {a.alerts.length > 0 && <div><Tag tone="rd" style={{ whiteSpace: 'normal' }}>{a.alerts.join(', ')}</Tag></div>}
    {!het && <LuuY list={a.reminds} bam={a.status !== 'pending'} />}
    <div className="kh-sm">{a.service_names.join(', ') || a.service_name || 'Chưa chọn dịch vụ'}, {a.minutes} phút{a.course_progress.map(g => <div key={g.id}>{g.name}, đã làm {g.used}/{g.total}</div>)}</div>
    {khoa ? a.last_note && <div className="kh-mu kh-sm">Lần trước: {a.last_note}</div>
      : (all || !treat) && (d.source_display || d.province || d.services_interest_names?.length > 0) && <div className="kh-mu kh-sm">{[d.source_display, d.province].filter(Boolean).join(', ')}{d.services_interest_names?.length > 0 && <div>Quan tâm {d.services_interest_names.join(', ').toLowerCase()}</div>}</div>}
    {(all && a.status !== 'pending' && <Chang a={a} treat={treat} />) || <div className={`kh-sm${noi.length ? '' : ' kh-mu'}`}>{noi.join(', ') || 'Chưa xếp phòng, người'}</div>}
    {hai && <div><button type="button" className="kh-lnk kh-sm" onClick={e => { e.stopPropagation(); onOpen() }}>{open ? 'Thu gọn' : 'Xem các chặng'}</button></div>}
    {a.notes && (all || khoa) && <div className="kh-sm" style={{ whiteSpace: 'pre-wrap', overflowWrap: 'anywhere' }}>{a.notes}</div>}
    {het && (lyDo(a) || a.no_session_reason) && <div className="kh-sm">{lyDo(a) || `Không trừ buổi: ${a.no_session_reason}`}</div>}
    <div className="kh-kf">{c ? <DongHo c={c} /> : a.status === 'done' ? <Tag tone="ok">{a.checked_out_at ? `Về ${gio(a.checked_out_at)}` : 'Hoàn thành'}</Tag> : het ? <Tag tone={TT[maTT(a)][1]}>{TT[maTT(a)][0]}</Tag> : <span className="kh-mu kh-sm">Đến {xongLuc(a)}</span>}{!khoa && <span className="kh-mu kh-sm" style={{ whiteSpace: 'nowrap' }}>{a.customer_phone}</span>}</div>
    {main && <div>{main}</div>}
  </article>
}
