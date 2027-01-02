import { useState, useRef, useEffect } from 'react'
import { useNavigate } from 'react-router-dom'
import { useNotifications } from '../../hooks/useNotifications'
import { nhacGoi } from '../../api/calls'
import useAuthStore from '../../store/authStore'
import { useCan } from '../../store/configStore'

function fmtAgo(dateStr) {
  if (!dateStr) return ''
  const diff = (Date.now() - new Date(dateStr).getTime()) / 1000
  if (diff < 60)  return 'Vừa xong'
  if (diff < 3600) return `${Math.floor(diff / 60)} phút trước`
  if (diff < 86400)return `${Math.floor(diff / 3600)} giờ trước`
  return `${Math.floor(diff / 86400)} ngày trước`
}

export default function NotifBell() {
  const { notifs, unreadCount, loading, load, markRead, markAllRead } = useNotifications()
  const { user } = useAuthStore()
  const navigate = useNavigate()
  const can = useCan()
  const [open, setOpen] = useState(false)
  const dropRef = useRef(null)

  // Mỗi phút hỏi máy chủ có hẹn gọi nào tới giờ; số đổi thì tải lại chuông
  const den = useRef(null), goi = can('leads.call', 'sale.call', 'care.call')
  useEffect(() => {
    if (!goi) return
    const hoi = () => !document.hidden && nhacGoi().then(r => { if (den.current != null && r.data.due > den.current) load(); den.current = r.data.due }).catch(() => {})
    hoi(); const h = setInterval(hoi, 60000)
    return () => clearInterval(h)
  }, [goi])   // eslint-disable-line react-hooks/exhaustive-deps

  // Close dropdown on outside click
  useEffect(() => {
    if (!open) return
    const handler = (e) => { if (dropRef.current && !dropRef.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', handler)
    return () => document.removeEventListener('mousedown', handler)
  }, [open])

  const handleOpen = () => {
    setOpen(v => !v)
    if (!open) load()   // refresh list on open
  }

  const handleItem = (n) => {
    if (!n.is_read) markRead(n.id)
    setOpen(false)
    const nType = n.notif_type
    let path = null
    if (nType === 'report_day') {
      path = '/kpi'
    } else if (nType === 'new_lead_from_page') {
      path = '/tele?tab=viec'
    } else if (nType === 'customer_assigned') {
      path = `/${n.data?.dept ?? ((user?.role || '').includes('SALE') ? 'sale' : 'tele')}?tab=viec`
    } else if (nType === 'cskh_assigned') {
      path = '/cskh?tab=viec'
    } else if (nType === 'call') {
      path = `/${n.data?.dept || 'tele'}?tab=viec${n.data?.customer_id ? `&kh=${n.data.customer_id}` : ''}`
    } else if (nType === 'return') {
      path = '/tele?tab=hoan'
    } else if (nType === 'complaint' && n.data?.duyet) {
      path = '/lich-lam-viec?tab=xuly'
    } else if (nType === 'complaint_doctor' || (nType === 'complaint' && !can('screen.cskh') && can('complaints.opinion'))) {
      path = '/bac-si-ktv?tab=khieunai'
    } else if (nType === 'complaint') {
      path = can('screen.cskh') ? `/cskh?tab=khieunai&kn=${n.data?.complaint_id}` : null
    } else if (nType === 'care_doctor') {
      path = `/customers/${n.data?.customer_id}?from=bskt`
    } else if (nType === 'hd_approved') {
      path = '/contracts'
    } else if (nType === 'hd_approved_cskh') {
      path = '/cskh?tab=khach'
    } else if (nType === 'room_assigned') {
      path = '/appointments'
    } else if (nType === 'shift_pending' || nType === 'leave_pending' || (nType || '').includes('shift')) {
      path = '/lich-lam-viec?tab=xuly'
    } else if (nType === 'absence_alert') {
      path = '/lich-lam-viec?tab=don'
    } else if (nType === 'holiday') {
      path = '/lich-lam-viec?tab=lich&xem=nghi'
    } else if (nType === 'ask_todo') {
      path = '/lich-lam-viec?tab=xuly&dv=nho'
    } else if (nType === 'ask_mine') {
      path = '/lich-lam-viec?tab=don&loai=ask'
    } else if (n.data?.cash_day) {
      path = `/ketoan?tab=chot&ngay=${n.data.cash_day}`
    } else if (nType === 'hd_pending_kt') {
      path = '/ketoan?tab=can'
    } else if (nType === 'refund' && n.data?.work && can('refunds.pay', 'contracts.approve')) {
      path = '/ketoan?tab=hoan'
    } else if (['refund', 'session_adjust', 'order_changed', 'hd_rejected'].includes(nType) && n.data?.customer_id) {
      path = `/customers/${n.data.customer_id}?tab=${n.data.tab || 'thanhtoan'}`
    } else if (nType === 'mkt_task') {
      path = `/marketing?tab=toi&viec=${n.data?.task_id}`
    } else if (nType === 'mkt_decision') {
      path = '/marketing?tab=toi'
    } else if (nType === 'mkt_connect') {
      path = can('connect.manage') ? '/cai-dat?trang=ket-noi' : '/marketing?tab=cd&phan=ads'
    } else if (nType === 'inbox') {
      path = n.data?.conversation_id ? `/truc-page?hd=${n.data.conversation_id}` : '/truc-page?ht=cho'
    } else if (nType === 'mkt_shoot') {
      path = '/marketing?tab=lichquay'
    } else if (nType === 'mkt_seed') {
      path = '/seeding?tab=bai'
    } else if (nType === 'seed_chat') {
      path = '/seeding?tab=nhan'
    } else if (nType === 'seed_ask') {
      path = '/marketing?tab=duyet'
    } else if (nType === 'mkt_asset') {
      path = '/marketing?tab=duyet'
    } else if (nType === 'photo') {
      path = n.data?.tab === 'anhkhach' ? '/marketing?tab=kho&nhin=cap' : '/marketing?tab=kho'
    } else if (nType === 'photo_drive') {
      path = can('connect.manage') ? '/cai-dat?trang=ket-noi' : '/marketing?tab=kho&nhin=khach'
    } else if (nType === 'stock' && /chờ bạn duyệt/.test(n.title) && !can('inventory.read')) {
      path = '/lich-lam-viec?tab=xuly'
    } else if (nType === 'stock') {
      path = n.data?.count_id ? `/ketoan?tab=kiem&phieu=${n.data.count_id}` : `/ketoan?tab=phieu&phieu=${n.data?.entry_id}`
    } else if (nType === 'stock_low') {
      path = n.data?.clinic_id ? '/ketoan?tab=ton&xem=lo&loc=han' : '/ketoan?tab=ton&loc=het'
    } else if (nType === 'stock_miss') {
      path = '/ketoan?tab=ton&thieu=1'
    } else if (nType === 'mkt_plan') {
      path = `/marketing?tab=kehoach&thang=${n.data?.month}`
    } else if (nType === 'mkt_request') {
      path = can('mkt.manage') ? '/marketing?tab=yeucau' : '/lich-lam-viec?tab=don&loai=ask'
    } else if (nType === 'general') {
      path = n.data?.kind === 'message_new' ? '/chat' : n.data?.expense_id ? `/lich-lam-viec?tab=${/chờ (bạn duyệt|ghi chi)/.test(n.title) ? 'xuly' : 'don'}` : n.data?.mine ? '/lich-lam-viec?tab=don' : '/lich-lam-viec'
    }
    if (path) navigate(path)
  }

  return (
    <div ref={dropRef} style={{ position: 'relative' }}>
      {/* Bell button */}
      <button
        onClick={handleOpen}
        style={{
          position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center',
          width: 32, height: 32, borderRadius: 8, border: '1px solid #dde3ef',
          background: open ? '#f8fafc' : '#fff', cursor: 'pointer', flexShrink: 0,
        }}
        aria-label="Thông báo"
      >
        {/* Bell SVG */}
        <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#64748b" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
          <path d="M18 8A6 6 0 0 0 6 8c0 7-3 9-3 9h18s-3-2-3-9"/>
          <path d="M13.73 21a2 2 0 0 1-3.46 0"/>
        </svg>
        {unreadCount > 0 && (
          <span style={{
            position: 'absolute', top: -4, right: -4,
            background: '#dc2626', color: '#fff',
            borderRadius: 99, minWidth: 16, height: 16,
            fontSize: 9, fontWeight: 700, lineHeight: '16px',
            textAlign: 'center', padding: '0 4px',
          }}>
            {unreadCount > 99 ? '99+' : unreadCount}
          </span>
        )}
      </button>

      {/* Dropdown */}
      {open && (
        <div style={{
          position: 'absolute', top: 38, right: 0, zIndex: 300,
          width: 320, background: '#fff', borderRadius: 12,
          border: '1px solid #dde3ef', boxShadow: '0 8px 32px rgba(0,0,0,.12)',
          overflow: 'hidden',
        }}>
          {/* Header */}
          <div style={{ padding: '10px 14px', borderBottom: '1px solid #f1f5f9', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <span style={{ fontSize: 13, fontWeight: 700, color: '#0f2044' }}>
              Thông báo {unreadCount > 0 && <span style={{ color: '#dc2626' }}>({unreadCount})</span>}
            </span>
            {unreadCount > 0 && (
              <button onClick={() => markAllRead()}
                style={{ fontSize: 10, color: '#0369a1', background: 'none', border: 'none', cursor: 'pointer', fontWeight: 600, padding: '2px 6px', borderRadius: 5 }}>
                Đọc tất cả
              </button>
            )}
          </div>

          {/* List */}
          <div style={{ maxHeight: 380, overflowY: 'auto' }}>
            {loading ? (
              <div style={{ padding: 32, textAlign: 'center', color: '#94a3b8', fontSize: 12 }}>Đang tải...</div>
            ) : notifs.length === 0 ? (
              <div style={{ padding: 40, textAlign: 'center', color: '#94a3b8' }}>
                <div style={{ fontSize: 28, marginBottom: 6 }}>🔔</div>
                <div style={{ fontSize: 12 }}>Chưa có thông báo</div>
              </div>
            ) : (
              notifs.map(n => (
                <div
                  key={n.id}
                  onClick={() => handleItem(n)}
                  style={{
                    padding: '10px 14px', borderBottom: '1px solid #f8fafc', cursor: 'pointer',
                    background: n.is_read ? '#fff' : '#eff6ff',
                    transition: 'background .1s',
                  }}
                  onMouseEnter={e => e.currentTarget.style.background = '#f8fafc'}
                  onMouseLeave={e => e.currentTarget.style.background = n.is_read ? '#fff' : '#eff6ff'}
                >
                  <div style={{ display: 'flex', alignItems: 'flex-start', gap: 8 }}>
                    <div style={{
                      width: 8, height: 8, borderRadius: '50%', flexShrink: 0, marginTop: 5,
                      background: n.is_read ? 'transparent' : '#0369a1',
                    }} />
                    <div style={{ flex: 1, minWidth: 0 }}>
                      <div style={{ fontSize: 12, fontWeight: n.is_read ? 400 : 700, color: '#0f2044', marginBottom: 2 }}>
                        {n.title}
                      </div>
                      {n.message && (
                        <div style={{ fontSize: 11, color: '#64748b', whiteSpace: 'pre-line', wordBreak: 'break-word' }}>
                          {n.message}
                        </div>
                      )}
                      <div style={{ fontSize: 10, color: '#94a3b8', marginTop: 3 }}>{fmtAgo(n.created_at)}</div>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  )
}
