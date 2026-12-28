import { useEffect, useState } from 'react'
import toast from 'react-hot-toast'
import { getMailbox, testMailbox } from '../../../api/auth'
import { Tag } from '../../../components/khung'
import SaveBar from '../SaveBar'
import { Dialog, LoadError, Loading, Switch, showErr } from '../ui'
import useSettingsForm from '../useSettingsForm'

const ROWS = [
  ['auth.invite_days', 'Hạn của link mời', 'Quá hạn thì link không mở được, phải tạo link mới. Link đặt lại mật khẩu cũng theo hạn này.', 'ngày', 1, 30],
  ['auth.min_password', 'Mật khẩu tối thiểu', 'Áp dụng khi nhân viên đặt hoặc đổi mật khẩu.', 'ký tự', 8, 30],
  ['auth.tries', 'Nhập sai mật khẩu liên tiếp', 'Quá số lần này thì tạm chặn 15 phút. Mã khoá màn hình cũng vậy.', 'lần', 3, 20],
  ['auth.forgot', 'Nhân viên tự lấy lại mật khẩu', 'Bấm Quên mật khẩu ở màn đăng nhập, nhận mã qua email. Người không có email thì xin link từ quản lý.'],
  ['auth.code_minutes', 'Mã xác thực dùng được trong', 'Nhập sai 5 lần thì mã hỏng, phải xin mã mới.', 'phút', 3, 30],
  ['mail'],
  ['auth.need_handover', 'Bắt buộc chọn người nhận việc khi khoá', 'Tắt thì khoá được ngay, khách và việc vẫn đứng tên người cũ cho tới khi chuyển.'],
]

export default function QuyDinhTaiKhoan({ isOwner, onDirty }) {
  const f = useSettingsForm(ROWS.map(r => r[0]).filter(k => k !== 'mail'), null, onDirty)
  if (f.failed) return <LoadError onRetry={f.load} />
  if (!f.info) return <Loading />
  return <>
    {!isOwner && <div className="cd-note">Các mục này chỉ Chủ doanh nghiệp đổi được.</div>}
    <section className="cd-card">{ROWS.map(([k, label, help, unit, min, max]) => k === 'mail' ? <Mailbox key={k} /> : (
      <div className="cd-row" key={k}><div><b>{label}</b><div className="cd-mut cd-sm">{help}</div></div>
        {unit ? <span className="cd-unit"><input className="cd-in num" type="number" min={min} max={max} aria-label={label} disabled={!isOwner} value={f.value(k)} onChange={e => f.set(k, e.target.value === '' ? '' : Number(e.target.value))} />{unit}</span>
          : <Switch label={label} checked={f.value(k)} disabled={!isOwner} onChange={v => f.set(k, v)} />}</div>))}</section>
    <SaveBar form={f} />
  </>
}

function Mailbox() {
  const [m, setM] = useState(null), [how, setHow] = useState(false), [busy, setBusy] = useState(false)
  useEffect(() => { getMailbox().then(r => setM(r.data)).catch(() => {}) }, [])
  const test = async () => { setBusy(true); try { const r = await testMailbox(); toast.success(`Đã gửi thư thử tới ${r.data.to}`) } catch (e) { showErr(e) } finally { setBusy(false) } }
  return <div className="cd-row"><div><b>Kênh gửi mã</b><div className="cd-mut cd-sm">{m?.ready ? `Đang gửi từ ${m.from}.` : 'Email cần nối một hộp thư của phòng khám.'} SMS và Zalo cần đăng ký với nhà cung cấp trước khi làm.</div></div>
    <span className="cd-unit">{m && (m.ready ? <><Tag tone="ok">Email</Tag><button className="cd-btn s" disabled={busy} onClick={test}>{busy ? 'Đang gửi…' : 'Gửi thử'}</button></> : <><Tag tone="wa">Email, chưa nối</Tag><button className="cd-btn s" onClick={() => setHow(true)}>Cách nối</button></>)}<Tag>SMS, chưa nối</Tag><Tag>Zalo, chưa nối</Tag></span>
    {how && <Dialog title="Nối hộp thư gửi mã" width={600} onClose={() => setHow(false)} actions={<button type="button" className="cd-btn p" onClick={() => setHow(false)}>Đã hiểu</button>}>
      <div>Dùng một hộp thư Gmail riêng của phòng khám, không dùng hộp thư cá nhân.</div>
      <ol style={{ margin: 0, paddingLeft: 20, display: 'grid', gap: 6, listStyle: 'decimal' }}>
        <li>Bật xác minh 2 bước cho hộp thư đó, rồi tạo Mật khẩu ứng dụng ở myaccount.google.com/apppasswords.</li>
        <li>Mở file <b>.env</b> trong thư mục phần mềm, thêm hai dòng dưới, thay bằng của phòng khám.</li>
        <li>Tắt rồi chạy lại phần máy chủ, quay lại đây bấm Gửi thử.</li>
      </ol>
      <pre className="cd-in" style={{ height: 'auto', padding: 10, margin: 0, whiteSpace: 'pre-wrap' }}>{'EMAIL_HOST_USER=hopthu@gmail.com\nEMAIL_HOST_PASSWORD=mat-khau-ung-dung'}</pre>
      <div className="cd-mut">Không gửi mật khẩu này cho ai, kể cả trong khung chat.</div>
    </Dialog>}
  </div>
}
