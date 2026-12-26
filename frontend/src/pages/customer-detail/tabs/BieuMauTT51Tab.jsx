import { useState, useEffect, useCallback, useRef } from 'react'
import toast from 'react-hot-toast'
import { listConsents, createConsent, saveConsent, signConsent } from '../../../api/consent'

const ACCENT = '#6d28d9'

const ROW_LABELS = [
  'Loại thuốc hoặc dị nguyên nào đã gây dị ứng?',
  'Dị ứng với loại côn trùng nào?',
  'Dị ứng với loại thực phẩm nào?',
  'Dị ứng với tác nhân khác (phấn hoa, bụi nhà, hóa chất, mỹ phẩm…)?',
  'Tiền sử cá nhân có bệnh dị ứng nào? (viêm mũi dị ứng, hen…)',
  'Tiền sử gia đình có bệnh dị ứng nào?',
]

const QUAN_HE = ['Bố', 'Mẹ', 'Vợ', 'Chồng', 'Con', 'Anh', 'Chị', 'Em', 'Khác']

function blankAnswers() {
  return {
    rows: ROW_LABELS.map(() => ({ v: '', ten: '', bieuhien: '' })),
    dai_dien_ten: '',
    dai_dien_quan_he: '',
    tu_khai: false,
  }
}

