import { useState, useEffect, useRef } from 'react'
import { getMachines } from '../../../api/letan'

// Phan phong · nhan su THEO CHANG. Tu van != Dieu tri.
//   stage = 'tu_van'  -> Phong tu van + Sale + BS tu van
//   stage = 'dieu_tri'-> Phong dieu tri + BS dieu tri + KTV + May (nhieu, khong bat buoc)
// fromDrag = true  -> keo tha vao cot: co nut "Bo qua" (chuyen trang thai ma khong phan)
// fromDrag = false -> mo tu menu "Phan phong · nhan su": nut "Dong", khong doi trang thai
const BD = '#dde3ef'
const VIOLET = '#6d28d9'
const roomLabel = (r) => r.name + (r.floor_name ? ' · ' + r.floor_name : '')

function Field({ label, opt, children }) {
  return (
    <div>
      <label style={{ fontSize: 11, fontWeight: 600, color: '#374151', display: 'block', marginBottom: 4 }}>
        {label}{opt && <span style={{ color: '#94a3b8', fontWeight: 400, fontSize: 10.5 }}> {opt}</span>}
      </label>
      {children}
    </div>
  )
}

const selStyle = { width: '100%', border: `1px solid ${BD}`, borderRadius: 8, padding: '8px 10px', fontSize: 13, background: '#fff', fontFamily: 'inherit', outline: 'none', cursor: 'pointer', color: '#111827' }

