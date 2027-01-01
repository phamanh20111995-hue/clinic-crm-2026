import { useState, useEffect } from 'react'
import { createPortal } from 'react-dom'
import toast from 'react-hot-toast'
import './order.css'

export const errOf = (e, fallback = 'Không lưu được, thử lại.') => {
  if (!e?.response) return 'Mất kết nối máy chủ, thử lại sau.'
  const d = e.response.data?.detail
  return (Array.isArray(d) ? d[0] : d) || fallback
}

/** Hộp xác nhận: nói rõ chuyện sẽ xảy ra, bắt ghi lý do. onSubmit(reason) trả promise. */
export default function OrderDialog({ title, submitText, danger, reasonLabel = 'Lý do', reason0 = '', needReason = true, ready = true, onSubmit, onClose, children }) {
  const [reason, setReason] = useState(reason0)
  const [busy, setBusy] = useState(false)
  useEffect(() => {
    const esc = e => { if (e.key === 'Escape') { e.stopPropagation(); onClose() } }
    document.addEventListener('keydown', esc, true)
    return () => document.removeEventListener('keydown', esc, true)
  }, [onClose])
  const ok = ready && !busy && (!needReason || reason.trim())
  const submit = e => {
    e.preventDefault()
    if (!ok) return
    setBusy(true)
    onSubmit(reason.trim()).then(onClose).catch(err => { toast.error(errOf(err)); setBusy(false) })
  }
  return createPortal(
    <div className="od-ov od-mid" onMouseDown={e => { e.stopPropagation(); if (e.target === e.currentTarget) onClose() }} onClick={e => e.stopPropagation()}>
      <form className="od-dl" role="dialog" aria-modal="true" aria-label={title} onSubmit={submit}>
        <h2>{title}</h2>
        <div className="od-dlb">
          {children}
          {needReason && <label className="od-f"><span>{reasonLabel} (bắt buộc)</span><textarea autoFocus rows={3} maxLength={255} value={reason} onChange={e => setReason(e.target.value)} /></label>}
        </div>
        <footer><button type="button" className="od-x" onClick={onClose}>Đóng</button><button className={`od-x ${danger ? 'r' : 'p'}`} disabled={!ok}>{busy ? 'Đang lưu…' : submitText}</button></footer>
      </form>
    </div>, document.body)
}
