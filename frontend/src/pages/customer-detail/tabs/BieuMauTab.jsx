import { useState, useEffect } from 'react'
import toast from 'react-hot-toast'
import { listIntake, getIntakeDetail } from '../../../api/intake'
import QRModal from '../modals/QRModal'

const thS = { padding: '9px 12px', textAlign: 'left', fontSize: 10, fontWeight: 600, color: '#64748b', background: '#f8fafc', borderBottom: '1px solid #eef1f6', whiteSpace: 'nowrap' }
const tdS = { padding: '10px 12px', borderBottom: '1px solid #f1f5f9', whiteSpace: 'nowrap', fontSize: 12 }

function Pill({ children, bg, color }) {
  return <span style={{ fontSize: 10.5, fontWeight: 700, borderRadius: 99, padding: '2px 9px', background: bg, color }}>{children}</span>
}

const TS_LABELS = {
  ts_benh_da: 'Bệnh da',
  ts_tim_mach: 'Tăng huyết áp, tim mạch',
  ts_may_tao_nhip: 'Máy tạo nhịp, stent',
  ts_pttm: 'Phẫu thuật thẩm mỹ',
  ts_dai_thao_duong: 'Đái tháo đường',
  ts_di_ung_te: 'Dị ứng thuốc tê',
  ts_mang_thai: 'Đang mang thai',
}