function Select({ value, onChange, options }) {
  return (
    <select value={value ?? ''} onChange={e => onChange(e.target.value)} style={selStyle}>
      {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  )
}

// May: chip + "+ them" (checklist loc theo phong dieu tri)
function MachinePicker({ roomId, value, names, onChange }) {
  const [open, setOpen] = useState(false)
  const [list, setList] = useState([])
  const [loading, setLoading] = useState(false)
  const ref = useRef(null)
  const sel = (value || []).map(String)

  useEffect(() => {
    if (!open) return
    const onDoc = e => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [open])

  const toggleOpen = () => {
    if (!roomId) return
    const next = !open
    setOpen(next)
    if (next && list.length === 0) {
      setLoading(true)
      getMachines(roomId)
        .then(r => setList((r.data?.results ?? r.data ?? []).filter(m => m.is_active !== false)))
        .catch(() => setList([]))
        .finally(() => setLoading(false))
    }
  }
  const toggle = (m) => {
    const id = String(m.id)
    const has = sel.includes(id)
    const nextIds = has ? value.filter(x => String(x) !== id) : [...value, m.id]
    const nextNames = has ? names.filter(n => n !== m.name) : [...names, m.name]
    onChange(nextIds, nextNames)
  }
  const remove = (i) => {
    onChange(value.filter((_, x) => x !== i), names.filter((_, x) => x !== i))
  }

  return (
    <div ref={ref} style={{ position: 'relative' }}>
      <div style={{ border: `1px solid ${BD}`, borderRadius: 8, padding: '7px 8px', display: 'flex', flexWrap: 'wrap', gap: 6, alignItems: 'center', minHeight: 38, background: roomId ? '#fff' : '#f8fafc' }}>
        {!roomId ? (
          <span style={{ color: '#94a3b8', fontSize: 12 }}>Chọn phòng điều trị trước</span>
        ) : names.length === 0 ? (
          <span style={{ color: '#94a3b8', fontSize: 12 }}>Chưa chọn máy</span>
        ) : names.map((n, i) => (
          <span key={i} style={{ background: '#eef2ff', color: '#4338ca', borderRadius: 6, padding: '2px 8px', fontSize: 12, display: 'inline-flex', gap: 5, alignItems: 'center' }}>
            {n}<span onClick={() => remove(i)} style={{ cursor: 'pointer', opacity: .6 }}>✕</span>
          </span>
        ))}
        {roomId && <span onClick={toggleOpen} style={{ color: VIOLET, fontSize: 12, cursor: 'pointer', fontWeight: 600 }}>+ thêm</span>}
      </div>
      {open && (
        <div style={{ position: 'absolute', top: 'calc(100% + 4px)', left: 0, right: 0, zIndex: 20, background: '#fff', border: '1px solid #e2e8f0', borderRadius: 8, boxShadow: '0 10px 24px rgba(0,0,0,.14)', padding: 6, maxHeight: 220, overflowY: 'auto' }}>
          {loading ? (
            <div style={{ padding: 10, fontSize: 12, color: '#9ca3af' }}>Đang tải...</div>
          ) : list.length === 0 ? (
            <div style={{ padding: 10, fontSize: 12, color: '#9ca3af' }}>Phòng này chưa có máy</div>
          ) : list.map(m => (
            <label key={m.id} style={{ display: 'flex', alignItems: 'center', gap: 8, padding: '6px', borderRadius: 6, cursor: 'pointer', fontSize: 12.5, color: '#334155' }}>
              <input type="checkbox" checked={sel.includes(String(m.id))} onChange={() => toggle(m)} />
              {m.name}
            </label>
          ))}
        </div>
      )}
    </div>
  )
}

export default function StageAssignModal({ appt, stage, fromDrag = false, rooms = [], bsList = [], ktvList = [], saleUsers = [], onClose, onSubmit, onSkip }) {
  const isTV = stage === 'tu_van'

  const consultRooms = rooms.filter(r => r.room_type === 'consultation')
  const treatRooms   = rooms.filter(r => r.room_type === 'treatment' || r.room_type === 'dental')
  const roomOpts = (list) => [{ value: '', label: '— Bỏ trống —' }, ...list.map(r => ({ value: r.id, label: roomLabel(r) }))]
  const userOpts = (list) => [{ value: '', label: '— Bỏ trống —' }, ...list.map(u => ({ value: u.id, label: u.display_name ?? u.full_name ?? u.email }))]
  const saleOpts = [{ value: '', label: '— Bỏ trống —' }, ...saleUsers.map(u => ({ value: u.id, label: u.display_name ?? u.full_name ?? u.email }))]

  // state
  const [room, setRoom]         = useState(isTV ? (appt.room ?? '') : (appt.treatment_room ?? ''))
  const [sale, setSale]         = useState(appt.sale ?? '')
  const [doctor, setDoctor]     = useState(appt.doctor ?? '')       // BS tu van
  const [bsDT, setBsDT]         = useState(appt.bs_dieu_tri ?? '')  // BS dieu tri
  const [ktv, setKtv]           = useState(appt.ktv ?? '')
  const [machineIds, setMachineIds]     = useState(appt.machines ?? [])
  const [machineNames, setMachineNames] = useState(appt.machine_names ?? [])

  // Doi phong dieu tri -> xoa may da chon (may thuoc phong cu)
  const onChangeTreatRoom = (v) => {
    if (String(v) !== String(room)) { setMachineIds([]); setMachineNames([]) }
    setRoom(v)
  }

  const findRoom = (id) => rooms.find(r => String(r.id) === String(id))
  const findUser = (list, id) => list.find(u => String(u.id) === String(id))

  const submit = () => {
    let fields = {}, extras = {}
    if (isTV) {
      const r = findRoom(room)
      fields = { room: room === '' ? null : room, sale: sale === '' ? null : sale, doctor: doctor === '' ? null : doctor }
      extras = {
        room_name: r?.name ?? null, room_floor: r?.floor_name ?? null,
        sale_name: findUser(saleUsers, sale)?.display_name ?? findUser(saleUsers, sale)?.full_name ?? null,
        doctor_name: findUser(bsList, doctor)?.display_name ?? findUser(bsList, doctor)?.full_name ?? null,
      }
    } else {
      const r = findRoom(room)
      fields = {
        treatment_room: room === '' ? null : room,
        bs_dieu_tri: bsDT === '' ? null : bsDT,
        ktv: ktv === '' ? null : ktv,
        machines: machineIds,
      }
      extras = {
        treatment_room_name: r?.name ?? null, treatment_room_floor: r?.floor_name ?? null,
        bs_dieu_tri_name: findUser(bsList, bsDT)?.display_name ?? findUser(bsList, bsDT)?.full_name ?? null,
        ktv_name: findUser(ktvList, ktv)?.display_name ?? findUser(ktvList, ktv)?.full_name ?? null,
        machine_names: machineNames,
      }
    }
    onSubmit?.(fields, extras)
  }

  const phone = appt.customer_phone || appt.customer_detail?.phone || ''

  return (
    <div onClick={onClose} style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,.38)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000, padding: 16 }}>
      <div onClick={e => e.stopPropagation()} style={{ background: '#fff', border: `1px solid ${BD}`, borderRadius: 12, width: '100%', maxWidth: 420, boxShadow: '0 14px 40px rgba(0,0,0,.18)' }}>
        <div style={{ padding: '14px 16px', borderBottom: '1px solid #f1f5f9' }}>
          <div style={{ fontWeight: 700, fontSize: 15 }}>
            Phân công
            <span style={{ display: 'inline-block', fontSize: 10, fontWeight: 700, borderRadius: 5, padding: '1px 7px', marginLeft: 6, background: isTV ? '#ede9fe' : '#dcfce7', color: isTV ? '#6d28d9' : '#166534' }}>
              {isTV ? 'Tư vấn' : 'Điều trị'}
            </span>
          </div>
          <div style={{ fontSize: 12, color: '#6b7280', marginTop: 2 }}>{appt.customer_name}{phone ? ' · ' + phone : ''}</div>
        </div>

        <div style={{ padding: '14px 16px', display: 'flex', flexDirection: 'column', gap: 12 }}>
          {isTV ? (
            <>
              <Field label="Phòng tư vấn"><Select value={room} onChange={setRoom} options={roomOpts(consultRooms)} /></Field>
              <Field label="Sale"><Select value={sale} onChange={setSale} options={saleOpts} /></Field>
              <Field label="BS tư vấn"><Select value={doctor} onChange={setDoctor} options={userOpts(bsList)} /></Field>
            </>
          ) : (
            <>
              <Field label="Phòng điều trị"><Select value={room} onChange={onChangeTreatRoom} options={roomOpts(treatRooms)} /></Field>
              <Field label="BS điều trị"><Select value={bsDT} onChange={setBsDT} options={userOpts(bsList)} /></Field>
              <Field label="KTV điều trị"><Select value={ktv} onChange={setKtv} options={userOpts(ktvList)} /></Field>
              <Field label="Máy" opt="· nhiều · không bắt buộc">
                <MachinePicker roomId={room || null} value={machineIds} names={machineNames}
                  onChange={(ids, nm) => { setMachineIds(ids); setMachineNames(nm) }} />
              </Field>
            </>
          )}
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '12px 16px', borderTop: '1px solid #f1f5f9' }}>
          {fromDrag
            ? <span onClick={onSkip} style={{ fontSize: 12.5, color: '#64748b', cursor: 'pointer' }}>Bỏ qua →</span>
            : <span onClick={onClose} style={{ fontSize: 12.5, color: '#64748b', cursor: 'pointer' }}>Đóng</span>}
          <button onClick={submit} style={{ padding: '8px 18px', border: 'none', borderRadius: 7, background: VIOLET, color: '#fff', fontWeight: 600, fontSize: 13, cursor: 'pointer', fontFamily: 'inherit' }}>✓ Lưu</button>
        </div>
      </div>
    </div>
  )
}
