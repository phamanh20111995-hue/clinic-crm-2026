import { useState } from 'react'
import { IconX } from '@tabler/icons-react'
import { createCustomer } from '../../../api/letan'
import { DAN_TOC, QUOC_TICH, TINH_TP } from '../../../utils/vnData'
import toast from 'react-hot-toast'

// + Khach moi day du (y het Qub-X). Nguon mac dinh = walkin (khach vang lai).
const BD = '#dde3ef'
const VIOLET = '#6d28d9'
const SOURCES = [
  ['walkin', 'Khách vãng lai (Walk-in)'], ['gioi_thieu', 'Giới thiệu'],
  ['facebook', 'Facebook'], ['tiktok', 'TikTok'], ['zalo', 'Zalo'],
  ['google', 'Google/Maps'], ['instagram', 'Instagram'], ['khac', 'Không xác định'],
]
const GIAYTO = [['', '—'], ['cccd', 'CCCD'], ['ho_chieu', 'Hộ chiếu']]

const lbl = { fontSize: 11.5, fontWeight: 600, color: '#475569', display: 'block', marginBottom: 5 }
const inp = { width: '100%', border: `1px solid ${BD}`, borderRadius: 9, padding: '9px 11px', fontSize: 13, boxSizing: 'border-box', outline: 'none', fontFamily: 'inherit', background: '#fff' }
const sec = { fontSize: 12, fontWeight: 700, color: '#334155', display: 'flex', alignItems: 'center', gap: 7, marginTop: 4 }
const g2 = { display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }

function Field({ label, req, children }) {
  return <div><label style={lbl}>{label}{req && <span style={{ color: '#e11d48' }}> *</span>}</label>{children}</div>
}