function DetailModal({ form, onClose }) {
  const a = form.answers || {}
  const fmtDate = (v) => {
    if (!v) return '—'
    const d = new Date(v + 'T00:00:00')
    return d.toLocaleDateString('vi', { day: '2-digit', month: '2-digit', year: 'numeric' })
  }
  const row = (label, val) => val ? (
    <div style={{ display: 'flex', gap: 8, padding: '6px 0', borderBottom: '1px solid #f1f5f9', fontSize: 13 }}>
      <span style={{ width: 160, flexShrink: 0, color: '#64748b', fontSize: 11 }}>{label}</span>
      <span style={{ color: '#0f2044', fontWeight: 600 }}>{val}</span>
    </div>
  ) : null

  const overlay = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 200, padding: 16 }

  return (
    <div style={overlay} onClick={e => e.target === e.currentTarget && onClose()}>
      <div style={{ background: '#fff', borderRadius: 12, width: '100%', maxWidth: 560, maxHeight: '90vh', overflowY: 'auto', boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', borderBottom: '1px solid #f1f5f9', position: 'sticky', top: 0, background: '#fff', zIndex: 1 }}>
          <p style={{ fontWeight: 700, fontSize: 15, margin: 0, color: '#0f2044' }}>Phiếu tự khai</p>
          <div style={{ display: 'flex', gap: 8 }}>
            <button onClick={() => window.print()} style={{ padding: '6px 12px', borderRadius: 7, border: '1px solid #dde3ef', background: '#f8fafc', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit' }}>🖨 In</button>
            <button onClick={onClose} style={{ padding: '6px 12px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit' }}>Đóng</button>
          </div>
        </div>
        <div style={{ padding: '14px 18px' }}>
          {/* Cá nhân */}
          <p style={{ fontWeight: 700, fontSize: 13, color: '#6d28d9', margin: '0 0 8px' }}>Thông tin cá nhân</p>
          {row('Họ và tên', a.full_name)}
          {row('Ngày sinh', fmtDate(a.dob))}
          {row('Giới tính', a.gender === 'M' ? 'Nam' : a.gender === 'F' ? 'Nữ' : a.gender)}
          {row('Quốc tịch', a.quoc_tich)}
          {row('Dân tộc', a.dan_toc)}
          {row('Số CCCD', a.so_giay_to)}
          {row('Điện thoại', a.phone)}
          {row('Nghề nghiệp', a.nghe_nghiep)}
          {row('Nơi làm việc', a.noi_lam_viec)}

          <p style={{ fontWeight: 700, fontSize: 13, color: '#6d28d9', margin: '14px 0 8px' }}>Địa chỉ</p>
          {row('Tỉnh/Thành phố', a.province)}
          {row('Xã/Phường', a.phuong_xa)}
          {row('Số nhà', a.so_nha)}
          {row('Đường', a.duong)}

          <p style={{ fontWeight: 700, fontSize: 13, color: '#6d28d9', margin: '14px 0 8px' }}>Người thân</p>
          {row('Họ tên', a.nguoi_than_ten)}
          {row('Quan hệ', a.nguoi_than_quan_he)}
          {row('Điện thoại', a.nguoi_than_sdt)}

          <p style={{ fontWeight: 700, fontSize: 13, color: '#6d28d9', margin: '14px 0 8px' }}>Tiền sử bệnh lý</p>
          {Object.entries(TS_LABELS).map(([key, label]) => (
            <div key={key} style={{ display: 'flex', gap: 8, padding: '5px 0', borderBottom: '1px solid #f1f5f9', fontSize: 12 }}>
              <span style={{ flex: 1, color: '#374151' }}>{label}</span>
              <span style={{ fontWeight: 700, color: a[key] === 'co' ? '#dc2626' : '#15803d' }}>
                {a[key] === 'co' ? 'Có' : a[key] === 'khong' ? 'Không' : '—'}
              </span>
            </div>
          ))}
          {a.benh_khac && (
            <div style={{ marginTop: 8, fontSize: 12 }}>
              <span style={{ color: '#64748b' }}>Bệnh lý khác: </span>
              <span style={{ color: '#374151' }}>{a.benh_khac}</span>
            </div>
          )}

          <p style={{ fontWeight: 700, fontSize: 13, color: '#6d28d9', margin: '14px 0 8px' }}>Dị ứng</p>
          <p style={{ fontSize: 12, color: '#374151', margin: 0 }}>{a.di_ung || '—'}</p>
        </div>
      </div>
    </div>
  )
}

export default function BieuMauTab({ customer }) {
  const [forms, setForms] = useState([])
  const [loading, setLoading] = useState(false)
  const [showQR, setShowQR] = useState(false)
  const [detail, setDetail] = useState(null)
  const [detailLoading, setDetailLoading] = useState(false)

  const load = async () => {
    if (!customer?.id) return
    setLoading(true)
    try {
      const r = await listIntake(customer.id)
      setForms(r.data ?? [])
    } catch { } finally { setLoading(false) }
  }

  useEffect(() => { load() }, [customer?.id])

  const handleViewDetail = async (id) => {
    setDetailLoading(true)
    try {
      const r = await getIntakeDetail(id)
      setDetail(r.data)
    } catch { toast.error('Không tải được phiếu.') } finally { setDetailLoading(false) }
  }

  const fmtDt = (iso) => {
    if (!iso) return '—'
    const d = new Date(iso)
    return d.toLocaleDateString('vi', { day: '2-digit', month: '2-digit', year: 'numeric' }) + ' ' + d.toLocaleTimeString('vi', { hour: '2-digit', minute: '2-digit' })
  }

  return (
    <div style={{ padding: '14px 0' }}>
      <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden' }}>
        <div style={{ padding: '11px 14px', borderBottom: '1px solid #f1f5f9', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
          <b style={{ fontSize: 13 }}>Phiếu tự khai</b>
          <button
            onClick={() => setShowQR(true)}
            style={{ padding: '6px 14px', borderRadius: 7, border: 'none', background: '#6d28d9', color: '#fff', fontSize: 12, fontWeight: 600, cursor: 'pointer', fontFamily: 'inherit' }}>
            ➕ Tạo QR tự khai
          </button>
        </div>
        <div style={{ overflowX: 'auto' }}>
          {loading ? (
            <div style={{ padding: 24, textAlign: 'center', color: '#9ca3af', fontSize: 12 }}>Đang tải...</div>
          ) : forms.length === 0 ? (
            <div style={{ padding: 32, textAlign: 'center', color: '#94a3b8', fontSize: 13 }}>
              <div style={{ fontSize: 28, marginBottom: 8 }}>📋</div>
              Chưa có phiếu tự khai nào.
            </div>
          ) : (
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead>
                <tr>
                  <th style={thS}>Ngày tạo</th>
                  <th style={thS}>Ngôn ngữ</th>
                  <th style={thS}>Trạng thái</th>
                  <th style={thS}>Ngày khai</th>
                  <th style={thS}></th>
                </tr>
              </thead>
              <tbody>
                {forms.map(form => (
                  <tr key={form.id}
                    style={{ borderBottom: '1px solid #f1f5f9' }}
                    onMouseEnter={e => e.currentTarget.style.background = '#f0f9ff'}
                    onMouseLeave={e => e.currentTarget.style.background = ''}>
                    <td style={tdS}>{fmtDt(form.created_at)}</td>
                    <td style={tdS}>{form.language === 'vi' ? 'Tiếng Việt' : form.language}</td>
                    <td style={tdS}>
                      {form.status === 'submitted'
                        ? <Pill bg="#dcfce7" color="#15803d">Đã khai</Pill>
                        : <Pill bg="#f1f5f9" color="#64748b">Chờ khai</Pill>}
                    </td>
                    <td style={tdS}>{form.submitted_at ? fmtDt(form.submitted_at) : '—'}</td>
                    <td style={tdS}>
                      {form.status === 'submitted' && (
                        <button
                          onClick={() => handleViewDetail(form.id)}
                          disabled={detailLoading}
                          style={{ padding: '4px 10px', borderRadius: 6, border: '1px solid #dde3ef', background: '#fff', fontSize: 11, cursor: 'pointer', fontFamily: 'inherit' }}>
                          Xem phiếu
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      </div>

      {showQR && (
        <QRModal
          customer={customer}
          onClose={() => setShowQR(false)}
          onCreated={load}
        />
      )}

      {detail && (
        <DetailModal form={detail} onClose={() => setDetail(null)} />
      )}
    </div>
  )
}
