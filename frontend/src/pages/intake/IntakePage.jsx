import { useState, useEffect } from 'react'
import toast from 'react-hot-toast'
import { getIntake, submitIntake } from '../../api/intake'

const fl  = { display: 'block', fontSize: 12, fontWeight: 600, color: '#374151', margin: '12px 0 5px' }
const inp = { width: '100%', border: '1px solid #dde3ef', borderRadius: 8, padding: '9px 11px', fontSize: 13, fontFamily: 'inherit', outline: 'none', boxSizing: 'border-box', background: '#fff' }
const inpRO = { ...inp, background: '#f8fafc', color: '#64748b' }
const req = { color: '#dc2626', marginLeft: 2 }

const GENDER_OPT = [
  { v: '', l: 'Chưa có' },
  { v: 'M', l: 'Nam' },
  { v: 'F', l: 'Nữ' },
]

const TS_FIELDS = [
  { key: 'ts_benh_da',       label: 'Bệnh da' },
  { key: 'ts_tim_mach',      label: 'Tăng huyết áp, bệnh tim mạch' },
  { key: 'ts_may_tao_nhip',  label: 'Máy tạo nhịp tim, stent' },
  { key: 'ts_pttm',          label: 'Phẫu thuật thẩm mỹ' },
  { key: 'ts_dai_thao_duong',label: 'Đái tháo đường' },
  { key: 'ts_di_ung_te',     label: 'Dị ứng thuốc tê' },
  { key: 'ts_mang_thai',     label: 'Đang mang thai' },
]

function SectionCard({ title, children }) {
  return (
    <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 12, padding: '14px 16px', marginBottom: 14 }}>
      <p style={{ fontWeight: 700, fontSize: 14, color: '#0f2044', margin: '0 0 4px' }}>{title}</p>
      {children}
    </div>
  )
}

function RadioGroup({ value, onChange }) {
  return (
    <div style={{ display: 'flex', gap: 8, marginTop: 2 }}>
      {[{ v: 'khong', l: 'Không' }, { v: 'co', l: 'Có' }].map(opt => (
        <label key={opt.v} style={{ display: 'flex', alignItems: 'center', gap: 5, fontSize: 13, cursor: 'pointer' }}>
          <input type="radio" name={Math.random()} checked={value === opt.v} onChange={() => onChange(opt.v)} />
          {opt.l}
        </label>
      ))}
    </div>
  )
}

