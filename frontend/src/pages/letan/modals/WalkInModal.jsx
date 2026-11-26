import { useState, useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { IconX, IconSearch } from '@tabler/icons-react'
import {
  createWalkIn, getRooms, getServices, letanSearchCustomers, getBookingContext, checkinAppointment,
} from '../../../api/letan'
import AddCustomerModal from './AddCustomerModal'
import toast from 'react-hot-toast'

const VIOLET = '#6d28d9'
const BD = '#dde3ef'
const VISIT = [['tu_van', 'Tư vấn'], ['dieu_tri', 'Điều trị'], ['tai_kham', 'Tái khám'], ['khieu_nai', 'Khiếu nại']]
const lbl = { fontSize: 11.5, fontWeight: 600, color: '#475569', display: 'block', marginBottom: 5 }
const inp = { width: '100%', border: `1px solid ${BD}`, borderRadius: 9, padding: '9px 11px', fontSize: 13, boxSizing: 'border-box', outline: 'none', fontFamily: 'inherit', background: '#fff' }
const sec = { fontSize: 12, fontWeight: 700, color: '#334155', display: 'flex', alignItems: 'center', gap: 7 }

const nowHM = () => { const d = new Date(); return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}` }
const todayStr = () => { const d = new Date(); return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}` }

