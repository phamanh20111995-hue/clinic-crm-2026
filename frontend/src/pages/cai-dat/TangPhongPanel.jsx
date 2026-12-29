import { useState, useEffect } from 'react'
import toast from 'react-hot-toast'
import { IconPlus, IconPencil, IconDoor, IconDeviceDesktop } from '@tabler/icons-react'
import {
  getFloors, createFloor, updateFloor,
  getRoomsManage, createRoom, updateRoom,
  getMachines, createMachine, updateMachine,
} from '../../api/rooms'

const ROOM_TYPES = [
  { value: 'consultation', label: 'Tư vấn' },
  { value: 'treatment', label: 'Điều trị' },
  { value: 'dental', label: 'Nha khoa' },
]
const inp = { width: '100%', padding: '7px 10px', border: '1px solid #dde3ef', borderRadius: 7, fontSize: 13, fontFamily: 'inherit' }
const lbl = { fontSize: 11.5, color: '#64748b', fontWeight: 600, display: 'block', marginBottom: 3 }
const iconBtn = { border: '1px solid #dde3ef', background: '#fff', borderRadius: 6, padding: '2px 6px', cursor: 'pointer', color: '#64748b', lineHeight: 1 }
const miniBtn = { display: 'inline-flex', alignItems: 'center', gap: 3, border: '1px solid #ddd6fe', background: '#f5f3ff', color: '#6d28d9', borderRadius: 7, padding: '3px 8px', fontSize: 11.5, fontWeight: 600, cursor: 'pointer' }

