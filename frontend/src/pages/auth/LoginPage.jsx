import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { login } from '../../api/auth'
import { startSession } from '../../store/authStore'
import Spinner from '../../components/ui/Spinner'
import AuthCard, { Err, Lbl, errOf } from './AuthCard'

export default function LoginPage() {
  const navigate = useNavigate()
  const [form, setForm] = useState({ login: '', password: '' })
  const [err, setErr] = useState('')
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (e) => {
    e.preventDefault()
    setLoading(true); setErr('')
    try {
      const { data } = await login(form.login.trim(), form.password)
      startSession(data)
      navigate('/', { replace: true })
    } catch (x) { setErr(errOf(x)) } finally { setLoading(false) }
  }

  return (
    <AuthCard title="Đăng nhập">
      <form onSubmit={handleSubmit} className="space-y-4">
        <Lbl label="Số điện thoại hoặc email"><input name="login" required autoFocus autoComplete="username" className="input" value={form.login} onChange={e => setForm({ ...form, login: e.target.value })} /></Lbl>
        <Lbl label="Mật khẩu"><input type="password" required autoComplete="current-password" className="input" value={form.password} onChange={e => setForm({ ...form, password: e.target.value })} /></Lbl>
        <Err>{err}</Err>
        <button type="submit" disabled={loading} className="btn-primary w-full mt-2 flex items-center justify-center gap-2 py-2.5">{loading && <Spinner size="sm" />}Đăng nhập</button>
        <Link className="block text-center text-sm font-medium text-primary-700" to="/quen-mat-khau">Quên mật khẩu?</Link>
      </form>
    </AuthCard>
  )
}
