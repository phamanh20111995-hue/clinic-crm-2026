import { useRoleLabel } from '../../store/configStore'
import { createContext, useContext, useEffect, useRef, useState, useCallback } from 'react'
import { IconLock } from '@tabler/icons-react'
import useAuthStore from '../../store/authStore'
import { getUserRole, getRoleAccent } from '../../utils/rolesV2'
import { getLockPinStatus, setLockPin, verifyLockPin } from '../../api/auth'

/**
 * LockProvider — khóa màn hình (v1)
 *  - Khóa tay: gọi lock() từ nút 🔒 trên topbar.
 *  - Tự khóa: sau N phút không thao tác (cấu hình localStorage 'crm-lock-idle-min', mặc định 10, 0 = tắt).
 *  - Mở khóa: nhập lại MẬT KHẨU TÀI KHOẢN (xác thực qua /login, không tạo mã riêng). Phiên làm việc giữ nguyên.
 */
// ⚙️ CÔNG TẮC KHÓA MÀN HÌNH — đang TẮT trong lúc xây dựng phần mềm cho đỡ vướng.
//    Bật lại khi go-live: đổi thành true (cả khóa tay, tự khóa, phím tắt, nút 🔒 sẽ hoạt động lại).
export const LOCK_ENABLED = false

const LockCtx = createContext(null)
export const useLock = () => useContext(LockCtx)

const IDLE_KEY = 'crm-lock-idle-min'
function idleMinutes() {
  const v = parseInt(localStorage.getItem(IDLE_KEY) ?? '10', 10)
  return Number.isNaN(v) ? 10 : v
}

