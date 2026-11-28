import { useState, useEffect } from 'react'
import { IconX } from '@tabler/icons-react'
import { QRCodeCanvas } from 'qrcode.react'
import toast from 'react-hot-toast'
import { createIntake } from '../../../api/intake'

const overlay = { position: 'fixed', inset: 0, background: 'rgba(0,0,0,.45)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 200, padding: 16 }

function fmtExpiry(iso) {
  if (!iso) return ''
  const d = new Date(iso)
  const dd = String(d.getDate()).padStart(2, '0')
  const mm = String(d.getMonth() + 1).padStart(2, '0')
  const hh = String(d.getHours()).padStart(2, '0')
  const mi = String(d.getMinutes()).padStart(2, '0')
  return `${dd}/${mm} ${hh}:${mi}`
}

export default function QRModal({ customer, onClose, onCreated }) {
  const [link, setLink] = useState(null)
  const [expiresAt, setExpiresAt] = useState(null)
  const [creating, setCreating] = useState(true)
  const [fullscreen, setFullscreen] = useState(false)

  useEffect(() => {
    createIntake(customer.id, 'vi')
      .then(r => {
        const token = r.data.token
        const url = window.location.origin + '/intake?token=' + token + '&lang=vi'
        setLink(url)
        setExpiresAt(r.data.expires_at)
        onCreated?.()
      })
      .catch(() => {
        toast.error('Không tạo được QR, vui lòng thử lại.')
        onClose()
      })
      .finally(() => setCreating(false))
  }, [])

  const copyLink = () => {
    if (!link) return
    navigator.clipboard.writeText(link)
      .then(() => toast.success('Đã sao chép link'))
      .catch(() => toast.error('Không sao chép được'))
  }

  return (
    <>
      <div style={overlay} onClick={e => e.target === e.currentTarget && onClose()}>
        <div style={{ background: '#fff', borderRadius: 12, width: '100%', maxWidth: 420, boxShadow: '0 20px 60px rgba(0,0,0,.2)' }}>
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', borderBottom: '1px solid #f1f5f9' }}>
            <p style={{ fontWeight: 700, fontSize: 15, margin: 0, color: '#0f2044' }}>QR tự khai — {customer.full_name}</p>
            <button onClick={onClose} style={{ border: 'none', background: 'none', cursor: 'pointer', color: '#9ca3af' }}><IconX size={20} /></button>
          </div>

          <div style={{ padding: '20px 18px' }}>
            {creating ? (
              <div style={{ textAlign: 'center', padding: '32px 0', color: '#64748b', fontSize: 13 }}>Đang tạo QR...</div>
            ) : link ? (
              <>
                {/* QR code */}
                <div style={{ display: 'flex', justifyContent: 'center', marginBottom: 16 }}>
                  <div style={{ padding: 12, background: '#fff', border: '2px solid #6d28d9', borderRadius: 12 }}>
                    <QRCodeCanvas value={link} size={200} />
                  </div>
                </div>

                {/* Link + actions */}
                <div style={{ display: 'flex', gap: 6, marginBottom: 10 }}>
                  <input
                    readOnly
                    value={link}
                    style={{ flex: 1, border: '1px solid #dde3ef', borderRadius: 7, padding: '7px 10px', fontSize: 11, fontFamily: 'inherit', outline: 'none', color: '#374151', background: '#f8fafc', minWidth: 0 }}
                  />
                  <button onClick={copyLink}
                    style={{ padding: '7px 12px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', whiteSpace: 'nowrap' }}>
                    Sao chép
                  </button>
                  <button onClick={() => setFullscreen(true)}
                    style={{ padding: '7px 12px', borderRadius: 7, border: '1px solid #6d28d9', background: '#fff', color: '#6d28d9', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', whiteSpace: 'nowrap' }}>
                    Phóng to
                  </button>
                </div>

                {expiresAt && (
                  <p style={{ fontSize: 11, color: '#dc2626', margin: '0 0 10px' }}>
                    ⏱ Hết hạn: {fmtExpiry(expiresAt)}
                  </p>
                )}

                <p style={{ fontSize: 11, color: '#94a3b8', margin: 0, lineHeight: 1.6 }}>
                  Đưa khách quét tại quầy, hoặc gửi link qua Zalo/SMS để khách điền từ xa.
                </p>
              </>
            ) : null}

            <div style={{ display: 'flex', justifyContent: 'flex-end', paddingTop: 14 }}>
              <button onClick={onClose} style={{ padding: '8px 16px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 13, cursor: 'pointer', fontFamily: 'inherit' }}>Đóng</button>
            </div>
          </div>
        </div>
      </div>

      {/* Fullscreen QR */}
      {fullscreen && link && (
        <div
          style={{ position: 'fixed', inset: 0, background: 'rgba(0,0,0,.85)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 300, cursor: 'pointer' }}
          onClick={() => setFullscreen(false)}
        >
          <div style={{ padding: 24, background: '#fff', borderRadius: 16 }} onClick={e => e.stopPropagation()}>
            <QRCodeCanvas value={link} size={320} />
            <p style={{ textAlign: 'center', marginTop: 12, fontSize: 12, color: '#64748b' }}>Bấm nền đen để đóng</p>
          </div>
        </div>
      )}
    </>
  )
}