function fmtDate(s) {
  if (!s) return '—'
  const d = new Date(s + 'T00:00:00')
  return d.toLocaleDateString('vi', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

function fmtDateTime(s) {
  if (!s) return '—'
  return new Date(s).toLocaleString('vi', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function todayDMY() {
  const d = new Date()
  return `${String(d.getDate()).padStart(2,'0')} tháng ${String(d.getMonth()+1).padStart(2,'0')} năm ${d.getFullYear()}`
}

function mergeAnswers(raw) {
  const blank = blankAnswers()
  if (!raw) return blank
  return {
    dai_dien_ten: raw.dai_dien_ten ?? '',
    dai_dien_quan_he: raw.dai_dien_quan_he ?? '',
    tu_khai: raw.tu_khai ?? false,
    rows: (raw.rows ?? []).concat(Array(6).fill(null)).slice(0, 6).map((r, i) =>
      r ? { v: r.v ?? '', ten: r.ten ?? '', bieuhien: r.bieuhien ?? '' } : blank.rows[i]
    ),
  }
}

/* ── Canvas ký ── */
function SignCanvas({ onSign, disabled, existingSig, signerName, witnessName, signedAt }) {
  const ref = useRef(null)
  const drawing = useRef(false)

  const getPos = (e, canvas) => {
    const rect = canvas.getBoundingClientRect()
    if (e.touches) {
      return { x: e.touches[0].clientX - rect.left, y: e.touches[0].clientY - rect.top }
    }
    return { x: e.clientX - rect.left, y: e.clientY - rect.top }
  }

  const start = (e) => {
    if (disabled) return
    e.preventDefault()
    drawing.current = true
    const canvas = ref.current
    const ctx = canvas.getContext('2d')
    const { x, y } = getPos(e, canvas)
    ctx.beginPath()
    ctx.moveTo(x, y)
  }
  const move = (e) => {
    if (!drawing.current || disabled) return
    e.preventDefault()
    const canvas = ref.current
    const ctx = canvas.getContext('2d')
    ctx.lineWidth = 2
    ctx.lineCap = 'round'
    ctx.strokeStyle = '#0f2044'
    const { x, y } = getPos(e, canvas)
    ctx.lineTo(x, y)
    ctx.stroke()
  }
  const end = (e) => {
    if (!drawing.current) return
    e.preventDefault()
    drawing.current = false
    const canvas = ref.current
    onSign(canvas.toDataURL('image/png'))
  }
  const clear = () => {
    const canvas = ref.current
    canvas.getContext('2d').clearRect(0, 0, canvas.width, canvas.height)
    onSign('')
  }

  if (disabled && existingSig) {
    return (
      <div>
        <img src={existingSig} alt="Chữ ký" style={{ display: 'block', border: '1px solid #dde3ef', borderRadius: 10, background: '#f8fafc', maxWidth: 300 }} />
        {signerName && <p style={{ fontSize: 11, color: '#374151', marginTop: 4 }}>Đã ký bởi: <b>{signerName}</b></p>}
        {signedAt && <p style={{ fontSize: 11, color: '#64748b', margin: 0 }}>Thời gian: {fmtDateTime(signedAt)}</p>}
        {witnessName && <p style={{ fontSize: 11, color: '#64748b', margin: 0 }}>Chứng kiến: {witnessName}</p>}
      </div>
    )
  }

  return (
    <div>
      <canvas
        ref={ref}
        width={300}
        height={90}
        onMouseDown={start} onMouseMove={move} onMouseUp={end} onMouseLeave={end}
        onTouchStart={start} onTouchMove={move} onTouchEnd={end}
        style={{ border: '1.5px dashed #dde3ef', borderRadius: 10, background: '#f8fafc', display: 'block', cursor: disabled ? 'default' : 'crosshair', touchAction: 'none' }}
      />
      {!disabled && (
        <button onClick={clear} style={{ marginTop: 4, padding: '3px 10px', borderRadius: 6, border: '1px solid #dde3ef', background: '#fff', fontSize: 11, cursor: 'pointer', fontFamily: 'inherit', color: '#64748b' }}>
          Xóa
        </button>
      )}
      <p style={{ fontSize: 11, color: '#94a3b8', marginTop: 4 }}>Chứng kiến: {witnessName || '(sẽ là người đăng nhập)'}</p>
    </div>
  )
}

/* ── Main ── */
export default function BieuMauTT51Tab({ customer, appointmentId, viewOnly = false }) {
  const [forms, setForms] = useState([])
  const [idx, setIdx] = useState(0)
  const [loading, setLoading] = useState(false)
  const [ans, setAns] = useState(blankAnswers())
  const [place, setPlace] = useState('Hà Nội')
  const [sigDataURL, setSigDataURL] = useState('')
  const [saving, setSaving] = useState(false)
  const [busy, setBusy] = useState(false)

  const active = forms[idx] ?? null

  const load = useCallback(async () => {
    if (!customer?.id) return
    setLoading(true)
    try {
      const r = await listConsents(customer.id, appointmentId)
      const list = r.data?.results ?? r.data ?? []
      setForms(list)
      setIdx(0)
    } catch { } finally { setLoading(false) }
  }, [customer?.id, appointmentId])

  useEffect(() => { load() }, [load])

  useEffect(() => {
    if (!active) { setAns(blankAnswers()); setSigDataURL(''); return }
    setAns(mergeAnswers(active.answers))
    setPlace(active.place || 'Hà Nội')
    setSigDataURL(active.signature || '')
  }, [forms, idx])

  const answered = ans.rows.filter(r => r.v !== '').length
  const canSign = answered === 6 && !!sigDataURL && active?.status !== 'da_ky'
  const readOnly = viewOnly || active?.status === 'da_ky'

  const code = 'KH-' + String(customer?.id ?? 0).padStart(6, '0')

  /* address */
  const address = [customer?.so_nha, customer?.duong, customer?.phuong_xa, customer?.province]
    .filter(Boolean).join(', ') || customer?.address || ''

  const handleCreate = async () => {
    setBusy(true)
    try {
      const r = await createConsent(customer.id, { form_type: 'tien_su_di_ung', appointment: appointmentId ?? null })
      const newForm = r.data
      setForms(p => [newForm, ...p])
      setIdx(0)
      toast.success('Đã tạo phiếu khai thác tiền sử dị ứng')
    } catch { toast.error('Lỗi tạo phiếu') } finally { setBusy(false) }
  }

  const handleAddMore = async () => {
    setBusy(true)
    try {
      const r = await createConsent(customer.id, { form_type: 'tien_su_di_ung', appointment: appointmentId ?? null })
      const newForm = r.data
      setForms(p => [...p, newForm])
      setIdx(forms.length)
      toast.success('Đã thêm phiếu mới')
    } catch { toast.error('Lỗi tạo phiếu') } finally { setBusy(false) }
  }

  const handleMarkKhong = () => {
    setAns(prev => ({
      ...prev,
      rows: prev.rows.map(r => r.v === '' ? { ...r, v: 'khong' } : r),
    }))
  }

  const handleSave = async () => {
    if (!active) return
    setSaving(true)
    try {
      const r = await saveConsent(active.id, { answers: ans, place })
      setForms(p => p.map((f, i) => i === idx ? r.data : f))
      toast.success('Đã lưu nháp')
    } catch { toast.error('Lỗi lưu nháp') } finally { setSaving(false) }
  }

  const handleSign = async () => {
    if (!active || !canSign) return
    setSaving(true)
    try {
      const r = await signConsent(active.id, {
        answers: ans,
        signature: sigDataURL,
        signer_name: ans.dai_dien_ten || customer?.full_name || '',
        place,
      })
      setForms(p => p.map((f, i) => i === idx ? r.data : f))
      toast.success('Đã ký & lưu phiếu')
    } catch { toast.error('Lỗi ký phiếu') } finally { setSaving(false) }
  }

  const updateRow = (i, field, value) => {
    setAns(prev => {
      const rows = prev.rows.map((r, ri) => ri === i ? { ...r, [field]: value } : r)
      return { ...prev, rows }
    })
  }

  /* ── Chưa có phiếu ── */
  if (!loading && forms.length === 0) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', padding: '48px 16px' }}>
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 12, padding: '32px 28px', textAlign: 'center', maxWidth: 400 }}>
          <div style={{ fontSize: 32, marginBottom: 10 }}>📋</div>
          <p style={{ fontSize: 13, color: '#64748b', margin: '0 0 18px' }}>Chưa có phiếu nào.</p>
          {!viewOnly && <button
            onClick={handleCreate}
            disabled={busy}
            style={{ padding: '9px 20px', borderRadius: 8, border: 'none', background: ACCENT, color: '#fff', fontSize: 13, fontWeight: 700, cursor: busy ? 'not-allowed' : 'pointer', fontFamily: 'inherit', opacity: busy ? 0.7 : 1 }}>
            {busy ? 'Đang tạo…' : '＋ Tạo phiếu khai thác tiền sử dị ứng'}
          </button>}
        </div>
      </div>
    )
  }

  if (loading) {
    return <div style={{ padding: '32px', textAlign: 'center', color: '#94a3b8', fontSize: 13 }}>Đang tải…</div>
  }

  const hasCo = ans.rows.some(r => r.v === 'co')
  let warnMsg = ''
  let warnBg = '#fff7ed'; let warnBorder = '#fed7aa'; let warnColor = '#92400e'
  if (answered < 6) { warnMsg = 'Chưa khai thác đủ thông tin.' }
  else if (hasCo) { warnMsg = 'CÓ tiền sử dị ứng — lưu ý khi dùng thuốc/điều trị.' }
  else { warnMsg = 'Không ghi nhận tiền sử dị ứng.'; warnBg = '#f0fdf4'; warnBorder = '#bbf7d0'; warnColor = '#15803d' }

  /* ── Render ── */
  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>

      {/* ── Thanh công cụ ── */}
      <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: '10px 14px', display: 'flex', alignItems: 'center', gap: 8, flexWrap: 'wrap' }}>
        <button onClick={() => setIdx(i => Math.max(0, i - 1))} disabled={idx === 0}
          style={{ padding: '5px 10px', borderRadius: 6, border: '1px solid #dde3ef', background: '#fff', cursor: idx === 0 ? 'default' : 'pointer', color: idx === 0 ? '#d1d5db' : '#374151', fontFamily: 'inherit', fontSize: 13 }}>‹</button>
        <span style={{ fontWeight: 700, fontSize: 12.5, color: '#0f2044' }}>Phiếu khai thác tiền sử dị ứng ▾</span>
        <button onClick={() => setIdx(i => Math.min(forms.length - 1, i + 1))} disabled={idx >= forms.length - 1}
          style={{ padding: '5px 10px', borderRadius: 6, border: '1px solid #dde3ef', background: '#fff', cursor: idx >= forms.length - 1 ? 'default' : 'pointer', color: idx >= forms.length - 1 ? '#d1d5db' : '#374151', fontFamily: 'inherit', fontSize: 13 }}>›</button>
        <span style={{ fontSize: 11.5, color: '#64748b' }}>{idx + 1}/{forms.length}</span>
        {!viewOnly && <button onClick={handleAddMore} disabled={busy}
          style={{ padding: '5px 11px', borderRadius: 6, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', color: '#374151' }}>＋ Thêm</button>}
        <button onClick={() => window.print()}
          style={{ padding: '5px 11px', borderRadius: 6, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', color: '#374151' }}>🖨 In</button>
        {!readOnly && (
          <button onClick={handleMarkKhong}
            style={{ padding: '5px 11px', borderRadius: 6, border: '1px solid #dde3ef', background: '#fff', fontSize: 12, cursor: 'pointer', fontFamily: 'inherit', color: '#374151' }}>
            Đánh dấu còn lại: Không
          </button>
        )}
        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
          {active && (
            <span style={{
              fontSize: 10.5, fontWeight: 700, borderRadius: 99, padding: '3px 10px',
              background: active.status === 'da_ky' ? '#dcfce7' : '#f1f5f9',
              color: active.status === 'da_ky' ? '#15803d' : '#475569',
            }}>
              {active.status === 'da_ky' ? 'Đã ký' : 'Nháp'}
            </span>
          )}
          <span style={{ fontSize: 11, color: '#64748b' }}>Mẫu hệ thống · TT51/2017</span>
          <span style={{ fontSize: 11.5, fontWeight: 700, color: ACCENT }}>Đã trả lời {answered}/6</span>
        </div>
      </div>

      {/* ── Giấy phiếu ── */}
      <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 12, padding: '28px 32px', maxWidth: 860 }}>

        {/* Header phiếu */}
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: 18, flexWrap: 'wrap', gap: 8 }}>
          <div>
            <p style={{ fontWeight: 800, fontSize: 13.5, color: '#0f2044', margin: 0 }}>PHÒNG KHÁM DA LIỄU RIO HÀ NỘI</p>
            <p style={{ fontSize: 11, color: '#64748b', margin: '2px 0 0' }}>da liễu hà nội</p>
          </div>
          <div style={{ textAlign: 'right' }}>
            <p style={{ fontSize: 12, color: '#374151', margin: 0 }}>Mã số HS: <b>{code}</b></p>
            <p style={{ fontSize: 12, color: '#374151', margin: '2px 0 0' }}>Số phiếu: <b>{active?.so_phieu || '(tự sinh)'}</b></p>
          </div>
        </div>

        <div style={{ textAlign: 'center', marginBottom: 20 }}>
          <p style={{ fontWeight: 800, fontSize: 17, color: '#0f2044', margin: '0 0 4px', letterSpacing: 1 }}>PHIẾU KHAI THÁC TIỀN SỬ DỊ ỨNG</p>
          <p style={{ fontSize: 11, color: '#64748b', fontStyle: 'italic', margin: 0 }}>(Ban hành kèm theo Thông tư số 51/2017/TT-BYT ngày 29 tháng 12 năm 2017)</p>
        </div>

        {/* Thông tin bệnh nhân */}
        <div style={{ border: '1px solid #cbd5e1', borderRadius: 8, padding: '14px 16px', marginBottom: 18, background: '#fafcff' }}>
          <p style={{ fontWeight: 700, fontSize: 12, color: '#475569', margin: '0 0 10px', textTransform: 'uppercase', letterSpacing: 0.5 }}>Thông tin bệnh nhân</p>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px 24px' }}>
            {[
              ['Họ và tên', (customer?.full_name || '').toUpperCase()],
              ['Ngày sinh', customer?.dob ? fmtDate(customer.dob) : '—'],
              ['Giới tính', customer?.gender === 'M' ? 'Nam' : customer?.gender === 'F' ? 'Nữ' : '—'],
              ['Điện thoại', customer?.phone || '—'],
            ].map(([k, v]) => (
              <div key={k} style={{ display: 'flex', gap: 6, fontSize: 12.5 }}>
                <span style={{ color: '#64748b', flexShrink: 0 }}>{k}:</span>
                <span style={{ color: '#0f2044', fontWeight: 600 }}>{v}</span>
              </div>
            ))}
            <div style={{ gridColumn: '1/-1', display: 'flex', gap: 6, fontSize: 12.5 }}>
              <span style={{ color: '#64748b', flexShrink: 0 }}>Địa chỉ:</span>
              <span style={{ color: '#0f2044' }}>{address || '—'}</span>
            </div>
          </div>
        </div>

        {/* Người đại diện */}
        <div style={{ display: 'flex', gap: 12, alignItems: 'flex-end', marginBottom: 14, flexWrap: 'wrap' }}>
          <div style={{ flex: 1, minWidth: 200 }}>
            <label style={{ fontSize: 11.5, color: '#475569', display: 'block', marginBottom: 4 }}>Họ tên người đại diện</label>
            <input
              value={ans.dai_dien_ten}
              onChange={e => !readOnly && setAns(p => ({ ...p, dai_dien_ten: e.target.value }))}
              disabled={readOnly}
              style={{ width: '100%', boxSizing: 'border-box', border: '1px solid #dde3ef', borderRadius: 7, padding: '7px 10px', fontSize: 12.5, fontFamily: 'inherit', background: readOnly ? '#f8fafc' : '#fff', color: '#111827' }}
            />
          </div>
          <div style={{ minWidth: 150 }}>
            <label style={{ fontSize: 11.5, color: '#475569', display: 'block', marginBottom: 4 }}>Mối quan hệ</label>
            <select
              value={ans.dai_dien_quan_he}
              onChange={e => !readOnly && setAns(p => ({ ...p, dai_dien_quan_he: e.target.value }))}
              disabled={readOnly || ans.tu_khai}
              style={{ border: '1px solid #dde3ef', borderRadius: 7, padding: '7px 10px', fontSize: 12.5, fontFamily: 'inherit', background: readOnly ? '#f8fafc' : '#fff', cursor: readOnly ? 'default' : 'pointer' }}>
              <option value="">— chọn —</option>
              {QUAN_HE.map(q => <option key={q} value={q}>{q}</option>)}
            </select>
          </div>
          <label style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: 12, color: '#374151', cursor: readOnly ? 'default' : 'pointer', marginBottom: 2 }}>
            <input
              type="checkbox"
              checked={ans.tu_khai}
              onChange={e => !readOnly && setAns(p => ({ ...p, tu_khai: e.target.checked }))}
              disabled={readOnly}
              style={{ accentColor: ACCENT }}
            />
            Bệnh nhân tự khai, không có người đại diện
          </label>
        </div>

        {/* Bảng 6 mục */}
        <div style={{ overflowX: 'auto', marginBottom: 18 }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: 12 }}>
            <thead>
              <tr style={{ background: '#f8fafc' }}>
                {['STT', 'Nội dung khai thác', 'Tên thuốc / dị nguyên', 'Có', 'Không', 'Biểu hiện – xử trí'].map(h => (
                  <th key={h} style={{ padding: '9px 10px', border: '1px solid #cbd5e1', textAlign: 'center', fontWeight: 700, fontSize: 11.5, color: '#475569', whiteSpace: 'nowrap' }}>{h}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ROW_LABELS.map((label, i) => (
                <tr key={i} style={{ background: i % 2 === 0 ? '#fff' : '#fafcff' }}>
                  <td style={{ padding: '8px 10px', border: '1px solid #cbd5e1', textAlign: 'center', color: '#475569', fontWeight: 600, width: 36 }}>{i + 1}</td>
                  <td style={{ padding: '8px 10px', border: '1px solid #cbd5e1', color: '#374151', minWidth: 200 }}>{label}</td>
                  <td style={{ padding: '6px 8px', border: '1px solid #cbd5e1', width: 160 }}>
                    <input
                      value={ans.rows[i].ten}
                      onChange={e => !readOnly && updateRow(i, 'ten', e.target.value)}
                      disabled={readOnly}
                      placeholder="Ghi tên…"
                      style={{ width: '100%', boxSizing: 'border-box', border: 'none', background: 'transparent', fontSize: 12, fontFamily: 'inherit', outline: 'none', color: '#111827' }}
                    />
                  </td>
                  <td style={{ padding: '6px 8px', border: '1px solid #cbd5e1', textAlign: 'center', width: 44 }}>
                    <input type="radio" name={`row_${i}`} value="co" checked={ans.rows[i].v === 'co'} onChange={() => !readOnly && updateRow(i, 'v', 'co')} disabled={readOnly} style={{ accentColor: '#dc2626', cursor: readOnly ? 'default' : 'pointer' }} />
                  </td>
                  <td style={{ padding: '6px 8px', border: '1px solid #cbd5e1', textAlign: 'center', width: 56 }}>
                    <input type="radio" name={`row_${i}`} value="khong" checked={ans.rows[i].v === 'khong'} onChange={() => !readOnly && updateRow(i, 'v', 'khong')} disabled={readOnly} style={{ accentColor: '#15803d', cursor: readOnly ? 'default' : 'pointer' }} />
                  </td>
                  <td style={{ padding: '6px 8px', border: '1px solid #cbd5e1', minWidth: 180 }}>
                    <input
                      value={ans.rows[i].bieuhien}
                      onChange={e => !readOnly && updateRow(i, 'bieuhien', e.target.value)}
                      disabled={readOnly || ans.rows[i].v !== 'co'}
                      placeholder={ans.rows[i].v === 'co' ? 'Mô tả biểu hiện…' : ''}
                      style={{ width: '100%', boxSizing: 'border-box', border: 'none', background: 'transparent', fontSize: 12, fontFamily: 'inherit', outline: 'none', color: '#111827' }}
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {/* Cảnh báo tóm tắt */}
        <div style={{ background: warnBg, border: `1px solid ${warnBorder}`, borderRadius: 8, padding: '10px 14px', marginBottom: 20 }}>
          <p style={{ fontSize: 12.5, color: warnColor, fontWeight: 600, margin: 0 }}>{warnMsg}</p>
        </div>

        {/* Khối ký */}
        <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
          <div style={{ width: 320, textAlign: 'center' }}>
            <p style={{ fontSize: 12, color: '#374151', margin: '0 0 2px' }}>
              {place}, ngày {todayDMY()}
            </p>
            <p style={{ fontSize: 12.5, fontWeight: 700, color: '#0f2044', margin: '0 0 2px' }}>Đại diện người bệnh / gia đình người bệnh</p>
            <p style={{ fontSize: 11, color: '#64748b', fontStyle: 'italic', margin: '0 0 10px' }}>(Ký và ghi rõ họ tên)</p>

            <div style={{ display: 'flex', justifyContent: 'center' }}>
              <SignCanvas
                onSign={setSigDataURL}
                disabled={readOnly}
                existingSig={active?.signature}
                signerName={active?.signer_name}
                witnessName={active?.witness_name}
                signedAt={active?.signed_at}
              />
            </div>
          </div>
        </div>
      </div>

      {/* ── Footer hành động ── */}
      {!readOnly && active && (
        <div style={{ background: '#fff', border: '1px solid #dde3ef', borderRadius: 10, padding: '12px 16px', display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: 10, flexWrap: 'wrap' }}>
          <div>
            {answered < 6 ? (
              <span style={{ fontSize: 12, color: '#dc2626' }}>Còn {6 - answered} mục cần hoàn thành</span>
            ) : !sigDataURL ? (
              <span style={{ fontSize: 12, color: '#d97706' }}>Đã khai đủ — còn thiếu chữ ký</span>
            ) : (
              <span style={{ fontSize: 12, color: '#15803d', fontWeight: 600 }}>✓ Sẵn sàng ký &amp; lưu</span>
            )}
          </div>
          <div style={{ display: 'flex', gap: 10 }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              <label style={{ fontSize: 11.5, color: '#475569' }}>Địa danh</label>
              <input
                value={place}
                onChange={e => setPlace(e.target.value)}
                style={{ border: '1px solid #dde3ef', borderRadius: 6, padding: '5px 9px', fontSize: 12, fontFamily: 'inherit', width: 110 }}
              />
            </div>
            <button
              onClick={handleSave}
              disabled={saving}
              style={{ padding: '7px 18px', borderRadius: 7, border: '1px solid #dde3ef', background: '#fff', fontSize: 13, cursor: saving ? 'not-allowed' : 'pointer', fontFamily: 'inherit', color: '#374151' }}>
              {saving ? 'Đang lưu…' : 'Lưu nháp'}
            </button>
            <button
              onClick={handleSign}
              disabled={!canSign || saving}
              style={{ padding: '7px 20px', borderRadius: 7, border: 'none', background: canSign && !saving ? ACCENT : '#d1d5db', color: '#fff', fontSize: 13, fontWeight: 700, cursor: canSign && !saving ? 'pointer' : 'not-allowed', fontFamily: 'inherit' }}>
              {saving ? 'Đang ký…' : 'Ký tên & hoàn tất'}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