export default function WalkInModal({ onClose, onDone, initialDate, initialTime }) {
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [results, setResults] = useState([])
  const [searching, setSearching] = useState(false)
  const [selected, setSelected] = useState(null)   // {id, full_name, phone, gender, customer_group}
  const [ctx, setCtx] = useState(null)             // booking-context
  const [showAdd, setShowAdd] = useState(false)

  const [visitType, setVisitType] = useState('tu_van')
  const [date, setDate] = useState(initialDate || todayStr())
  const [time, setTime] = useState(initialTime || nowHM())
  const [room, setRoom] = useState('')
  const [svcIds, setSvcIds] = useState([])
  const [notes, setNotes] = useState('')

  const [rooms, setRooms] = useState([])
  const [services, setServices] = useState([])
  const [saving, setSaving] = useState(false)
  const [dup, setDup] = useState(null)             // lich trung hom nay
  const searchRef = useRef(null)

  useEffect(() => {
    getRooms({ room_type: 'consultation' }).then(r => setRooms(r.data?.results ?? r.data ?? [])).catch(() => {})
    getServices().then(r => setServices(r.data?.results ?? r.data ?? [])).catch(() => {})
  }, [])

  // search debounce
  useEffect(() => {
    if (selected) return
    const q = query.trim()
    if (q.length < 2) { setResults([]); return }
    setSearching(true)
    const t = setTimeout(() => {
      letanSearchCustomers(q)
        .then(r => setResults(r.data?.results ?? []))
        .catch(() => setResults([]))
        .finally(() => setSearching(false))
    }, 300)
    return () => clearTimeout(t)
  }, [query, selected])

  const pickCustomer = (c) => {
    setSelected(c); setResults([]); setQuery(''); setDup(null); setCtx(null)
    getBookingContext(c.id).then(r => setCtx(r.data)).catch(() => {})
  }
  const clearCustomer = () => { setSelected(null); setCtx(null); setDup(null) }

  const toggleSvc = (id) => setSvcIds(s => s.includes(id) ? s.filter(x => x !== id) : [...s, id])
  const svcName = (id) => services.find(s => String(s.id) === String(id))?.name || ''

  const todayAppt = ctx?.today_appointment

  const doCheckin = async (apptId) => {
    try { await checkinAppointment(apptId); toast.success('Đã check-in lịch có sẵn'); onDone?.() ; onClose() }
    catch (err) { toast.error(err.response?.data?.detail ?? 'Lỗi check-in') }
  }

  const submit = async (force = false) => {
    if (!selected) { toast.error('Chọn khách hoặc tạo khách mới'); return }
    setSaving(true); setDup(null)
    try {
      const payload = {
        customer_id: selected.id,
        visit_type: visitType,
        scheduled_at: `${date}T${time}:00`,
        room: room || undefined,
        services: svcIds,
        notes,
        force,
      }
      const { data } = await createWalkIn(payload)
      toast.success(`Đã tạo lượt — ${data.customer_name}`)
      onDone?.(data.appointment); onClose()   // tra ve appt (shape list) de hien tuc thi
    } catch (err) {
      if (err.response?.status === 409 && err.response.data?.duplicate) {
        setDup(err.response.data.appointment)
        toast(err.response.data.detail || 'Khách đã có lịch hôm nay')
      } else {
        toast.error(err.response?.data?.detail ?? 'Lỗi tạo lượt')
      }
    } finally { setSaving(false) }
  }

  return (
    <div onClick={e => e.target === e.currentTarget && onClose()}
      style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: 16 }}>
      <div style={{ background: '#fff', borderRadius: 14, width: '100%', maxWidth: 560, maxHeight: '92vh', overflowY: 'auto', boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'center', padding: '14px 18px', borderBottom: '1px solid #f1f5f9' }}>
          <span style={{ fontWeight: 700, fontSize: 15 }}>Đặt lịch — Khách đến</span>
          <button onClick={onClose} style={{ marginLeft: 'auto', border: 'none', background: 'none', cursor: 'pointer', color: '#94a3b8' }}><IconX size={20} /></button>
        </div>

        <div style={{ padding: '16px 18px', display: 'flex', flexDirection: 'column', gap: 15 }}>
          {/* KHÁCH HÀNG */}
          <div>
            <label style={lbl}>Khách hàng <span style={{ color: '#e11d48' }}>*</span></label>
            {!selected ? (
              <>
                <div style={{ display: 'flex', gap: 10 }}>
                  <div style={{ flex: 1, position: 'relative' }} ref={searchRef}>
                    <IconSearch size={15} style={{ position: 'absolute', left: 10, top: 11, color: '#9aa6b6' }} />
                    <input autoFocus style={{ ...inp, paddingLeft: 32 }} placeholder="Tìm tên hoặc SĐT khách cũ" value={query} onChange={e => setQuery(e.target.value)} />
                  </div>
                  <button onClick={() => setShowAdd(true)} style={{ border: `1px solid ${VIOLET}`, color: VIOLET, background: '#faf8ff', borderRadius: 9, padding: '9px 13px', fontSize: 12.5, fontWeight: 600, cursor: 'pointer', whiteSpace: 'nowrap' }}>＋ Khách mới</button>
                </div>
                {query.trim().length >= 2 && (
                  <div style={{ border: `1px solid ${BD}`, borderRadius: 10, marginTop: 7, overflow: 'hidden' }}>
                    {searching ? <div style={{ padding: 10, fontSize: 12, color: '#9ca3af' }}>Đang tìm...</div>
                      : results.length === 0 ? <div style={{ padding: 10, fontSize: 12, color: '#9ca3af' }}>Không có khách phù hợp (đã có liệu trình). Dùng ＋ Khách mới.</div>
                        : results.map(c => (
                          <div key={c.id} onClick={() => pickCustomer(c)} style={{ display: 'flex', alignItems: 'center', gap: 10, padding: '9px 11px', borderTop: '1px solid #f3f5f9', cursor: 'pointer' }}>
                            <span style={{ width: 30, height: 30, borderRadius: '50%', background: '#eef2ff', color: '#4338ca', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 12, fontWeight: 700 }}>{(c.full_name || '?').charAt(0).toUpperCase()}</span>
                            <div><div style={{ fontWeight: 700 }}>{c.full_name}</div><div style={{ fontSize: 11, color: '#94a3b8' }}>{c.phone}{c.customer_group ? ' · ' + c.customer_group : ''}</div></div>
                            <span onClick={(e) => { e.stopPropagation(); navigate('/customers/' + c.id + '?from=letan') }} style={{ marginLeft: 'auto', fontSize: 11, fontWeight: 600, color: VIOLET, border: '1px solid #e3dcfa', borderRadius: 7, padding: '3px 9px', background: '#faf8ff' }}>Hồ sơ 360 →</span>
                          </div>
                        ))}
                  </div>
                )}
                <div style={{ fontSize: 11, color: '#94a3b8', marginTop: 6 }}>Chỉ hiện khách đã có liệu trình. Khách mới / lead chưa có liệu trình → dùng ＋ Khách mới.</div>
              </>
            ) : (
              <>
                <div style={{ border: '1px solid #c9d4ff', background: '#f6f8ff', borderRadius: 11, padding: '11px 13px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: 11 }}>
                    <span style={{ width: 36, height: 36, borderRadius: '50%', background: '#dbe3ff', color: '#3a46c0', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700 }}>{(selected.full_name || '?').charAt(0).toUpperCase()}</span>
                    <div><div style={{ fontWeight: 700 }}>{selected.full_name}{selected.customer_group && <span style={{ fontSize: 9, fontWeight: 700, padding: '1px 7px', borderRadius: 5, background: '#dcfce7', color: '#15803d', marginLeft: 7 }}>{selected.customer_group}</span>}</div><div style={{ fontSize: 11.5, color: '#64748b' }}>{selected.gender === 'M' ? 'Nam' : selected.gender === 'F' ? 'Nữ' : ''} · {selected.phone}</div></div>
                    <span onClick={clearCustomer} style={{ marginLeft: 'auto', color: '#94a3b8', cursor: 'pointer' }}>✕</span>
                  </div>
                  {ctx && (ctx.goi_dang_theo?.length > 0 || ctx.buoi_con_lai != null) && (
                    <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginTop: 9, paddingTop: 9, borderTop: '1px dashed #d5def5', fontSize: 12 }}>
                      <span>{ctx.goi_dang_theo?.length ? 'Đang theo: ' + ctx.goi_dang_theo.join(', ') : 'Chưa có gói'}{ctx.buoi_con_lai != null ? ' · ' : ''}{ctx.buoi_con_lai != null && <b style={{ color: '#15803d' }}>còn {ctx.buoi_con_lai} buổi</b>}</span>
                      <span onClick={() => navigate('/customers/' + selected.id + '?from=letan')} style={{ marginLeft: 'auto', fontSize: 12, fontWeight: 600, color: VIOLET, cursor: 'pointer', whiteSpace: 'nowrap' }}>Hồ sơ 360 ›</span>
                    </div>
                  )}
                </div>
                {/* Lưu ý từ lần trước (khiếu nại) */}
                {ctx?.luu_y && (
                  <div style={{ display: 'flex', gap: 10, background: '#fff7ed', border: '1px solid #fed7aa', borderRadius: 10, padding: '10px 12px', marginTop: 10 }}>
                    <span style={{ color: '#ea580c' }}>🔔</span>
                    <div><div style={{ fontWeight: 700, color: '#9a3412', fontSize: 12.5 }}>Lưu ý từ lần trước</div><div style={{ fontSize: 11.5, color: '#9a3412', marginTop: 2 }}>{ctx.luu_y.text}</div></div>
                  </div>
                )}
                {/* Chống trùng: đã có lịch hôm nay */}
                {(todayAppt || dup) && (
                  <div style={{ display: 'flex', alignItems: 'center', gap: 10, background: '#fef2f2', border: '1px solid #fecaca', borderRadius: 10, padding: '10px 12px', marginTop: 10 }}>
                    <span>⚠️</span>
                    <div style={{ fontSize: 12, color: '#b91c1c' }}>Khách đã có lịch hôm nay lúc <b>{(dup || todayAppt).time}</b> ({(dup || todayAppt).status_display}).</div>
                    <button onClick={() => doCheckin((dup || todayAppt).id)} style={{ marginLeft: 'auto', border: 'none', background: '#dc2626', color: '#fff', borderRadius: 7, padding: '6px 12px', fontSize: 12, fontWeight: 600, cursor: 'pointer', whiteSpace: 'nowrap' }}>Check-in lịch đó</button>
                  </div>
                )}
              </>
            )}
          </div>

          {/* Chỉ hiện phần còn lại khi đã chọn khách */}
          {selected && (
            <>
              <div>
                <label style={lbl}>Loại lượt <span style={{ color: '#e11d48' }}>*</span></label>
                <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
                  {VISIT.map(([v, l]) => (
                    <span key={v} onClick={() => setVisitType(v)} style={{ border: `1px solid ${visitType === v ? VIOLET : BD}`, borderRadius: 9, padding: '7px 14px', fontSize: 12.5, cursor: 'pointer', background: visitType === v ? '#f1ecfd' : '#fff', color: visitType === v ? VIOLET : '#334155', fontWeight: visitType === v ? 600 : 400 }}>{l}</span>
                  ))}
                </div>
              </div>

              <div style={sec}>🕐 Thời gian</div>
              <div style={{ display: 'grid', gridTemplateColumns: '1.2fr 1fr 1.2fr', gap: 10 }}>
                <div><label style={lbl}>Ngày</label><input type="date" style={inp} value={date} onChange={e => setDate(e.target.value)} /></div>
                <div><label style={lbl}>Giờ</label><input type="time" style={inp} value={time} onChange={e => setTime(e.target.value)} /></div>
                <div><label style={lbl}>Phòng</label>
                  <select style={inp} value={room} onChange={e => setRoom(e.target.value)}>
                    <option value="">— Để trống —</option>
                    {rooms.map(r => <option key={r.id} value={r.id}>{r.name}{r.floor_name ? ' · ' + r.floor_name : ''}</option>)}
                  </select>
                </div>
              </div>
              <div style={{ fontSize: 11, color: '#94a3b8', marginTop: -8 }}>Kết thúc auto theo loại lượt. Phòng để trống cũng được (phân ở bước kéo chặng).</div>

              <div style={sec}>💉 Dịch vụ</div>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center' }}>
                {svcIds.map(id => (
                  <span key={id} style={{ display: 'inline-flex', gap: 6, background: '#f1ecfd', color: VIOLET, borderRadius: 8, padding: '5px 11px', fontSize: 12.5 }}>{svcName(id)}<span onClick={() => toggleSvc(id)} style={{ cursor: 'pointer', opacity: .6 }}>✕</span></span>
                ))}
                <select value="" onChange={e => { if (e.target.value) toggleSvc(Number(e.target.value)) }} style={{ border: `1px dashed ${BD}`, color: VIOLET, borderRadius: 8, padding: '6px 11px', fontSize: 12.5, cursor: 'pointer', fontFamily: 'inherit', background: '#fff' }}>
                  <option value="">＋ thêm dịch vụ</option>
                  {services.filter(s => !svcIds.includes(s.id)).map(s => <option key={s.id} value={s.id}>{s.name}</option>)}
                </select>
              </div>

              <div><label style={lbl}>Ghi chú</label><textarea style={{ ...inp, minHeight: 56, resize: 'vertical' }} placeholder="Vd: khách muốn bác sĩ nữ, đến trễ 15 phút" value={notes} onChange={e => setNotes(e.target.value)} /></div>
            </>
          )}
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '13px 18px', borderTop: '1px solid #f1f5f9' }}>
          <span style={{ fontSize: 11, color: '#94a3b8' }}>Tới ngay → tự check-in (Đã đến)</span>
          <div>
            <button onClick={onClose} style={{ padding: '9px 18px', borderRadius: 9, border: `1px solid ${BD}`, background: '#fff', fontSize: 13, cursor: 'pointer' }}>Hủy</button>
            <button onClick={() => submit(!!dup)} disabled={saving || !selected}
              style={{ marginLeft: 8, padding: '9px 20px', borderRadius: 9, border: 'none', background: (saving || !selected) ? '#cbd5e1' : VIOLET, color: '#fff', fontWeight: 600, fontSize: 13, cursor: (saving || !selected) ? 'default' : 'pointer' }}>
              {saving ? 'Đang tạo...' : dup ? 'Vẫn tạo lượt mới' : '✓ Tạo lượt'}
            </button>
          </div>
        </div>
      </div>

      {showAdd && (
        <AddCustomerModal
          prefillPhone={/^\d+$/.test(query.trim()) ? query.trim() : ''}
          onClose={() => setShowAdd(false)}
          onCreated={(c) => { setShowAdd(false); pickCustomer({ id: c.id, full_name: c.full_name, phone: c.phone, gender: c.gender, customer_group: c.customer_group }) }}
        />
      )}
    </div>
  )
}
