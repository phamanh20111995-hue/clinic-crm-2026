const LOOK = { cho: ['#f1f5f9', '#475569', ''], duyet: ['#dcfce7', '#15803d', ' ✓'], tu_choi: ['#fee2e2', '#b91c1c', ' ✕'] }

/** Các bước duyệt của một phiếu, bước đang chờ có viền. Phiếu cũ chưa có bước thì hiện fallback. */
export default function ApprovalSteps({ steps = [], fallback }) {
  if (!steps.length) return fallback || '—'
  const cur = steps.some(s => s.status === 'tu_choi') ? -1 : steps.findIndex(s => s.status === 'cho')
  return (
    <div style={{ display: 'flex', gap: 4, flexWrap: 'wrap' }}>
      {steps.map((s, i) => {
        const [bg, color, mark] = LOOK[s.status] ?? LOOK.cho
        return (
          <span key={i} title={s.by_name ? `${s.label}: ${s.by_name}` : s.label}
            style={{ background: bg, color, padding: '2px 8px', borderRadius: 8, fontSize: 10, fontWeight: 600, whiteSpace: 'nowrap', border: `1px solid ${i === cur ? '#0369a1' : 'transparent'}` }}>
            {s.by_name || s.label.replace(/^Trưởng bộ phận \((.*)\)$/, '$1')}{mark}
          </span>
        )
      })}
    </div>
  )
}