export default function TangPhongPanel({ clinicId }) {
  const [floors, setFloors] = useState([])
  const [rooms, setRooms] = useState([])
  const [machines, setMachines] = useState([])
  const [loading, setLoading] = useState(true)
  const [modal, setModal] = useState(null)
  const [form, setForm] = useState({})
  const [saving, setSaving] = useState(false)

  const load = () => {
    setLoading(true)
    const arr = (res) => (Array.isArray(res.data) ? res.data : (res.data && res.data.results) || [])
    Promise.all([getFloors(clinicId), getRoomsManage(clinicId), getMachines(clinicId)])
      .then(([f, r, m]) => { setFloors(arr(f)); setRooms(arr(r)); setMachines(arr(m)) })
      .catch(() => {})
      .finally(() => setLoading(false))
  }
  useEffect(() => { load() }, [clinicId])

  const open = (kind, item, ctx) => {
    if (kind === 'floor') setForm(item || { name: '', order: floors.length, is_active: true })
    else if (kind === 'room') setForm(item || { name: '', room_type: 'treatment', capacity: 1, floor: (ctx && ctx.floorId) || null, is_active: true })
    else setForm(item || { name: '', est_minutes: 0, room: ctx && ctx.roomId, is_active: true })
    setModal({ kind, item: item || null })
  }
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  const save = async () => {
    if (!form.name || !form.name.trim()) { toast.error('Cần nhập tên'); return }
    setSaving(true)
    try {
      const { kind, item } = modal
      if (kind === 'floor') {
        const p = { clinic: clinicId, name: form.name, order: Number(form.order) || 0, is_active: form.is_active }
        if (item) await updateFloor(item.id, p); else await createFloor(p)
      } else if (kind === 'room') {
        const p = { clinic: clinicId, floor: form.floor || null, name: form.name, room_type: form.room_type, capacity: Math.max(1, Number(form.capacity) || 1), is_active: form.is_active }
        if (item) await updateRoom(item.id, p); else await createRoom(p)
      } else {
        const p = { room: form.room, name: form.name, est_minutes: Number(form.est_minutes) || 0, is_active: form.is_active }
        if (item) await updateMachine(item.id, p); else await createMachine(p)
      }
      toast.success('Đã lưu')
      setModal(null); load()
    } catch (e) {
      const d = e && e.response && e.response.data
      toast.error(typeof d === 'object' && d ? Object.values(d).flat().join(' ') : 'Lưu thất bại')
    } finally { setSaving(false) }
  }

  const roomsOfFloor = (fid) => rooms.filter((r) => r.floor === fid)
  const roomsNoFloor = rooms.filter((r) => !r.floor)
  const machinesOfRoom = (rid) => machines.filter((m) => m.room === rid)

  const renderRoom = (r) => (
    <div key={r.id} style={{ border: '1px solid #e5e9f2', borderRadius: 8, padding: '8px 10px', background: '#fff', marginBottom: 6 }}>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        <IconDoor size={15} color="#6d28d9" />
        <b style={{ fontSize: 13, color: '#0f2044' }}>{r.name}</b>
        <span style={{ fontSize: 11, color: '#94a3b8' }}>{(ROOM_TYPES.find((t) => t.value === r.room_type) || {}).label}{r.capacity > 1 && `, ${r.capacity} giường`}</span>
        {!r.is_active && <span style={{ fontSize: 10, color: '#b91c1c' }}>ngừng</span>}
        <button onClick={() => open('room', r)} title="Sửa phòng" style={iconBtn}><IconPencil size={13} /></button>
        <button onClick={() => open('machine', null, { roomId: r.id })} style={{ ...miniBtn, marginLeft: 'auto' }}><IconPlus size={12} /> Máy</button>
      </div>
      {machinesOfRoom(r.id).length > 0 && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 5, marginTop: 6, paddingLeft: 22 }}>
          {machinesOfRoom(r.id).map((m) => (
            <button key={m.id} onClick={() => open('machine', m)} title="Sửa máy"
              style={{ display: 'inline-flex', alignItems: 'center', gap: 4, fontSize: 11.5, background: '#f1f5f9', border: 'none', borderRadius: 99, padding: '3px 9px', cursor: 'pointer', color: '#475569', opacity: m.is_active ? 1 : .5 }}>
              <IconDeviceDesktop size={12} /> {m.name}{m.est_minutes ? ' · ' + m.est_minutes + 'p' : ''}
            </button>
          ))}
        </div>
      )}
    </div>
  )

  if (loading) return <div style={{ padding: 16, color: '#94a3b8', fontSize: 13 }}>Đang tải tầng/phòng…</div>

  return (
    <div style={{ padding: '12px 16px 16px' }}>
      <div style={{ display: 'flex', alignItems: 'center', marginBottom: 10 }}>
        <span style={{ fontSize: 12, fontWeight: 700, color: '#64748b', textTransform: 'uppercase', letterSpacing: '.03em' }}>Tầng · Phòng · Máy</span>
        <button onClick={() => open('floor')} style={{ ...miniBtn, marginLeft: 'auto' }}><IconPlus size={13} /> Thêm tầng</button>
      </div>

      {floors.length === 0 && roomsNoFloor.length === 0 && (
        <div style={{ fontSize: 12.5, color: '#94a3b8' }}>Chưa có tầng/phòng. Bấm “Thêm tầng” để bắt đầu.</div>
      )}

      {floors.map((f) => (
        <div key={f.id} style={{ marginBottom: 12 }}>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
            <span style={{ fontSize: 13, fontWeight: 700, color: '#0f2044' }}>{f.name}</span>
            <span style={{ fontSize: 11, color: '#94a3b8' }}>{roomsOfFloor(f.id).length} phòng</span>
            {!f.is_active && <span style={{ fontSize: 10, color: '#b91c1c' }}>ngừng</span>}
            <button onClick={() => open('floor', f)} title="Sửa tầng" style={iconBtn}><IconPencil size={13} /></button>
            <button onClick={() => open('room', null, { floorId: f.id })} style={{ ...miniBtn, marginLeft: 'auto' }}><IconPlus size={12} /> Phòng</button>
          </div>
          <div style={{ paddingLeft: 14 }}>
            {roomsOfFloor(f.id).length === 0
              ? <div style={{ fontSize: 12, color: '#cbd5e1', marginBottom: 6 }}>— chưa có phòng —</div>
              : roomsOfFloor(f.id).map(renderRoom)}
          </div>
        </div>
      ))}

      {roomsNoFloor.length > 0 && (
        <div style={{ marginBottom: 12 }}>
          <div style={{ fontSize: 13, fontWeight: 700, color: '#64748b', marginBottom: 6 }}>Phòng (không chia tầng)</div>
          <div style={{ paddingLeft: 14 }}>{roomsNoFloor.map(renderRoom)}</div>
        </div>
      )}
      <button onClick={() => open('room')} style={{ ...miniBtn, background: '#fff', border: '1px dashed #c4b5fd' }}><IconPlus size={12} /> Thêm phòng (không chia tầng)</button>

      {modal && (
        <div onMouseDown={() => setModal(null)} style={{ position: 'fixed', inset: 0, background: 'rgba(15,32,68,.35)', zIndex: 1100, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
          <div onMouseDown={(e) => e.stopPropagation()} style={{ background: '#fff', borderRadius: 14, width: 380, maxWidth: '100%', padding: 18 }}>
            <h3 style={{ fontSize: 15, fontWeight: 700, color: '#0f2044', marginBottom: 12 }}>
              {modal.item ? 'Sửa ' : 'Thêm '}{modal.kind === 'floor' ? 'tầng' : modal.kind === 'room' ? 'phòng' : 'máy'}
            </h3>
            <div style={{ display: 'grid', gap: 11 }}>
              <div><label style={lbl}>Tên *</label><input style={inp} value={form.name || ''} onChange={(e) => set('name', e.target.value)}
                placeholder={modal.kind === 'floor' ? 'Tầng 1' : modal.kind === 'room' ? 'Phòng Laser 1' : 'HIFU'} /></div>
              {modal.kind === 'floor' && (
                <div><label style={lbl}>Thứ tự</label><input style={inp} type="number" value={form.order ?? 0} onChange={(e) => set('order', e.target.value)} /></div>
              )}
              {modal.kind === 'room' && (
                <>
                  <div><label style={lbl}>Loại phòng</label>
                    <select style={inp} value={form.room_type || 'treatment'} onChange={(e) => set('room_type', e.target.value)}>
                      {ROOM_TYPES.map((t) => <option key={t.value} value={t.value}>{t.label}</option>)}
                    </select></div>
                  <div><label style={lbl}>Số giường, ghế làm được cùng lúc</label><input style={inp} type="number" min={1} max={50} aria-label="Số giường" value={form.capacity ?? 1} onChange={(e) => set('capacity', e.target.value)} /></div>
                  <div><label style={lbl}>Tầng</label>
                    <select style={inp} value={form.floor || ''} onChange={(e) => set('floor', e.target.value ? Number(e.target.value) : null)}>
                      <option value="">— Chưa gán —</option>
                      {floors.map((f) => <option key={f.id} value={f.id}>{f.name}</option>)}
                    </select></div>
                </>
              )}
              {modal.kind === 'machine' && (
                <div><label style={lbl}>Ước tính phút/lượt <span style={{ color: '#94a3b8' }}>(cho xếp lịch sau)</span></label>
                  <input style={inp} type="number" value={form.est_minutes ?? 0} onChange={(e) => set('est_minutes', e.target.value)} /></div>
              )}
              <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, cursor: 'pointer' }}>
                <input type="checkbox" checked={form.is_active !== false} onChange={(e) => set('is_active', e.target.checked)} /> Đang dùng
              </label>
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 16 }}>
              <button onClick={() => setModal(null)} style={{ border: '1px solid #dde3ef', background: '#fff', borderRadius: 8, padding: '7px 13px', fontSize: 13, cursor: 'pointer' }}>Hủy</button>
              <button onClick={save} disabled={saving} style={{ border: 'none', background: '#6d28d9', color: '#fff', borderRadius: 8, padding: '7px 15px', fontSize: 13, fontWeight: 600, cursor: 'pointer', opacity: saving ? .6 : 1 }}>{saving ? 'Đang lưu…' : 'Lưu'}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
