const ACCENT = '#6d28d9'

const HEAT = {
  nong:   { bg: '#fef2f2', c: '#dc2626' },
  am:     { bg: '#fff7ed', c: '#c2410c' },
  thuong: { bg: '#f1f5f9', c: '#64748b' },
}

function badge(bg, c) {
  return { fontSize: 10.5, fontWeight: 700, background: bg, color: c, padding: '2px 9px', borderRadius: 99, whiteSpace: 'nowrap' }
}

function fmtDate(s) {
  if (!s) return '—'
  return new Date(s).toLocaleDateString('vi', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

// Header danh tinh khach — luon hien tren dai KPI (giong Qub-X), thay cho card lap trong Tong quan.
export default function CustomerHeader({ customer }) {
  const initial = (customer.full_name || '?')[0].toUpperCase()
  const heat = HEAT[customer.data_type] ?? HEAT.thuong
  const khieuNai = customer.care_status === 'khieu_nai'

  return (
    <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 12, padding: '14px 18px', marginBottom: 14, display: 'flex', alignItems: 'center', gap: 16 }}>
      <div style={{ width: 48, height: 48, borderRadius: '50%', background: ACCENT, color: '#fff', display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700, fontSize: 19, flexShrink: 0 }}>{initial}</div>
      <div style={{ minWidth: 0 }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
          <h2 style={{ fontSize: 18, fontWeight: 700, color: '#0f2044', margin: 0 }}>{customer.full_name}</h2>
          {customer.status_display && <span style={badge('#f1f5f9', '#475569')}>{customer.status_display}</span>}
          <span style={badge(heat.bg, heat.c)}>{customer.data_type_display ?? customer.data_type}</span>
          {khieuNai && <span style={badge('#fef2f2', '#dc2626')}>⚠ Khiếu nại</span>}
        </div>
        <div style={{ display: 'flex', gap: 14, marginTop: 5, flexWrap: 'wrap', fontSize: 12.5, color: '#475569' }}>
          <span style={{ color: '#94a3b8' }}>#{customer.id}</span>
          <span>📞 {customer.phone}</span>
          {customer.source_display && <span>📌 {customer.source_display}</span>}
          <span style={{ color: '#94a3b8' }}>Khách từ {fmtDate(customer.created_at)}</span>
        </div>
      </div>
    </div>
  )
}
