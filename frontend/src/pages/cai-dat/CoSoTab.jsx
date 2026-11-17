import { useState, useEffect, Fragment } from 'react'
import toast from 'react-hot-toast'
import { IconPlus, IconPencil, IconChevronRight, IconChevronDown } from '@tabler/icons-react'
import { getClinics, createClinic, updateClinic } from '../../api/clinics'
import TangPhongPanel from './TangPhongPanel'

const REGIONS = [
  { value: '', label: '— Vùng —' },
  { value: 'mien_bac', label: 'Miền Bắc' },
  { value: 'mien_trung', label: 'Miền Trung' },
  { value: 'mien_nam', label: 'Miền Nam' },
]
const EMPTY = { name: '', code: '', province: '', region: '', phone: '', address: '', is_main: false, status: 'open', is_active: true }
const inp = { width: '100%', padding: '8px 10px', border: '1px solid #dde3ef', borderRadius: 8, fontSize: 13, fontFamily: 'inherit' }
const lbl = { fontSize: 12, color: '#64748b', fontWeight: 600, display: 'block', marginBottom: 4 }

export default function CoSoTab() {
  const [list, setList] = useState([])
  const [loading, setLoading] = useState(true)
  const [editing, setEditing] = useState(null)
  const [form, setForm] = useState(EMPTY)
  const [saving, setSaving] = useState(false)
  const [expanded, setExpanded] = useState(null)

  const load = () => {
    setLoading(true)
    getClinics().then(({ data }) => setList(Array.isArray(data) ? data : (data.results || []))).finally(() => setLoading(false))
  }
  useEffect(load, [])

  const openNew = () => { setForm(EMPTY); setEditing({}) }
  const openEdit = (c) => { setForm({ ...EMPTY, ...c }); setEditing(c) }
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }))

  const save = async () => {
    if (!form.name.trim() || !form.code.trim()) { toast.error('Cần nhập Tên và Mã cơ sở'); return }
    setSaving(true)
    try {
      const p = { name: form.name, code: form.code, province: form.province, region: form.region,
        phone: form.phone, address: form.address, is_main: form.is_main, status: form.status, is_active: form.is_active }
      if (editing.id) await updateClinic(editing.id, p)
      else await createClinic(p)
      toast.success(editing.id ? 'Đã lưu cơ sở' : 'Đã thêm cơ sở')
      setEditing(null); load()
    } catch (e) {
      const d = e?.response?.data
      toast.error(typeof d === 'object' && d ? Object.values(d).flat().join(' ') : 'Lưu thất bại')
    } finally { setSaving(false) }
  }

  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', marginBottom: 14 }}>
        <div>
          <h2 style={{ fontSize: 16, fontWeight: 700, color: '#0f2044' }}>Thương hiệu & Cơ sở</h2>
          <p style={{ fontSize: 12.5, color: '#64748b', marginTop: 2 }}>Thêm / sửa cơ sở. Thêm cơ sở mới chỉ cần bấm nút — không cần lập trình.</p>
        </div>
        <button onClick={openNew} style={{ marginLeft: 'auto', display: 'inline-flex', alignItems: 'center', gap: 6,
          background: '#6d28d9', color: '#fff', border: 'none', borderRadius: 8, padding: '8px 14px', fontSize: 13, fontWeight: 600, cursor: 'pointer' }}>
          <IconPlus size={16} /> Thêm chi nhánh
        </button>
      </div>

      <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 12, overflow: 'hidden' }}>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 13 }}>
          <thead>
            <tr style={{ background: '#f8fafc', color: '#64748b', fontSize: 11, fontWeight: 600 }}>
              <th style={{ textAlign: 'left', padding: '10px 12px' }}>Tên cơ sở</th>
              <th style={{ textAlign: 'left', padding: '10px 12px' }}>Mã</th>
              <th style={{ textAlign: 'left', padding: '10px 12px' }}>Tỉnh/thành</th>
              <th style={{ textAlign: 'center', padding: '10px 12px' }}>Chính</th>
              <th style={{ textAlign: 'center', padding: '10px 12px' }}>Trạng thái</th>
              <th style={{ padding: '10px 12px' }}></th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr><td colSpan={6} style={{ padding: 24, textAlign: 'center', color: '#94a3b8' }}>Đang tải…</td></tr>
            ) : list.length === 0 ? (
              <tr><td colSpan={6} style={{ padding: 24, textAlign: 'center', color: '#94a3b8' }}>Chưa có cơ sở.</td></tr>
            ) : list.map((c) => (
              <Fragment key={c.id}>
              <tr style={{ borderTop: '1px solid #f1f5f9' }}>
                <td style={{ padding: '9px 12px', fontWeight: 600, color: '#0f2044' }}>
                  <button onClick={() => setExpanded(expanded === c.id ? null : c.id)} title="Tầng / phòng / máy"
                    style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#94a3b8', verticalAlign: 'middle', marginRight: 4 }}>
                    {expanded === c.id ? <IconChevronDown size={15} /> : <IconChevronRight size={15} />}
                  </button>
                  {c.name}
                </td>
                <td style={{ padding: '9px 12px', color: '#64748b' }}>{c.code || '—'}</td>
                <td style={{ padding: '9px 12px', color: '#64748b' }}>{c.province || '—'}</td>
                <td style={{ padding: '9px 12px', textAlign: 'center' }}>{c.is_main ? '★' : ''}</td>
                <td style={{ padding: '9px 12px', textAlign: 'center' }}>
                  <span style={{ fontSize: 11, fontWeight: 600, borderRadius: 99, padding: '2px 9px',
                    background: c.status === 'open' ? '#ecfdf5' : '#fef2f2', color: c.status === 'open' ? '#047857' : '#b91c1c' }}>
                    {c.status === 'open' ? 'Đang mở' : 'Đã đóng'}
                  </span>
                </td>
                <td style={{ padding: '9px 12px', textAlign: 'right' }}>
                  <button onClick={() => openEdit(c)} title="Sửa" style={{ border: '1px solid #dde3ef', background: '#fff', borderRadius: 7, padding: '4px 8px', cursor: 'pointer', color: '#334155' }}>
                    <IconPencil size={15} />
                  </button>
                </td>
              </tr>
              {expanded === c.id && (
                <tr><td colSpan={6} style={{ padding: 0, background: '#f8fafc', borderTop: '1px solid #eef1f6' }}>
                  <TangPhongPanel clinicId={c.id} />
                </td></tr>
              )}
              </Fragment>
            ))}
          </tbody>
        </table>
      </div>

      {editing && (
        <div onMouseDown={() => setEditing(null)} style={{ position: 'fixed', inset: 0, background: 'rgba(15,32,68,.35)', zIndex: 1000, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}>
          <div onMouseDown={(e) => e.stopPropagation()} style={{ background: '#fff', borderRadius: 14, width: 460, maxWidth: '100%', padding: 20, maxHeight: '90vh', overflowY: 'auto' }}>
            <h3 style={{ fontSize: 16, fontWeight: 700, color: '#0f2044', marginBottom: 14 }}>{editing.id ? 'Sửa cơ sở' : 'Thêm chi nhánh'}</h3>
            <div style={{ display: 'grid', gap: 12 }}>
              <div><label style={lbl}>Tên cơ sở *</label><input style={inp} value={form.name} onChange={(e) => set('name', e.target.value)} placeholder="VD: RIO Hải Phòng" /></div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                <div><label style={lbl}>Mã cơ sở * {editing.id && <span style={{ color: '#94a3b8' }}>(không đổi)</span>}</label>
                  <input style={{ ...inp, background: editing.id ? '#f1f5f9' : '#fff' }} value={form.code} disabled={!!editing.id} onChange={(e) => set('code', e.target.value.toUpperCase())} placeholder="RIOHP" /></div>
                <div><label style={lbl}>Tỉnh/thành</label><input style={inp} value={form.province} onChange={(e) => set('province', e.target.value)} /></div>
              </div>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
                <div><label style={lbl}>Vùng</label><select style={inp} value={form.region} onChange={(e) => set('region', e.target.value)}>{REGIONS.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}</select></div>
                <div><label style={lbl}>Điện thoại</label><input style={inp} value={form.phone} onChange={(e) => set('phone', e.target.value)} /></div>
              </div>
              <div><label style={lbl}>Địa chỉ</label><input style={inp} value={form.address} onChange={(e) => set('address', e.target.value)} /></div>
              <div style={{ display: 'flex', gap: 18, alignItems: 'center' }}>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, cursor: 'pointer' }}>
                  <input type="checkbox" checked={form.is_main} onChange={(e) => set('is_main', e.target.checked)} /> Cơ sở chính</label>
                <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 13, cursor: 'pointer' }}>
                  <input type="checkbox" checked={form.status === 'open'} onChange={(e) => set('status', e.target.checked ? 'open' : 'closed')} /> Đang mở</label>
              </div>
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
