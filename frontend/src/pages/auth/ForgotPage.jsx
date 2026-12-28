import { useState } from 'react'
import { Link } from 'react-router-dom'
import { askCode, checkCode } from '../../api/auth'
import AuthCard, { Err, Lbl, errOf } from './AuthCard'
import PasswordForm from './PasswordForm'

/** Quên mật khẩu: tài khoản → mã 6 số gửi qua email → mật khẩu mới. */
export default function ForgotPage() {
  const [step, setStep] = useState(1), [login, setLogin] = useState(''), [code, setCode] = useState(''), [info, setInfo] = useState(null), [err, setErr] = useState(''), [busy, setBusy] = useState(false)
  const run = async (fn) => { if (busy) return; setBusy(true); setErr(''); try { await fn() } catch (e) { setErr(errOf(e)) } finally { setBusy(false) } }
  const ask = (e) => { e.preventDefault(); if (!login.trim()) return setErr('Nhập số điện thoại hoặc email.'); run(async () => { const r = await askCode(login.trim()); setInfo(r.data); setStep(2) }) }
  const check = (e) => { e.preventDefault(); if (!/^\d{6}$/.test(code)) return setErr('Mã gồm 6 số.'); run(async () => { const r = await checkCode(login.trim(), code); setInfo(r.data); setStep(3) }) }
  const back = <Link className="block text-center text-sm font-medium text-primary-700" to="/login">Về trang đăng nhập</Link>
  if (step === 3) return <AuthCard title="Đặt mật khẩu mới"><p className="text-sm text-gray-600 mb-4">Đặt xong thì mọi máy đang đăng nhập tài khoản này đều bị thoát ra.</p><PasswordForm token={info.token} min={info.min} submitText="Lưu và vào phần mềm" /></AuthCard>
  if (step === 2) return (
    <AuthCard title="Nhập mã xác thực">
      <p className="text-sm text-gray-600 mb-4">Nếu tài khoản có email, mã 6 số đã được gửi tới đó và dùng được trong {info.minutes} phút. Không thấy thì xem mục thư rác, hoặc nhờ quản lý tạo link.</p>
      <form onSubmit={check} className="space-y-4" noValidate>
        <Lbl label="Mã 6 số"><input className="input" autoFocus inputMode="numeric" autoComplete="one-time-code" maxLength={6} value={code} onChange={e => setCode(e.target.value.replace(/\D/g, ''))} /></Lbl>
        <Err>{err}</Err>
        <button disabled={busy} className="btn-primary w-full py-2.5">{busy ? 'Đang kiểm tra…' : 'Tiếp tục'}</button>
        <button type="button" className="block w-full text-center text-sm font-medium text-primary-700" onClick={() => { setStep(1); setCode(''); setErr('') }}>Nhập lại tài khoản hoặc xin mã mới</button>
      </form>
    </AuthCard>
  )
  return (
    <AuthCard title="Quên mật khẩu">
      <form onSubmit={ask} className="space-y-4" noValidate>
        <Lbl label="Số điện thoại hoặc email đăng nhập" help="Mã xác thực gửi về email của tài khoản. Tài khoản chưa có email thì xin quản lý link đặt lại."><input className="input" autoFocus autoComplete="username" value={login} onChange={e => setLogin(e.target.value)} /></Lbl>
        <Err>{err}</Err>
        <button disabled={busy} className="btn-primary w-full py-2.5">{busy ? 'Đang gửi…' : 'Gửi mã'}</button>
        {back}
      </form>
    </AuthCard>
  )
}