export default function IntakePage() {
  const token = new URLSearchParams(window.location.search).get('token')

  const [loading, setLoading]   = useState(true)
  const [error, setError]       = useState(null)
  const [done, setDone]         = useState(false)
  const [clinicName, setClinicName] = useState('Phòng khám Da liễu')

  const [f, setF] = useState({
    full_name: '', dob: '', gender: '', quoc_tich: 'Việt Nam', dan_toc: '',
    so_giay_to: '', phone: '', nghe_nghiep: '', noi_lam_viec: '',
    province: '', phuong_xa: '', so_nha: '', duong: '',
    nguoi_than_ten: '', nguoi_than_quan_he: '', nguoi_than_sdt: '',
    ts_benh_da: '', ts_tim_mach: '', ts_may_tao_nhip: '', ts_pttm: '',
    ts_dai_thao_duong: '', ts_di_ung_te: '', ts_mang_thai: '',
    benh_khac: '', di_ung: '',
  })
  const [consent, setConsent] = useState(false)
  const [submitting, setSubmitting] = useState(false)

  useEffect(() => {
    if (!token) { setError('Không tìm thấy token trong URL.'); setLoading(false); return }
    getIntake(token)
      .then(r => {
        const d = r.data
        if (d.status === 'submitted') { setDone(true); setLoading(false); return }
        if (d.clinic_name) setClinicName(d.clinic_name)
        if (d.prefill) {
          setF(prev => ({
            ...prev,
            full_name: d.prefill.full_name || '',
            phone: d.prefill.phone || '',
          }))
        }
        setLoading(false)
      })
      .catch(err => {
        const s = err.response?.status
        if (s === 404) setError('Link không hợp lệ hoặc đã bị xóa.')
        else if (s === 410) setError('Link đã hết hạn. Vui lòng liên hệ lễ tân để tạo link mới.')
        else setError('Không thể tải phiếu. Vui lòng thử lại.')
        setLoading(false)
      })
  }, [token])

  const set = (key, val) => setF(prev => ({ ...prev, [key]: val }))

  const tsAllFilled = TS_FIELDS.every(t => f[t.key] !== '')
  const canSubmit = f.full_name && f.dob && f.gender && f.quoc_tich &&
    f.province && f.phuong_xa && f.duong && f.phone &&
    tsAllFilled && consent

  const handleSubmit = async () => {
    if (!canSubmit || submitting) return
    setSubmitting(true)
    const { nguoi_than_ten, nguoi_than_quan_he, nguoi_than_sdt, benh_khac, di_ung, ...rest } = f
    const answers = { ...rest, nguoi_than_ten, nguoi_than_quan_he, nguoi_than_sdt, benh_khac, di_ung }
    try {
      await submitIntake(token, { answers, consent: true })
      setDone(true)
    } catch (err) {
      toast.error(err.response?.data?.detail ?? 'Gửi thất bại, vui lòng thử lại.')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) return (
    <div style={{ minHeight: '100vh', background: '#eef1f6', display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#64748b', fontSize: 14 }}>
      Đang tải phiếu...
    </div>
  )

  if (error) return (
    <div style={{ minHeight: '100vh', background: '#eef1f6', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 24 }}>
      <div style={{ background: '#fff', borderRadius: 12, padding: 28, maxWidth: 400, width: '100%', textAlign: 'center', border: '1px solid #dde3ef' }}>
        <div style={{ fontSize: 36, marginBottom: 12 }}>⚠️</div>
        <p style={{ fontWeight: 700, color: '#0f2044', fontSize: 16, margin: '0 0 8px' }}>Không thể mở phiếu</p>
        <p style={{ color: '#64748b', fontSize: 13, margin: 0 }}>{error}</p>
      </div>
    </div>
  )

  if (done) return (
    <div style={{ minHeight: '100vh', background: '#eef1f6', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 24 }}>
      <div style={{ background: '#fff', borderRadius: 12, padding: 28, maxWidth: 400, width: '100%', textAlign: 'center', border: '1px solid #dde3ef' }}>
        <div style={{ fontSize: 48, marginBottom: 12 }}>✅</div>
        <p style={{ fontWeight: 700, color: '#0f2044', fontSize: 17, margin: '0 0 8px' }}>Phiếu đã được gửi</p>
        <p style={{ color: '#64748b', fontSize: 13, margin: 0 }}>Cảm ơn bạn! Thông tin đã được ghi nhận vào hồ sơ.</p>
      </div>
    </div>
  )

  return (
    <div style={{ minHeight: '100vh', background: '#eef1f6', paddingBottom: 80 }}>
      <div style={{ maxWidth: 560, margin: '0 auto', padding: '16px 16px 0' }}>
        {/* Header */}
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 12, padding: '16px 18px', marginBottom: 14, textAlign: 'center' }}>
          <p style={{ fontSize: 13, color: '#6d28d9', fontWeight: 700, margin: '0 0 4px' }}>{clinicName}</p>
          <p style={{ fontSize: 17, fontWeight: 800, color: '#0f2044', margin: '0 0 6px' }}>Phiếu thông tin khách hàng</p>
          <p style={{ fontSize: 12, color: '#64748b', margin: 0 }}>Thông tin dùng để lập hồ sơ khám bệnh của bạn.</p>
        </div>

        {/* Cá nhân */}
        <SectionCard title="Thông tin cá nhân">
          <label style={fl}>Họ và tên<span style={req}>*</span></label>
          <input style={inp} value={f.full_name} onChange={e => set('full_name', e.target.value)} placeholder="Ghi đúng như căn cước/hộ chiếu" />

          <label style={fl}>Ngày sinh<span style={req}>*</span></label>
          <input type="date" style={inp} value={f.dob} onChange={e => set('dob', e.target.value)} />

          <label style={fl}>Giới tính<span style={req}>*</span></label>
          <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
            {GENDER_OPT.map(g => (
              <button key={g.v} onClick={() => set('gender', g.v)}
                style={{ padding: '7px 16px', borderRadius: 7, border: `1px solid ${f.gender === g.v ? '#6d28d9' : '#dde3ef'}`, background: f.gender === g.v ? '#6d28d9' : '#fff', color: f.gender === g.v ? '#fff' : '#374151', fontSize: 13, cursor: 'pointer', fontFamily: 'inherit', fontWeight: f.gender === g.v ? 700 : 400 }}>
                {g.l}
              </button>
            ))}
          </div>

          <label style={fl}>Quốc tịch<span style={req}>*</span></label>
          <input style={inp} value={f.quoc_tich} onChange={e => set('quoc_tich', e.target.value)} />

          <label style={fl}>Dân tộc</label>
          <input style={inp} value={f.dan_toc} onChange={e => set('dan_toc', e.target.value)} placeholder="Kinh, Tày, Mường..." />

          <label style={fl}>Số căn cước công dân</label>
          <input style={inp} value={f.so_giay_to} onChange={e => set('so_giay_to', e.target.value.replace(/\D/g, '').slice(0, 12))} placeholder="12 chữ số" inputMode="numeric" />

          <label style={fl}>Số điện thoại<span style={req}>*</span></label>
          <input style={inpRO} value={f.phone} readOnly />

          <label style={fl}>Nghề nghiệp</label>
          <input style={inp} value={f.nghe_nghiep} onChange={e => set('nghe_nghiep', e.target.value)} />

          <label style={fl}>Nơi làm việc</label>
          <input style={inp} value={f.noi_lam_viec} onChange={e => set('noi_lam_viec', e.target.value)} />
        </SectionCard>

        {/* Địa chỉ */}
        <SectionCard title="Địa chỉ thường trú">
          <label style={fl}>Tỉnh / Thành phố<span style={req}>*</span></label>
          <input style={inp} value={f.province} onChange={e => set('province', e.target.value)} />

          <label style={fl}>Xã / Phường<span style={req}>*</span></label>
          <input style={inp} value={f.phuong_xa} onChange={e => set('phuong_xa', e.target.value)} />

          <label style={fl}>Số nhà</label>
          <input style={inp} value={f.so_nha} onChange={e => set('so_nha', e.target.value)} />

          <label style={fl}>Đường<span style={req}>*</span></label>
          <input style={inp} value={f.duong} onChange={e => set('duong', e.target.value)} />
        </SectionCard>

        {/* Người thân */}
        <SectionCard title="Người thân khi cần báo tin">
          <label style={fl}>Họ tên</label>
          <input style={inp} value={f.nguoi_than_ten} onChange={e => set('nguoi_than_ten', e.target.value)} />

          <label style={fl}>Quan hệ với bạn</label>
          <input style={inp} value={f.nguoi_than_quan_he} onChange={e => set('nguoi_than_quan_he', e.target.value)} placeholder="Bố, mẹ, vợ/chồng..." />

          <label style={fl}>Số điện thoại</label>
          <input style={inp} value={f.nguoi_than_sdt} onChange={e => set('nguoi_than_sdt', e.target.value)} inputMode="tel" />
        </SectionCard>

        {/* Tiền sử bệnh lý */}
        <SectionCard title="Tiền sử bệnh lý">
          <p style={{ fontSize: 11, color: '#94a3b8', margin: '0 0 10px' }}>Vui lòng chọn đủ tất cả mục<span style={req}>*</span></p>
          {TS_FIELDS.map(ts => (
            <div key={ts.key} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 0', borderBottom: '1px solid #f1f5f9' }}>
              <span style={{ fontSize: 13, color: '#374151', flex: 1 }}>{ts.label}</span>
              <RadioGroup value={f[ts.key]} onChange={v => set(ts.key, v)} />
            </div>
          ))}

          <label style={{ ...fl, marginTop: 14 }}>Bệnh lý khác</label>
          <textarea style={{ ...inp, height: 72, resize: 'vertical' }} value={f.benh_khac} onChange={e => set('benh_khac', e.target.value)} placeholder="Mô tả nếu có..." />

          <label style={fl}>Dị ứng (thuốc / thức ăn / mỹ phẩm...)</label>
          <textarea style={{ ...inp, height: 72, resize: 'vertical' }} value={f.di_ung} onChange={e => set('di_ung', e.target.value)} placeholder="Thuốc tê, hải sản, mỹ phẩm..." />
        </SectionCard>

        {/* Đồng ý */}
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 12, padding: '14px 16px', marginBottom: 14 }}>
          <label style={{ display: 'flex', alignItems: 'flex-start', gap: 10, cursor: 'pointer', fontSize: 13, color: '#374151', lineHeight: 1.5 }}>
            <input type="checkbox" checked={consent} onChange={e => setConsent(e.target.checked)} style={{ marginTop: 2, flexShrink: 0, width: 16, height: 16 }} />
            Tôi tự nguyện đồng ý để phòng khám thu thập và xử lý dữ liệu cá nhân trong phiếu này nhằm phục vụ việc khám chữa bệnh.
          </label>
        </div>
      </div>

      {/* Nút dính đáy */}
      <div style={{ position: 'fixed', bottom: 0, left: 0, right: 0, background: '#fff', borderTop: '1px solid #dde3ef', padding: '12px 16px', zIndex: 50 }}>
        <div style={{ maxWidth: 560, margin: '0 auto' }}>
          <button
            onClick={handleSubmit}
            disabled={!canSubmit || submitting}
            style={{ width: '100%', padding: '13px', borderRadius: 10, border: 'none', background: canSubmit ? '#6d28d9' : '#d1d5db', color: '#fff', fontSize: 15, fontWeight: 700, cursor: canSubmit ? 'pointer' : 'not-allowed', fontFamily: 'inherit' }}>
            {submitting ? 'Đang gửi...' : 'Gửi thông tin'}
          </button>
        </div>
      </div>
    </div>
  )
}
