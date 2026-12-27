import { useState, useEffect, useMemo, useCallback } from 'react'
import { getCustomerCourses } from '../../../api/customerDetail'
import { getSessionEntries, getAdjustments } from '../../../api/contracts'
import SessionTable from '../../../components/orders/SessionTable'
import { AdjustmentTable, AdjustDialog } from '../../../components/orders/Adjustments'
import { useCan } from '../../../store/configStore'
import DatLichModal from '../../letan/modals/DatLichModal'

const ACCENT = '#6d28d9'

function fmtDate(s) {
  if (!s) return '—'
  return new Date(s).toLocaleDateString('vi', { day: '2-digit', month: '2-digit', year: 'numeric' })
}
function fmtMoney(n) {
  if (n == null || Number(n) === 0) return '—'
  return Number(n).toLocaleString('vi') + ' ₫'
}

const thS = { padding: '9px 12px', textAlign: 'left', fontSize: 10, fontWeight: 600, color: '#64748b', background: '#f8fafc', borderBottom: '1px solid #eef1f6', whiteSpace: 'nowrap' }
const tdS = { padding: '10px 12px', borderBottom: '1px solid #f1f5f9', whiteSpace: 'nowrap', fontSize: 12 }

function Pill({ children, tone }) {
  const m = {
    green: { bg: '#dcfce7', c: '#15803d' },
    gray:  { bg: '#f1f5f9', c: '#64748b' },
    amber: { bg: '#fef3c7', c: '#92400e' },
  }[tone] ?? { bg: '#f1f5f9', c: '#64748b' }
  return <span style={{ fontSize: 10.5, fontWeight: 700, borderRadius: 99, padding: '2px 9px', background: m.bg, color: m.c }}>{children}</span>
}

