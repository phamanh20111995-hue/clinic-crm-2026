import { useState } from 'react'
import { acceptLink } from '../../api/auth'
import { startSession } from '../../store/authStore'
import { Err, Lbl, errOf } from './AuthCard'

/** Hai ô mật khẩu mới. Đặt xong là vào luôn phần mềm. */
export default function PasswordForm({ token, min, submitText }) {
  const [a, setA] = useState(''), [b, setB] = useState(''), [show, setShow] = useState(false), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const send = async (e) => {
    e.preventDefault()
    if (busy) return
    if (a.length < min) return setErr(`Mật khẩu cần ít nhất ${min} ký tự.`)
    if (a !== b) return setErr('Hai lần nhập chưa giống nhau.')
    setBusy(true); setErr('')
    try { const { data } = await acceptLink(token, a); startSession(data); window.location.replace('/') } catch (x) { setErr(errOf(x)); setBusy(false) }
  }
  const type = show ? 'text' : 'password'
  return (
    <form onSubmit={send} className="space-y-4" noValidate>
      <Lbl label="Mật khẩu mới" help={`Ít nhất ${min} ký tự, có cả chữ.`}><input type={type} className="input" autoFocus autoComplete="new-password" value={a} onChange={e => setA(e.target.value)} /></Lbl>
      <Lbl label="Nhập lại mật khẩu"><input type={type} className="input" autoComplete="new-password" value={b} onChange={e => setB(e.target.value)} /></Lbl>
      <label className="flex items-center gap-2 text-sm text-gray-700"><input type="checkbox" checked={show} onChange={e => setShow(e.target.checked)} />Hiện mật khẩu</label>
      <Err>{err}</Err>
      <button disabled={busy} className="btn-primary w-full py-2.5">{busy ? 'Đang lưu…' : submitText}</button>
    </form>
  )
}
