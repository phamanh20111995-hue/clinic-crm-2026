import { useEffect } from 'react'
import toast from 'react-hot-toast'
import { IconX } from '@tabler/icons-react'

export const errText = (e, fallback = 'Không lưu được') => {
  const d = e?.response?.data
  const text = Array.isArray(d?.detail) ? d.detail[0] : d?.detail
  if (typeof text === 'string') return text
  return e?.response ? fallback : 'Mất kết nối máy chủ, thử lại sau.'
}
export const showErr = (e, fallback) => toast.error(errText(e, fallback))

export function Head({ title, children }) {
  return <div className="cd-head"><h1>{title}</h1>{children && <div className="cd-r" style={{ display: 'flex', gap: 8 }}>{children}</div>}</div>
}

export function Switch({ checked, onChange, label, disabled }) {
  return <button type="button" role="switch" aria-checked={!!checked} aria-label={label} disabled={disabled} className="cd-sw" onClick={() => onChange(!checked)} />
}

export function Field({ label, help, children }) {
  return <label className="cd-f"><span>{label}</span>{children}{help && <small>{help}</small>}</label>
}

/** Hộp thoại. Enter trong ô nhập = lưu, Esc = đóng. */
export function Dialog({ title, onClose, onSubmit, submitText = 'Lưu', danger, busy, children }) {
  useEffect(() => {
    const esc = (e) => { if (e.key === 'Escape') onClose() }
    document.addEventListener('keydown', esc)
    return () => document.removeEventListener('keydown', esc)
  }, [onClose])
  return (
    <div className="cd-ov" onMouseDown={e => e.target === e.currentTarget && onClose()}>
      <form className="cd-dl" role="dialog" aria-modal="true" aria-label={title} noValidate
        onSubmit={e => { e.preventDefault(); if (!busy) onSubmit() }}>
        <header>{title}<button type="button" className="cd-ib cd-r" aria-label="Đóng" onClick={onClose}><IconX size={18} /></button></header>
        <div className="bd">{children}</div>
        <footer>
          <button type="button" className="cd-btn" onClick={onClose}>Huỷ</button>
          <button className={`cd-btn ${danger ? 'd' : 'p'}`} disabled={busy}>{busy ? 'Đang lưu…' : submitText}</button>
        </footer>
      </form>
    </div>
  )
}

export function Loading() { return <div className="cd-card cd-em">Đang tải…</div> }
export function LoadError({ onRetry }) {
  return <div className="cd-card cd-em">Không tải được dữ liệu.<br /><button className="cd-btn" style={{ marginTop: 10 }} onClick={onRetry}>Tải lại</button></div>
}