export default function AddCustomerModal({ prefillPhone = '', onClose, onCreated }) {
  const [f, setF] = useState({
    full_name: '', phone: prefillPhone || '', gender: '', dob: '', email: '', source: 'walkin',
    quoc_tich: '', dan_toc: '', loai_giay_to: '', so_giay_to: '', nghe_nghiep: '', noi_lam_viec: '',
    province: '', phuong_xa: '', so_nha: '', duong: '',
  })
  const [saving, setSaving] = useState(false)
  const set = (k, v) => setF(s => ({ ...s, [k]: v }))

  const submit = async () => {
    if (!f.full_name.trim()) { toast.error('Nhập họ tên'); return }
    if (!f.phone.trim()) { toast.error('Nhập số điện thoại'); return }
    setSaving(true)
    try {
      const payload = { ...f }
      Object.keys(payload).forEach(k => { if (payload[k] === '') delete payload[k] })
      payload.full_name = f.full_name.trim()
      payload.phone = f.phone.trim()
      payload.source = f.source || 'walkin'
      const { data } = await createCustomer(payload)
      toast.success(`Đã tạo khách ${data.full_name}`)
      onCreated?.(data)
    } catch (err) {
      toast.error(err.response?.data?.phone?.[0] ?? err.response?.data?.detail ?? 'Lỗi tạo khách')
    } finally { setSaving(false) }
  }

  return (
    <div onClick={e => e.target === e.currentTarget && onClose()}
      style={{ position: 'fixed', inset: 0, background: 'rgba(15,23,42,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1100, padding: 16 }}>
      <div style={{ background: '#fff', borderRadius: 14, width: '100%', maxWidth: 560, maxHeight: '92vh', overflowY: 'auto', boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'center', padding: '14px 18px', borderBottom: '1px solid #f1f5f9' }}>
          <span style={{ fontWeight: 700, fontSize: 15 }}>Thêm khách hàng</span>
          <button onClick={onClose} style={{ marginLeft: 'auto', border: 'none', background: 'none', cursor: 'pointer', color: '#94a3b8' }}><IconX size={20} /></button>
        </div>

        <div style={{ padding: '16px 18px', display: 'flex', flexDirection: 'column', gap: 14 }}>
          <div style={sec}>👤 Thông tin cơ bản</div>
          <Field label="Họ và tên" req><input style={inp} placeholder="Nguyễn Thị A" value={f.full_name} onChange={e => set('full_name', e.target.value)} /></Field>
          <div style={g2}>
            <Field label="Điện thoại" req><input style={inp} placeholder="09xx xxx xxx" value={f.phone} onChange={e => set('phone', e.target.value)} /></Field>
            <Field label="Email"><input style={inp} placeholder="ten@email.com" value={f.email} onChange={e => set('email', e.target.value)} /></Field>
          </div>
          <div style={g2}>
            <Field label="Giới tính">
              <div style={{ display: 'inline-flex', border: `1px solid ${BD}`, borderRadius: 9, overflow: 'hidden' }}>
                {[['', 'Chưa rõ'], ['M', 'Nam'], ['F', 'Nữ']].map(([v, l]) => (
                  <span key={v} onClick={() => set('gender', v)} style={{ padding: '8px 14px', fontSize: 12.5, cursor: 'pointer', background: f.gender === v ? '#0f172a' : '#fff', color: f.gender === v ? '#fff' : '#334155' }}>{l}</span>
                ))}
              </div>
            </Field>
            <Field label="Ngày sinh"><input type="date" style={inp} value={f.dob} onChange={e => set('dob', e.target.value)} /></Field>
          </div>
          <Field label="Nguồn khách">
            <select style={inp} value={f.source} onChange={e => set('source', e.target.value)}>
              {SOURCES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
            </select>
          </Field>

          <div style={sec}>🪪 Giấy tờ &amp; nhân thân</div>
          <div style={g2}>
            <Field label="Quốc tịch">
              <select style={inp} value={f.quoc_tich} onChange={e => set('quoc_tich', e.target.value)}>
                <option value="">— Chọn quốc tịch —</option>
                {QUOC_TICH.map(q => <option key={q} value={q}>{q}</option>)}
              </select>
            </Field>
            <Field label="Dân tộc">
              <select style={inp} value={f.dan_toc} onChange={e => set('dan_toc', e.target.value)}>
                <option value="">— Chọn dân tộc —</option>
                {DAN_TOC.map(d => <option key={d} value={d}>{d}</option>)}
              </select>
            </Field>
          </div>
          <div style={g2}>
            <Field label="Loại giấy tờ">
              <select style={inp} value={f.loai_giay_to} onChange={e => set('loai_giay_to', e.target.value)}>
                {GIAYTO.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
              </select>
            </Field>
            <Field label="Số CCCD / hộ chiếu"><input style={inp} placeholder="12 chữ số" value={f.so_giay_to} onChange={e => set('so_giay_to', e.target.value)} /></Field>
          </div>
          <div style={g2}>
            <Field label="Nghề nghiệp"><input style={inp} placeholder="Vd: nhân viên văn phòng" value={f.nghe_nghiep} onChange={e => set('nghe_nghiep', e.target.value)} /></Field>
            <Field label="Nơi làm việc"><input style={inp} placeholder="Vd: Công ty ABC" value={f.noi_lam_viec} onChange={e => set('noi_lam_viec', e.target.value)} /></Field>
          </div>

          <div style={sec}>📍 Địa chỉ</div>
          <div style={g2}>
            <Field label="Tỉnh / TP">
              <select style={inp} value={f.province} onChange={e => set('province', e.target.value)}>
                <option value="">— Chọn tỉnh/TP —</option>
                {TINH_TP.map(t => <option key={t} value={t}>{t}</option>)}
              </select>
            </Field>
            <Field label="Xã / phường"><input style={inp} placeholder="Nhập xã/phường" value={f.phuong_xa} onChange={e => set('phuong_xa', e.target.value)} /></Field>
          </div>
          <div style={g2}>
            <Field label="Số nhà"><input style={inp} placeholder="19/30B" value={f.so_nha} onChange={e => set('so_nha', e.target.value)} /></Field>
            <Field label="Đường"><input style={inp} placeholder="Bình Thới" value={f.duong} onChange={e => set('duong', e.target.value)} /></Field>
          </div>
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', padding: '13px 18px', borderTop: '1px solid #f1f5f9' }}>
          <span style={{ fontSize: 11, color: '#94a3b8' }}>Lưu → tự chọn khách vào form lịch</span>
          <div>
            <button onClick={onClose} style={{ padding: '9px 18px', borderRadius: 9, border: `1px solid ${BD}`, background: '#fff', fontSize: 13, cursor: 'pointer' }}>Hủy</button>
            <button onClick={submit} disabled={saving} style={{ marginLeft: 8, padding: '9px 20px', borderRadius: 9, border: 'none', background: saving ? '#cbd5e1' : VIOLET, color: '#fff', fontWeight: 600, fontSize: 13, cursor: 'pointer' }}>{saving ? 'Đang lưu...' : 'Lưu'}</button>
          </div>
        </div>
      </div>
    </div>
  )
}
