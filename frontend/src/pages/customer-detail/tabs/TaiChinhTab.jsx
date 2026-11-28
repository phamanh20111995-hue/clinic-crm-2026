import { useState, useEffect, useCallback } from 'react'
import { getDeposits } from '../../../api/deposits'

const ACCENT = '#6d28d9'

const DEP_VM = {
  cho_xac_nhan: { label: 'Chờ KT xác nhận', bg: '#fef9c3', color: '#854d0e' },
  da_xac_nhan: { label: 'Đã xác nhận', bg: '#dcfce7', color: '#15803d' },
  lech: { label: 'Lệch - chờ sửa', bg: '#fee2e2', color: '#b91c1c' },
}

function fmtMoney(n) {
  if (n == null || Number(n) === 0) return '—'
  return Number(n).toLocaleString('vi') + ' ₫'
}
function fmtDate(s) {
  if (!s) return '—'
  return new Date(s).toLocaleDateString('vi', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

// Trạng thái gộp (giống Qub-X 1 cột): chưa duyệt → hiện bước duyệt; đã duyệt → hiện tình trạng thu.
function statusOf(c) {
  const apr = c.approval_status
  if (apr === 'draft')    return { label: 'Nháp',      bg: '#f3f4f6', color: '#6b7280' }
  if (apr === 'pending')  return { label: 'Chờ duyệt', bg: '#fef9c3', color: '#92400e' }
  if (apr === 'rejected') return { label: 'Từ chối',   bg: '#fef2f2', color: '#dc2626' }
  const thu = Number(c.thuc_thu ?? 0), con = Number(c.con_no ?? 0)
  if (thu <= 0) return { label: 'Chưa thu',      bg: '#fef2f2', color: '#dc2626' }
  if (con <= 0) return { label: 'Đã thanh toán', bg: '#dcfce7', color: '#15803d' }
  return { label: 'Thu một phần', bg: '#fff7ed', color: '#c2410c' }
}

const thS = { padding: '9px 12px', textAlign: 'left', fontSize: 10, fontWeight: 600, color: '#64748b', background: '#f8fafc', borderBottom: '1px solid #eef1f6', whiteSpace: 'nowrap' }
const tdS = { padding: '10px 12px', borderBottom: '1px solid #f1f5f9', whiteSpace: 'nowrap', fontSize: 12 }

function Pill({ children, bg, color }) {
  return <span style={{ fontSize: 10.5, fontWeight: 700, borderRadius: 99, padding: '2px 9px', background: bg, color }}>{children}</span>
}

export default function TaiChinhTab({ contracts, customer }) {
  const [deposits, setDeposits] = useState([])
  const loadDeposits = useCallback(() => {
    if (!customer?.id) return
    getDeposits({ customer_id: customer.id }).then(r => setDeposits(Array.isArray(r.data) ? r.data : [])).catch(() => {})
  }, [customer?.id])
  useEffect(() => { loadDeposits() }, [loadDeposits])
  const cocActive = deposits.filter(d => d.status === 'giu')

  const totalTong = contracts.reduce((s, c) => s + Number(c.final_amount ?? 0), 0)
  const totalThu  = contracts.reduce((s, c) => s + Number(c.thuc_thu ?? 0), 0)
  const totalNo   = contracts.reduce((s, c) => s + Number(c.con_no ?? 0), 0)

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      {/* Cọc đang giữ của khách (xem — không tạo ở đây) */}
      {cocActive.length > 0 && (
        <div style={{ background: '#f0fdff', border: '1px solid #a5f3fc', borderRadius: 10, padding: '12px 16px' }}>
          <p style={{ fontSize: 12, fontWeight: 700, color: '#0e7490', margin: '0 0 8px' }}>💠 Cọc đang giữ của khách</p>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            {cocActive.map(d => {
              const vm = DEP_VM[d.verify_status] ?? DEP_VM.cho_xac_nhan
              return (
                <div key={d.id} style={{ display: 'flex', alignItems: 'center', gap: 10, background: '#fff', border: '1px solid #cffafe', borderRadius: 8, padding: '8px 12px' }}>
                  <span style={{ fontSize: 12, fontWeight: 700, color: '#0891b2' }}>{d.code}</span>
                  <span style={{ fontSize: 13, fontWeight: 700, color: '#0f2044' }}>{fmtMoney(d.amount)}</span>
                  <span style={{ fontSize: 11, color: '#64748b' }}>{d.method === 'cash' ? 'TM' : 'CK'}{d.reason ? ` · ${d.reason}` : ''}</span>
                  <span style={{ marginLeft: 'auto', background: vm.bg, color: vm.color, padding: '2px 9px', borderRadius: 10, fontSize: 10, fontWeight: 700 }}>{vm.label}</span>
                </div>
              )
            })}
          </div>
          <p style={{ fontSize: 10, color: '#0e7490', margin: '8px 0 0' }}>Cọc đã xác nhận có thể trừ vào HĐ ở màn Kế toán → Đặt cọc. Tạo HĐ/cọc thực hiện ở màn Sale.</p>
        </div>
      )}

      {/* Bảng đơn hàng (cột đúng Qub-X: Thanh toán & công nợ) */}
      <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden' }}>
        <div style={{ padding: '11px 14px', borderBottom: '1px solid #f1f5f9' }}>
          <b style={{ fontSize: 13 }}>Đơn hàng</b>
        </div>
        {contracts.length === 0 ? (
          <div style={{ padding: '36px 16px', textAlign: 'center', color: '#94a3b8', fontSize: 13 }}>Chưa có đơn hàng nào</div>
        ) : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse' }}>
              <thead><tr>
                <th style={thS}>Mã đơn</th><th style={thS}>Nội dung</th><th style={thS}>Tổng</th>
                <th style={thS}>Đã thu</th><th style={thS}>Đã hoàn</th><th style={thS}>Còn nợ</th>
                <th style={thS}>Hạn trả</th><th style={thS}>Trạng thái</th><th style={thS}>Ngày tạo</th>
              </tr></thead>
              <tbody>
                {contracts.map(c => {
                  const con = Number(c.con_no ?? 0)
                  const st = statusOf(c)
                  const itemNames = Array.isArray(c.items_detail) ? c.items_detail.map(it => it.name).join(', ') : null
                  return (
                    <tr key={c.id} style={{ borderBottom: '1px solid #f1f5f9' }}
                      onMouseEnter={e => e.currentTarget.style.background = '#f0f9ff'}
                      onMouseLeave={e => e.currentTarget.style.background = ''}>
                      <td style={{ ...tdS, fontWeight: 700, color: ACCENT }}>{c.contract_no}</td>
                      <td style={{ ...tdS, maxWidth: 190, overflow: 'hidden', textOverflow: 'ellipsis' }}>{itemNames || (c.sale_round === 'upsale' ? 'Upsale' : 'Liệu trình')}</td>
                      <td style={{ ...tdS, fontWeight: 600 }}>{fmtMoney(c.final_amount)}</td>
                      <td style={{ ...tdS, color: '#15803d', fontWeight: 600 }}>{fmtMoney(c.thuc_thu)}</td>
                      <td style={{ ...tdS, color: '#94a3b8' }}>—</td>
                      <td style={{ ...tdS, color: con > 0 ? '#dc2626' : '#94a3b8', fontWeight: con > 0 ? 600 : 400 }}>{con > 0 ? fmtMoney(con) : '0 ₫'}</td>
                      <td style={{ ...tdS, color: '#94a3b8' }}>—</td>
                      <td style={tdS}><Pill bg={st.bg} color={st.color}>{st.label}</Pill></td>
                      <td style={{ ...tdS, color: '#64748b' }}>{fmtDate(c.created_at)}</td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
        {contracts.length > 0 && (
          <div style={{ display: 'flex', gap: 18, justifyContent: 'flex-end', padding: '10px 14px', fontSize: 12, color: '#64748b', borderTop: '1px solid #f1f5f9' }}>
            <span>{contracts.length} đơn</span>
            <span>Tổng <b style={{ color: '#0f2044' }}>{fmtMoney(totalTong)}</b></span>
            <span>Đã thu <b style={{ color: '#15803d' }}>{fmtMoney(totalThu)}</b></span>
            <span>Còn nợ <b style={{ color: totalNo > 0 ? '#dc2626' : '#0f2044' }}>{totalNo > 0 ? fmtMoney(totalNo) : '0 ₫'}</b></span>
          </div>
        )}
      </div>
    </div>
  )
}
