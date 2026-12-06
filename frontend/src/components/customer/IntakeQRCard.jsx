import { useState, useEffect, useCallback } from 'react'
import { QRCodeSVG } from 'qrcode.react'
import toast from 'react-hot-toast'
import { createIntake, listIntake } from '../../api/intake'

const ACCENT = '#6d28d9'
const LANGS = [['vi', 'Tiếng Việt'], ['en', 'English'], ['ko', '한국어']]

function fmtDT(s) {
  if (!s) return '—'
  return new Date(s).toLocaleString('vi', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function linkOf(f) {
  return `${window.location.origin}/intake?token=${f.token}&lang=${f.lang || 'vi'}`
}

const TIEN_SU_LABEL = {
  benh_da: 'Bệnh da', tim_mach: 'Tăng huyết áp, tim mạch', tao_nhip: 'Máy tạo nhịp, stent',
  tham_my: 'Phẫu thuật thẩm mỹ', dai_thao_duong: 'Đái tháo đường',
  di_ung_thuoc_te: 'Dị ứng thuốc tê', mang_thai: 'Đang mang thai',
}

function Pill({ children, tone }) {
  const m = { green: ['#dcfce7', '#15803d'], amber: ['#fef3c7', '#92400e'], gray: ['#f1f5f9', '#64748b'], red: ['#fef2f2', '#dc2626'] }[tone] ?? ['#f1f5f9', '#64748b']
  return <span style={{ fontSize: 10.5, fontWeight: 700, borderRadius: 99, padding: '2px 9px', background: m[0], color: m[1] }}>{children}</span>
}

const viewOverlay = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 130, padding: 16 }

function Row({ k, v }) {
  if (v == null || v === '') return null
  return (
    <div style={{ display: 'flex', gap: 8, padding: '6px 0', borderBottom: '1px solid #f1f5f9' }}>
      <span style={{ fontSize: 12, color: '#6b7280', minWidth: 150, flexShrink: 0 }}>{k}</span>
      <span style={{ fontSize: 12.5, color: '#111827' }}>{v}</span>
    </div>
  )
}

function ViewForm({ form, onClose }) {
  const d = form.data || {}
  const ts = d.tien_su || {}
  const tsCo = Object.entries(ts).filter(([, v]) => v === 'co').map(([k]) => TIEN_SU_LABEL[k] || k)
  return (
    <div style={viewOverlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div style={{ background: '#fff', borderRadius: 12, width: '100%', maxWidth: 480, maxHeight: '86vh', overflowY: 'auto', boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', borderBottom: '1px solid #f1f5f9', position: 'sticky', top: 0, background: '#fff' }}>
          <b style={{ fontSize: 15 }}>📋 Phiếu tự khai của khách</b>
          <button onClick={onClose} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af', fontSize: 18 }}>✕</button>
        </div>
        <div style={{ padding: '10px 18px 18px' }}>
          <p style={{ fontSize: 11.5, color: '#15803d', fontWeight: 600, margin: '4px 0 10px' }}>Đã khai lúc {fmtDT(form.submitted_at)}</p>
          <Row k="Họ và tên" v={d.full_name} />
          <Row k="Ngày sinh" v={d.dob} />
          <Row k="Giới tính" v={d.gender === 'M' ? 'Nam' : d.gender === 'F' ? 'Nữ' : d.gender} />
          <Row k="Quốc tịch" v={d.quoc_tich} />
          <Row k="Dân tộc" v={d.dan_toc} />
          <Row k="Số căn cước" v={d.so_giay_to} />
          <Row k="Số điện thoại" v={d.phone} />
          <Row k="Nghề nghiệp" v={d.nghe_nghiep} />
          <Row k="Nơi làm việc" v={d.noi_lam_viec} />
          <Row k="Địa chỉ" v={[d.so_nha, d.duong, d.phuong_xa, d.province].filter(Boolean).join(', ')} />
          <Row k="Người thân" v={[d.nguoi_than_ten, d.nguoi_than_quan_he, d.nguoi_than_sdt].filter(Boolean).join(' · ')} />
          <div style={{ marginTop: 12 }}>
            <p style={{ fontSize: 12.5, fontWeight: 700, color: '#374151', margin: '0 0 6px' }}>Tiền sử bệnh lý</p>
            {tsCo.length ? (
              <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap' }}>
                {tsCo.map(t => <Pill key={t} tone="red">{t}</Pill>)}
              </div>
            ) : <p style={{ fontSize: 12, color: '#94a3b8', margin: 0 }}>Không khai bệnh nào</p>}
          </div>
          {d.benh_khac && <div style={{ marginTop: 10 }}><p style={{ fontSize: 12, color: '#6b7280', margin: '0 0 3px' }}>Bệnh lý khác</p><p style={{ fontSize: 12.5, margin: 0 }}>{d.benh_khac}</p></div>}
          {d.di_ung && <div style={{ marginTop: 10 }}><p style={{ fontSize: 12, color: '#6b7280', margin: '0 0 3px' }}>Dị ứng</p><p style={{ fontSize: 12.5, color: '#dc2626', margin: 0 }}>{d.di_ung}</p></div>}
          <p style={{ fontSize: 11, color: '#94a3b8', margin: '14px 0 0' }}>✓ Khách đã đồng ý xử lý dữ liệu cá nhân.</p>
        </div>
      </div>
    </div>
  )
}

function CardContent({ customerId }) {
  const [forms, setForms] = useState([])
  const [loading, setLoading] = useState(false)
  const [lang, setLang] = useState('vi')
  const [creating, setCreating] = useState(false)
  const [showQR, setShowQR] = useState(false)
  const [view, setView] = useState(null)

  const load = useCallback(async () => {
    if (!customerId) return
    setLoading(true)
    try {
      const r = await listIntake(customerId)
      setForms(r.data?.results ?? r.data ?? [])
    } catch { } finally { setLoading(false) }
  }, [customerId])

  useEffect(() => { load() }, [load])

  const create = async () => {
    setCreating(true)
    try {
      const r = await createIntake(customerId, lang)
      setForms(p => [r.data, ...p])
      setShowQR(true)
      toast.success('Đã tạo link tự khai')
    } catch {
      toast.error('Lỗi tạo link')
    } finally {
      setCreating(false)
    }
  }

  const latest = forms[0] ?? null

  const LangSelect = () => (
    <select
      value={lang}
      onChange={e => setLang(e.target.value)}
      style={{ padding: '5px 8px', borderRadius: 6, border: '1px solid #dde3ef', fontSize: 12, background: '#fff', fontFamily: 'inherit', cursor: 'pointer' }}
    >
      {LANGS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
    </select>
  )

  const BtnCreate = ({ label }) => (
    <button
      onClick={create}
      disabled={creating}
      style={{ padding: '6px 12px', borderRadius: 7, border: 'none', background: ACCENT, color: '#fff', fontSize: 12, fontWeight: 600, cursor: creating ? 'not-allowed' : 'pointer', fontFamily: 'inherit', opacity: creating ? 0.7 : 1 }}
    >
      {creating ? 'Đang tạo…' : label}
    </button>
  )

  const BtnCreateOutline = ({ label }) => (
    <button
      onClick={create}
      disabled={creating}
      style={{ padding: '5px 11px', borderRadius: 7, border: `1px solid ${ACCENT}`, background: '#fff', color: ACCENT, fontSize: 12, fontWeight: 600, cursor: creating ? 'not-allowed' : 'pointer', fontFamily: 'inherit', opacity: creating ? 0.7 : 1 }}
    >
      {creating ? 'Đang tạo…' : label}
    </button>
  )

  if (loading) {
    return <p style={{ fontSize: 12, color: '#94a3b8', margin: 0, padding: '8px 0' }}>Đang tải...</p>
  }

  /* Chưa có phiếu nào */
  if (!latest) {
    return (
      <div>
        <p style={{ fontSize: 12, color: '#64748b', margin: '0 0 10px', lineHeight: 1.6 }}>
          Chưa có mã. Tạo mã để khách quét và tự điền thông tin trên điện thoại.
        </p>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <LangSelect />
          <BtnCreate label="➕ Tạo QR" />
        </div>
      </div>
    )
  }

  /* Đã khai xong */
  if (latest.status === 'submitted') {
    return (
      <div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
          <Pill tone="green">✓ Đã khai</Pill>
          <span style={{ fontSize: 11, color: '#64748b' }}>lúc {fmtDT(latest.submitted_at)}</span>
        </div>
        <button
          onClick={() => setView(latest)}
          style={{ padding: '5px 11px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', marginBottom: 10 }}
        >
          👁️ Xem phiếu →
        </button>
        <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: 10, display: 'flex', gap: 8, alignItems: 'center' }}>
          <LangSelect />
          <BtnCreateOutline label="➕ Tạo phiếu mới" />
        </div>
        {view && <ViewForm form={view} onClose={() => setView(null)} />}
      </div>
    )
  }

  /* Hết hạn */
  if (latest.expired === true) {
    return (
      <div>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 10 }}>
          <Pill tone="red">Hết hạn</Pill>
        </div>
        <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
          <LangSelect />
          <BtnCreate label="➕ Tạo QR mới" />
        </div>
      </div>
    )
  }

  /* Chờ khai — chưa hết hạn */
  const link = linkOf(latest)
  return (
    <div>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 6 }}>
        <Pill tone="amber">Chờ khai</Pill>
        <span style={{ fontSize: 11, color: '#64748b' }}>Hạn {fmtDT(latest.expires_at)}</span>
      </div>
      <button
        onClick={() => setShowQR(v => !v)}
        style={{ padding: '5px 11px', borderRadius: 7, border: '1px solid #dde3ef', background: '#f8fafc', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', marginBottom: 10 }}
      >
        🔳 {showQR ? 'Ẩn mã' : 'Hiện mã QR'}
      </button>

      {showQR && (
        <div style={{ marginBottom: 10 }}>
          <div style={{ display: 'flex', justifyContent: 'center', marginBottom: 10 }}>
            <div style={{ padding: 12, background: '#fff', border: '1px solid #e8ebf2', borderRadius: 12 }}>
              <QRCodeSVG value={link} size={150} level="M" />
            </div>
          </div>
          <div style={{ display: 'flex', gap: 6, alignItems: 'center' }}>
            <input
              readOnly
              value={link}
              onFocus={e => e.target.select()}
              style={{ flex: 1, border: '1px solid #dde3ef', borderRadius: 6, padding: '6px 8px', fontSize: 11, fontFamily: 'inherit', background: '#f8fafc', color: '#374151', minWidth: 0, outline: 'none' }}
            />
            <button
              onClick={() => {
                navigator.clipboard?.writeText(link)
                  .then(() => toast.success('Đã sao chép link'))
                  .catch(() => toast.error('Không sao chép được'))
              }}
              style={{ padding: '6px 10px', borderRadius: 6, border: '1px solid #dde3ef', background: '#fff', fontSize: 11, cursor: 'pointer', fontFamily: 'inherit', whiteSpace: 'nowrap' }}
            >
              Sao chép
            </button>
          </div>
        </div>
      )}
    </div>
  )
}

export default function IntakeQRCard({ customerId, asModal = false, onClose }) {
  const card = (
    <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: '12px 14px' }}>
      <p style={{ fontWeight: 700, fontSize: 13, color: '#0f2044', margin: '0 0 10px' }}>📋 Phiếu tự khai (QR)</p>
      <CardContent customerId={customerId} />
    </div>
  )

  if (!asModal) return card

  return (
    <div
      style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', zIndex: 130, display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16 }}
      onClick={e => e.target === e.currentTarget && onClose?.()}
    >
      <div style={{ background: '#fff', borderRadius: 12, padding: 18, width: '100%', maxWidth: 440, boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', marginBottom: 14 }}>
          <b style={{ fontSize: 15, color: '#0f2044' }}>📋 Phiếu tự khai (QR)</b>
          <button onClick={onClose} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af', fontSize: 20, lineHeight: 1 }}>✕</button>
        </div>
        <CardContent customerId={customerId} />
      </div>
    </div>
  )
}