export default function GoiTheTab({ customer, contracts = [], canBook, canMoney }) {
  const [sub, setSub] = useState('goi')          // 'goi' | 'the'
  const [courses, setCourses] = useState([])
  const [loading, setLoading] = useState(true)
  const [adjusts, setAdjusts] = useState([])
  const [adjusting, setAdjusting] = useState(false)
  const canAdjust = useCan()('sessions.adjust')
  const [entries, setEntries] = useState(null)          // null = đang tải, false = lỗi
  const [bookCourse, setBookCourse] = useState(null)   // course đang đặt lịch

  const load = useCallback(() => {
    if (!customer?.id) return
    getCustomerCourses(customer.id)
      .then(res => setCourses(res.data?.results ?? res.data ?? []))
      .catch(() => {})
      .finally(() => setLoading(false))
    getSessionEntries(customer.id).then(r => setEntries(r.data?.results ?? r.data ?? [])).catch(() => setEntries(false))
    getAdjustments({ customer: customer.id }).then(r => setAdjusts(r.data)).catch(() => {})
  }, [customer?.id])
  useEffect(load, [load])
  const usable = courses.filter(c => ['approved', 'pending_kt'].includes(c.contract_status))

  // Map contract id -> contract_no + trạng thái thanh toán (cho cột Đơn mua / Thanh toán)
  const cmap = useMemo(() => {
    const m = {}
    contracts.forEach(c => { m[c.id] = c })
    return m
  }, [contracts])

  const totalConLai = courses.reduce((s, c) => s + Number(c.buoi_con_lai ?? 0), 0)

  const subBtn = (key, label) => (
    <button onClick={() => setSub(key)}
      style={{ border: sub === key ? '1px solid #ddd6fe' : '1px solid #dde3ef', background: sub === key ? '#f5f3ff' : '#fff',
        color: sub === key ? ACCENT : '#64748b', borderRadius: 8, padding: '6px 14px', fontSize: 12.5, fontWeight: 600, cursor: 'pointer', fontFamily: 'inherit' }}>
      {label}
    </button>
  )

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
      <div style={{ display: 'flex', gap: 6 }}>
        {subBtn('goi', 'Gói & buổi còn lại')}
        {subBtn('the', 'Thẻ trả trước')}
      </div>

      {sub === 'goi' ? (<>
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden' }}>
          <div style={{ padding: '11px 14px', borderBottom: '1px solid #f1f5f9', display: 'flex', alignItems: 'center', justifyContent: 'space-between' }}>
            <b style={{ fontSize: 13 }}>Gói & lượt dịch vụ</b>
            <span style={{ fontSize: 11.5, color: '#64748b', display: 'flex', gap: 10, alignItems: 'center' }}>{totalConLai} buổi còn dùng được
              {canAdjust && usable.length > 0 && <button type="button" className="od-x s" onClick={() => setAdjusting(true)}>Điều chỉnh buổi</button>}</span>
          </div>
          {loading ? (
            <div style={{ padding: 40, textAlign: 'center', color: '#9ca3af', fontSize: 13 }}>Đang tải…</div>
          ) : courses.length === 0 ? (
            <div style={{ padding: 40, textAlign: 'center', color: '#94a3b8' }}>
              <div style={{ fontSize: 28, marginBottom: 6 }}>💆</div>Chưa có gói liệu trình
            </div>
          ) : (
            <div style={{ overflowX: 'auto' }}>
              <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                <thead><tr>
                  <th style={thS}>Đơn mua</th><th style={thS}>Gói / dịch vụ</th><th style={thS}>Buổi</th>
                  {canMoney && <th style={thS}>Thanh toán</th>}<th style={thS}>Hết hạn</th><th style={thS}>Trạng thái</th>
                  <th style={thS}>Ngày tạo</th><th style={thS}></th>
                </tr></thead>
                <tbody>
                  {courses.map(c => {
                    const con = Number(c.buoi_con_lai ?? 0)
                    const het = con <= 0
                    const ct = cmap[c.contract]
                    const daThu = ct ? Number(ct.con_no ?? 0) <= 0 : null
                    return (
                      <tr key={c.id} style={{ borderBottom: '1px solid #f1f5f9' }}
                        onMouseEnter={e => e.currentTarget.style.background = '#f0f9ff'}
                        onMouseLeave={e => e.currentTarget.style.background = ''}>
                        <td style={tdS}>{ct?.contract_no ?? (c.contract ? '#' + c.contract : '—')}</td>
                        <td style={{ ...tdS, fontWeight: 600, color: '#0f2044' }}>{c.service_name}</td>
                        <td style={tdS}>{Number(c.so_buoi_da_dung ?? 0)}/{Number(c.so_buoi ?? 0)}{c.adjusted ? ` (${c.adjusted > 0 ? '+' : ''}${c.adjusted} điều chỉnh)` : ''} <span style={{ color: '#94a3b8' }}>(còn {con})</span></td>
                        {canMoney && <td style={tdS}>{daThu == null ? '—' : <Pill tone={daThu ? 'green' : 'amber'}>{daThu ? 'Đã thu đủ' : 'Còn nợ'}</Pill>}</td>}
                        <td style={{ ...tdS, color: '#94a3b8' }}>Không hết hạn</td>
                        <td style={tdS}>{c.contract_status === 'cancelled' ? <Pill tone="gray">Đã huỷ</Pill> : het ? <Pill tone="gray">Hết buổi</Pill> : <Pill tone="green">Đang hiệu lực</Pill>}</td>
                        <td style={{ ...tdS, color: '#64748b' }}>{fmtDate(c.created_at)}</td>
                        <td style={tdS}>
                          {!het && canBook && (
                            <button onClick={() => setBookCourse(c)}
                              style={{ fontSize: 11, color: ACCENT, fontWeight: 600, cursor: 'pointer', border: '1px solid #ddd6fe', background: '#f5f3ff', borderRadius: 6, padding: '3px 9px' }}>
                              📅 Đặt
                            </button>
                          )}
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
          {courses.length > 0 && (
            <div style={{ display: 'flex', gap: 18, justifyContent: 'flex-end', padding: '10px 14px', fontSize: 12, color: '#64748b', borderTop: '1px solid #f1f5f9' }}>
              <span>{courses.length} gói</span><span>Còn lại <b style={{ color: '#0f2044' }}>{totalConLai} buổi</b></span>
            </div>
          )}
        </div>
        {adjusts.length > 0 && (
          <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden' }}>
            <div style={{ padding: '11px 14px', borderBottom: '1px solid #f1f5f9' }}><b style={{ fontSize: 13 }}>Yêu cầu điều chỉnh buổi</b></div>
            <AdjustmentTable rows={adjusts} onChanged={load} />
          </div>
        )}
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, overflow: 'hidden' }}>
          <div style={{ padding: '11px 14px', borderBottom: '1px solid #f1f5f9', display: 'flex', gap: 8, alignItems: 'baseline', flexWrap: 'wrap' }}>
            <b style={{ fontSize: 13 }}>Lịch sử buổi</b>
            <span style={{ fontSize: 11.5, color: '#64748b' }}>Mỗi lần cộng, trừ buổi là một dòng. Chỉ xem, không ai sửa được.</span>
          </div>
          {entries ? <SessionTable entries={entries} showOrder /> : <div className="od-em">{entries === null ? 'Đang tải…' : 'Không tải được lịch sử buổi, bấm Làm mới để thử lại.'}</div>}
        </div>
      </>) : (
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: '44px 20px', textAlign: 'center', color: '#94a3b8' }}>
          <div style={{ fontSize: 30 }}>💳</div>
          <h3 style={{ margin: '10px 0 4px', fontSize: 15, color: '#0f2044' }}>Thẻ trả trước</h3>
          <p style={{ margin: '0 auto', maxWidth: 440, fontSize: 12.5, lineHeight: 1.6 }}>
            Thẻ trả trước (nạp tiền trước có thưởng, trừ dần khi dùng dịch vụ) chưa có model — thuộc nhóm Track 2 (tiền).
          </p>
          <span style={{ display: 'inline-block', marginTop: 12, fontSize: 11, fontWeight: 700, color: '#92400e', background: '#fef3c7', border: '1px solid #fde68a', borderRadius: 7, padding: '4px 11px' }}>⏳ Chờ model thẻ</span>
        </div>
      )}

      {adjusting && <AdjustDialog courses={usable} onClose={() => setAdjusting(false)} onDone={load} />}
      {bookCourse && (
        <DatLichModal
          appt={{ customer: customer.id, customer_name: customer.full_name, customer_phone: customer.phone, service: bookCourse.service }}
          onClose={() => setBookCourse(null)}
          onDone={() => setBookCourse(null)}
        />
      )}
    </div>
  )
}
