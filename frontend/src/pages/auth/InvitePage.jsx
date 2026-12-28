import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { checkLink } from '../../api/auth'
import useAuthStore from '../../store/authStore'
import AuthCard, { Err, errOf } from './AuthCard'
import PasswordForm from './PasswordForm'

/** /moi/<mã>: nhân viên tự đặt mật khẩu qua link mời hoặc link đặt lại. */
export default function InvitePage() {
  const { token } = useParams(), [d, setD] = useState(null), [err, setErr] = useState('')
  const [now] = useState(() => useAuthStore.getState().user)
  useEffect(() => { checkLink(token).then(r => setD(r.data)).catch(e => setErr(errOf(e))) }, [token])
  if (err) return <AuthCard title="Không mở được link"><div className="space-y-4"><Err>{err}</Err><Link className="text-sm font-medium text-primary-700" to="/login">Về trang đăng nhập</Link></div></AuthCard>
  if (!d) return <AuthCard title="Đang mở link…" />
  return (
    <AuthCard title={d.slot ? `Dùng thử: ${d.name}` : `Chào ${d.name}`}>
      <p className="text-sm text-gray-600 mb-4">
        {d.slot ? <>Vị trí này chưa có người. Đặt mật khẩu tạm để xem vai {d.role} thấy gì. Lần sau đăng nhập bằng <b>{d.username}</b>.</>
          : <>{d.kind === 'dat_lai' ? 'Đặt mật khẩu mới. Các máy đang đăng nhập tài khoản này sẽ bị thoát ra.' : 'Đặt mật khẩu để vào phần mềm.'} Lần sau đăng nhập bằng <b>{d.phone || d.email}</b>{d.phone && d.email && <> hoặc <b>{d.email}</b></>}.</>}
      </p>
      {now && <p className="text-sm rounded-lg px-3 py-2 mb-4" style={{ background: '#fdefd9', color: '#78350f' }}>Trình duyệt này đang đăng nhập <b>{now.display_name}</b>. Đặt xong sẽ chuyển sang {d.name}. Muốn giữ cả hai thì mở link trong cửa sổ ẩn danh.</p>}
      <PasswordForm token={token} min={d.min} submitText="Đặt mật khẩu và vào phần mềm" />
    </AuthCard>
  )
}