export default function LockProvider({ children }) {
  const user = useAuthStore((s) => s.user)
  const [locked, setLocked] = useState(false)
  const timer = useRef(null)

  const lock = useCallback(() => { if (LOCK_ENABLED && user) setLocked(true) }, [user])

  const resetIdle = useCallback(() => {
    if (timer.current) clearTimeout(timer.current)
    if (!LOCK_ENABLED) return
    const m = idleMinutes()
    if (!user || locked || m <= 0) return
    timer.current = setTimeout(() => setLocked(true), m * 60 * 1000)
  }, [user, locked])

  useEffect(() => {
    if (!LOCK_ENABLED) return
    if (!user) { setLocked(false); return }
    const evs = ['mousemove', 'mousedown', 'keydown', 'touchstart', 'scroll']
    evs.forEach((e) => window.addEventListener(e, resetIdle, { passive: true }))
    resetIdle()
    return () => {
      evs.forEach((e) => window.removeEventListener(e, resetIdle))
      if (timer.current) clearTimeout(timer.current)
    }
  }, [user, resetIdle])

  // Phím tắt khóa nhanh: Ctrl/⌘ + Shift + L
  useEffect(() => {
    if (!LOCK_ENABLED || !user) return
    const onKey = (e) => {
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && (e.key === 'l' || e.key === 'L')) {
        e.preventDefault(); setLocked(true)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [user])

  return (
    <LockCtx.Provider value={{ lock, locked, enabled: LOCK_ENABLED }}>
      {children}
      {LOCK_ENABLED && locked && user && <LockScreen onUnlock={() => { setLocked(false); resetIdle() }} />}
    </LockCtx.Provider>
  )
}

const onlyDigits = (s) => (s || '').replace(/\D/g, '').slice(0, 6)
const pinInputStyle = {
  width: 210, border: '1px solid #334155', background: '#0f172a', color: '#fff',
  borderRadius: 9, padding: '10px 12px', fontSize: 15, letterSpacing: 4, textAlign: 'center',
  outline: 'none',
}

function LockScreen({ onUnlock }) {
  const user = useAuthStore((s) => s.user)
  const logout = useAuthStore((s) => s.logout)
  const role = getUserRole(user)
  const roleLabel = useRoleLabel()
  const accent = getRoleAccent(role)
  const name = user?.display_name || user?.email || ''
  const initial = (name[0] || 'U').toUpperCase()

  // mode: 'loading' | 'setup' (lần đầu, chưa có PIN) | 'unlock' | 'forgot'
  const [mode, setMode] = useState('loading')
  const [pin, setPin] = useState('')
  const [pin2, setPin2] = useState('')      // xác nhận (setup/forgot)
  const [acctPw, setAcctPw] = useState('')  // mật khẩu tài khoản (forgot)
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const inputRef = useRef(null)

  useEffect(() => {
    let alive = true
    getLockPinStatus()
      .then((res) => { if (alive) setMode(res.data?.has_pin ? 'unlock' : 'setup') })
      .catch(() => { if (alive) setMode('unlock') })
    return () => { alive = false }
  }, [])

  useEffect(() => { inputRef.current?.focus() }, [mode])

  const reset = () => { setPin(''); setPin2(''); setAcctPw(''); setErr('') }

  const submit = async (e) => {
    e.preventDefault()
    if (busy) return
    setErr('')

    if (mode === 'unlock') {
      if (pin.length < 4) { setErr('Nhập mã khóa 4–6 số.'); return }
      setBusy(true)
      try { await verifyLockPin(pin); reset(); onUnlock() }
      catch { setErr('Mã khóa không đúng. Thử lại.') }
      finally { setBusy(false) }
      return
    }

    if (mode === 'setup') {
      if (pin.length < 4) { setErr('Mã khóa phải 4–6 số.'); return }
      if (pin !== pin2) { setErr('Hai lần nhập chưa khớp.'); return }
      setBusy(true)
      try { await setLockPin({ pin }); reset(); onUnlock() }
      catch (ex) { setErr(ex?.response?.data?.detail || 'Không lưu được, thử lại.') }
      finally { setBusy(false) }
      return
    }

    if (mode === 'forgot') {
      if (!acctPw) { setErr('Nhập mật khẩu tài khoản.'); return }
      if (pin.length < 4) { setErr('Mã khóa mới phải 4–6 số.'); return }
      if (pin !== pin2) { setErr('Hai lần nhập mã mới chưa khớp.'); return }
      setBusy(true)
      try { await setLockPin({ pin, account_password: acctPw }); reset(); onUnlock() }
      catch (ex) {
        const s = ex?.response?.status
        setErr(s === 403 ? 'Mật khẩu tài khoản không đúng.' : (ex?.response?.data?.detail || 'Không đặt lại được, thử lại.'))
      }
      finally { setBusy(false) }
      return
    }
  }

  const caption =
    mode === 'loading' ? 'Đang kiểm tra…'
    : mode === 'setup' ? 'Tạo mã khóa màn hình (PIN 4–6 số)'
    : mode === 'forgot' ? 'Quên mã — xác minh bằng mật khẩu tài khoản'
    : `${roleLabel} · Màn hình đang khóa`

  const btnLabel = busy ? '…' : mode === 'unlock' ? 'Mở khóa' : mode === 'setup' ? 'Lưu & vào làm việc' : 'Đặt lại & mở khóa'

  return (
    <div style={{
      position: 'fixed', inset: 0, zIndex: 9999,
      background: 'linear-gradient(160deg,#0f172a,#1e293b)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
    }}>
      <form onSubmit={submit} style={{ textAlign: 'center', color: '#fff', width: 340 }}>
        <div style={{
          width: 76, height: 76, borderRadius: '50%', background: accent,
          display: 'flex', alignItems: 'center', justifyContent: 'center',
          fontSize: 28, fontWeight: 700, margin: '0 auto 14px',
        }}>{initial}</div>
        <div style={{ fontSize: 18, fontWeight: 600 }}>{name}</div>
        <div style={{ color: '#94a3b8', fontSize: 12.5, margin: '2px 0 20px', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: 6 }}>
          <IconLock size={13} /> {caption}
        </div>

        {mode === 'loading' ? (
          <div style={{ color: '#64748b', fontSize: 13, padding: 12 }}>…</div>
        ) : (
          <div style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', gap: 10 }}>
            {mode === 'forgot' && (
              <input
                ref={inputRef}
                type="password" autoComplete="off"
                value={acctPw} onChange={(e) => setAcctPw(e.target.value)}
                placeholder="Mật khẩu tài khoản"
                style={{ ...pinInputStyle, letterSpacing: 0, fontSize: 13, textAlign: 'left' }}
              />
            )}

            <input
              ref={mode !== 'forgot' ? inputRef : undefined}
              type="password" inputMode="numeric" autoComplete="off"
              value={pin} onChange={(e) => setPin(onlyDigits(e.target.value))}
              placeholder={mode === 'unlock' ? 'Nhập mã khóa' : mode === 'forgot' ? 'Mã khóa mới' : 'Mã khóa (4–6 số)'}
              style={pinInputStyle}
            />

            {(mode === 'setup' || mode === 'forgot') && (
              <input
                type="password" inputMode="numeric" autoComplete="off"
                value={pin2} onChange={(e) => setPin2(onlyDigits(e.target.value))}
                placeholder="Nhập lại mã khóa"
                style={pinInputStyle}
              />
            )}

            <button type="submit" disabled={busy} style={{
              width: 210, background: busy ? '#4c1d95' : '#6d28d9', color: '#fff', border: 'none',
              borderRadius: 9, padding: '11px 0', fontWeight: 700, cursor: 'pointer', marginTop: 2,
            }}>{btnLabel}</button>
          </div>
        )}

        {err && <div style={{ color: '#f87171', fontSize: 12, marginTop: 10 }}>{err}</div>}

        <div style={{ marginTop: 18, display: 'flex', flexDirection: 'column', gap: 8 }}>
          {mode === 'unlock' && (
            <span onClick={() => { reset(); setMode('forgot') }} style={{ color: '#94a3b8', fontSize: 12, cursor: 'pointer' }}>Quên mã khóa?</span>
          )}
          {mode === 'forgot' && (
            <span onClick={() => { reset(); setMode('unlock') }} style={{ color: '#94a3b8', fontSize: 12, cursor: 'pointer' }}>← Quay lại nhập mã</span>
          )}
          <span onClick={() => logout()} style={{ color: '#64748b', fontSize: 12, cursor: 'pointer' }}>Đăng xuất tài khoản khác</span>
        </div>
      </form>
    </div>
  )
}
