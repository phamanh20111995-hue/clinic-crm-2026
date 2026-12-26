import { useState, useEffect } from 'react'
import toast from 'react-hot-toast'
import { IconPencil } from '@tabler/icons-react'
import { getUsers, updateUser, getRoles } from '../../api/auth'
import useAuthStore from '../../store/authStore'
import { getUserRole } from '../../utils/rolesV2'
import { getClinics } from '../../api/clinics'

const inp = { width: '100%', padding: '8px 10px', border: '1px solid #dde3ef', borderRadius: 8, fontSize: 13, fontFamily: 'inherit' }
const lbl = { fontSize: 12, color: '#64748b', fontWeight: 600, display: 'block', marginBottom: 4 }

export default function PhanQuyenTab() {
  const isOwner = getUserRole(useAuthStore((s) => s.user)) === 'CHU_DN'
  const [users, setUsers] = useState([])
  const [clinics, setClinics] = useState([])
  const [roles, setRoles] = useState([])
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState(null)
  const [role, setRole] = useState('')
  const [clinicIds, setClinicIds] = useState([])
  const [homeId, setHomeId] = useState('')
  const [saving, setSaving] = useState(false)

  const load = () => {
    setLoading(true)
    Promise.all([getUsers(), getClinics(), getRoles()]).then(([u, c, r]) => {
      setUsers(Array.isArray(u.data) ? u.data : (u.data.results || []))
      setClinics(Array.isArray(c.data) ? c.data : (c.data.results || []))
      setRoles(r.data || [])
    }).finally(() => setLoading(false))
  }
  useEffect(load, [])

  const open = (u) => {
    setEditing(u); setRole(u.role_key || u.role || '')
    const ids = (u.assigned_clinics || []).map((c) => c.id)
    setClinicIds(ids); setHomeId(u.home_clinic ? String(u.home_clinic) : (ids[0] ? String(ids[0]) : ''))
  }
  const toggleClinic = (id) => setClinicIds((prev) => prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id])

  const save = async () => {
    if (clinicIds.length && homeId && !clinicIds.includes(Number(homeId))) {
      toast.error('Cơ sở chính phải nằm trong các cơ sở đã gán'); return
    }
    setSaving(true)
    try {
      await updateUser(editing.id, { role, clinic_ids: clinicIds, home_clinic: homeId ? Number(homeId) : null })
      toast.success('Đã lưu phân quyền')
      setEditing(null); load()
    } catch (e) {
      const d = e?.response?.data
      toast.error(typeof d === 'object' && d ? Object.values(d).flat().join(' ') : 'Lưu thất bại')
    } finally { setSaving(false) }
  }

  const roleLabel = (v) => roles.find((r) => r.value === v)?.label || v

  return (
    <div>
      <div style={{ marginBottom: 14 }}>
        <h2 style={{ fontSize: 16, fontWeight: 700, color: '#0f2044' }}>Người dùng và cơ sở</h2>
        <p style={{ fontSize: 12.5, color: '#64748b', marginTop: 2 }}>Mỗi người thuộc một vai trò và chỉ thấy các cơ sở được gán. Chủ doanh nghiệp thấy mọi cơ sở.</p>
      </div>

      <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 12, overflow: 'hidden' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <thead>
            <tr style={{ background: '#f8fafc', color: '#64748b', fontSize: 11, fontWeight: 600 }}>
              <th style={{ textAlign: 'left', padding: '10px 12px' }}>Nhân sự</th>
              <th style={{ textAlign: 'left', padding: '10px 12px' }}>Vai trò</th>
              <th style={{ textAlign: 'left', padding: '10px 12px' }}>Cơ sở được phép</th>
              <th style={{ padding: '10px 12px' }}></th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan={4} style={{ padding: 24, textAlign: 'center', color: '#94a3b8' }}>Đang tải…</td></tr>
            ) : users.map((u) => (
              <tr key={u.id} style={{ borderTop: '1px solid #f1f5f9', opacity: u.is_active ? 1 : .5 }}>
                <td style={{ padding: '9px 12px' }}>
                  <div style={{ fontWeight: 600, color: '#0f2044' }}>{u.display_name}</div>
                  <div style={{ fontSize: 11.5, color: '#94a3b8' }}>{u.email}</div>
                </td>
                <td style={{ padding: '9px 12px', color: '#334155' }}>{roleLabel(u.role_key)}</td>
                <td style={{ padding: '9px 12px' }}>
                  {u.role === 'CHU_DN'
                    ? <span style={{ fontSize: 12, color: '#6d28d9', fontWeight: 600 }}>Tất cả cơ sở</span>
                    : (u.assigned_clinics && u.assigned_clinics.length
                        ? <div style={{ display: 'flex', gap: 5, flexWrap: 'wrap' }}>{u.assigned_clinics.map((c) => (
                            <span key={c.id} style={{ fontSize: 11.5, background: '#f1f5f9', borderRadius: 99, padding: '2px 9px', color: '#475569' }}>
                              {c.name}{u.home_clinic === c.id ? ' ·Chính' : ''}</span>))}</div>
                        : <span style={{ color: '#cbd5e1' }}>Chưa gán</span>)}
                </td>
                <td style={{ padding: '9px 12px', textAlign: 'right' }}>
                  {(isOwner || u.role !== 'CHU_DN') && <button onClick={() => open(u)} title="Sửa" style={{ border: '1px solid #dde3ef', background: '#fff', borderRadius: 7, padding: '4px 8px', cursor: 'pointer', color: '#334155' }}>
                    <IconPencil size={15} />
                  </button>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {editing && (
        <div onMouseDown={() => setEditing(null)} style={{ position: 'fixed', inset: 0, background: 'rgba(15,32,68,.35)', zIndex: 1000, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
          <div onMouseDown={(e) => e.stopPropagation()} style={{ background: '#fff', borderRadius: 14, width: 440, maxWidth: '100%', padding: 20, maxHeight: '90vh', overflowY: 'auto' }}>
            <h3 style={{ fontSize: 16, fontWeight: 700, color: '#0f2044' }}>{editing.display_name}</h3>
            <p style={{ fontSize: 12, color: '#94a3b8', marginBottom: 14 }}>{editing.email}</p>
            <div style={{ display: 'grid', gap: 14 }}>
              <div><label style={lbl}>Vai trò</label>
                <select style={inp} value={role} onChange={(e) => setRole(e.target.value)}>
                  {roles.filter((r) => isOwner || r.value !== 'CHU_DN').map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
                </select>
              </div>
              {role === 'CHU_DN' ? (
                <div style={{ fontSize: 12.5, color: '#6d28d9', background: '#f5f3ff', borderRadius: 8, padding: '10px 12px' }}>
                  Vai trò này thấy <b>tất cả cơ sở</b> — không cần gán riêng.
                </div>
              ) : (
                <>
                  <div><label style={lbl}>Cơ sở được phép</label>
                    <div style={{ display: 'grid', gap: 6, border: '1px solid #eef1f6', borderRadius: 8, padding: 10 }}>
                      {clinics.map((c) => (
                        <label key={c.id} style={{ display: 'flex', alignItems: 'center', gap: 8, fontSize: 13, cursor: 'pointer' }}>
                          <input type="checkbox" checked={clinicIds.includes(c.id)} onChange={() => toggleClinic(c.id)} />
                          {c.name} <span style={{ color: '#94a3b8', fontSize: 11 }}>{c.code}</span>
                        </label>
                      ))}
                    </div>
                  </div>
                  <div><label style={lbl}>Cơ sở chính</label>
                    <select style={inp} value={homeId} onChange={(e) => setHomeId(e.target.value)}>
                      <option value="">— Chọn —</option>
                      {clinics.filter((c) => clinicIds.includes(c.id)).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
                    </select>
                    <p style={{ fontSize: 11.5, color: '#94a3b8', marginTop: 4 }}>Phải nằm trong các cơ sở đã gán.</p>
                  </div>
                </>
              )}
            </div>
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 8, marginTop: 18 }}>
              <button onClick={() => setEditing(null)} style={{ border: '1px solid #dde3ef', background: '#fff', borderRadius: 8, padding: '8px 14px', fontSize: 13, cursor: 'pointer' }}>Hủy</button>
              <button onClick={save} disabled={saving} style={{ border: 'none', background: '#6d28d9', color: '#fff', borderRadius: 8, padding: '8px 16px', fontSize: 13, fontWeight: 600, cursor: 'pointer', opacity: saving ? .6 : 1 }}>{saving ? 'Đang lưu…' : 'Lưu'}</button>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
