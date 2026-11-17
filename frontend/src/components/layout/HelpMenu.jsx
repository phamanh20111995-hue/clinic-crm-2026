import { useState, useRef, useEffect } from 'react'
import toast from 'react-hot-toast'
import {
  IconHelpCircle, IconBook2, IconKeyboard, IconSparkles, IconBug, IconX,
} from '@tabler/icons-react'
import useAuthStore from '../../store/authStore'
import { getUserRole, getRoleLabel } from '../../utils/rolesV2'
import { createIssue } from '../../api/support'

/* ───────────────────────── Dữ liệu tĩnh ───────────────────────── */
export const APP_VERSION = '1.1.0'

const CHANGELOG = [
  {
    v: '1.1.0', date: '16/11/2026', tag: 'Gói Topbar',
    items: [
      'Thêm cụm công cụ góc phải: Tìm kiếm, Khóa màn hình, Trợ giúp, Thông báo.',
      'Khóa màn hình: khóa tay (Ctrl/⌘+Shift+L) hoặc tự khóa khi rảnh; mở lại bằng mật khẩu.',
      'Menu Trợ giúp: Hướng dẫn sử dụng, Phím tắt, Có gì mới, Báo cáo sự cố.',
      'Gỡ thẻ tài khoản trùng ở góc phải (đã có ở sidebar).',
    ],
  },
  {
    v: '1.0.0', date: '10/2026', tag: 'Nền tảng',
    items: [
      'Giao diện v2: sidebar điều hướng, topbar, subnav theo bộ phận.',
      'Các khu làm việc: Tele/Data, Lễ tân, Sale, Kế toán, Marketing, CSKH, KPI, HCNS...',
      'Thông báo thời gian thực, hồ sơ khách hàng, lịch làm việc.',
    ],
  },
]

const SHORTCUTS = [
  { keys: ['Ctrl/⌘', 'Shift', 'L'], label: 'Khóa màn hình ngay' },
  { keys: ['Esc'], label: 'Đóng cửa sổ / menu đang mở' },
]

const HELP_ARTICLES = [
  { t: 'Tổng quan giao diện', b: 'Thanh dọc bên trái là điều hướng chính giữa các khu làm việc. Thanh ngang trên cùng (topbar) hiển thị tên màn hình, công cụ tìm kiếm, khóa màn hình, trợ giúp và chuông thông báo. Ngay dưới topbar là các tab con (subnav) của từng bộ phận.' },
  { t: 'Khóa màn hình', b: 'Bấm biểu tượng ổ khóa trên topbar (hoặc Ctrl/⌘+Shift+L) để khóa ngay khi rời chỗ. Màn hình cũng tự khóa sau một khoảng không thao tác. Mở lại bằng chính mật khẩu tài khoản — phiên làm việc và dữ liệu đang mở được giữ nguyên.' },
  { t: 'Thông báo', b: 'Chuông ở góc phải hiện số việc/thông báo chưa đọc. Bấm vào từng mục để nhảy tới đúng màn hình liên quan (việc được giao, hợp đồng duyệt, lịch...). Bấm “Đọc tất cả” để xoá chấm chưa đọc.' },
  { t: 'Báo cáo sự cố', b: 'Gặp lỗi hoặc cần hỗ trợ: mở Trợ giúp → Báo cáo sự cố, mô tả ngắn gọn và chọn mức độ. Hệ thống tự đính kèm thông tin kỹ thuật an toàn (màn hình đang mở, phiên bản, trình duyệt) để người phụ trách xử lý nhanh — KHÔNG gửi kèm mật khẩu hay dữ liệu khách hàng.' },
]

/* ───────────────────────── Thu thập ngữ cảnh AN TOÀN ───────────────────────── */
function safeContext() {
  const ua = navigator.userAgent || ''
  const browser =
    /Edg\//.test(ua) ? 'Edge' :
    /OPR\//.test(ua) ? 'Opera' :
    /Chrome\//.test(ua) ? 'Chrome' :
    /Firefox\//.test(ua) ? 'Firefox' :
    /Safari\//.test(ua) ? 'Safari' : 'Khác'
  const os =
    /Windows/.test(ua) ? 'Windows' :
    /Mac OS X|Macintosh/.test(ua) ? 'macOS' :
    /Android/.test(ua) ? 'Android' :
    /iPhone|iPad|iPod/.test(ua) ? 'iOS' :
    /Linux/.test(ua) ? 'Linux' : 'Khác'
  return {
    route: window.location.pathname,          // chỉ path, KHÔNG kèm query (tránh lộ id)
    app_version: APP_VERSION,
    browser, os,
    screen: `${window.innerWidth}×${window.innerHeight}`,
  }
  // Tuyệt đối KHÔNG gửi: token, cookie, localStorage, mật khẩu, dữ liệu khách hàng.
}

/* ═══════════════════════════ Menu Trợ giúp ═══════════════════════════ */
export default function HelpMenu() {
  const [open, setOpen] = useState(false)
  const [view, setView] = useState(null)   // 'guide' | 'shortcuts' | 'changelog' | 'issue'
  const ref = useRef(null)

  const latest = CHANGELOG[0].v
  const [seen, setSeen] = useState(() => {
    try { return localStorage.getItem('crm-changelog-seen') === latest } catch { return true }
  })

  useEffect(() => {
    if (!open) return
    const h = (e) => { if (ref.current && !ref.current.contains(e.target)) setOpen(false) }
    document.addEventListener('mousedown', h)
    return () => document.removeEventListener('mousedown', h)
  }, [open])

  const openChangelog = () => {
    setView('changelog'); setOpen(false)
    try { localStorage.setItem('crm-changelog-seen', latest) } catch {}
    setSeen(true)
  }

  const Item = ({ icon, label, onClick, badge }) => (
    <button
      onClick={onClick}
      style={{
        display: 'flex', alignItems: 'center', gap: 10, width: '100%',
        padding: '9px 14px', background: 'none', border: 'none', cursor: 'pointer',
        fontSize: 13, color: '#1e293b', textAlign: 'left',
      }}
      onMouseEnter={(e) => (e.currentTarget.style.background = '#f8fafc')}
      onMouseLeave={(e) => (e.currentTarget.style.background = 'none')}
    >
      {icon}
      <span style={{ flex: 1 }}>{label}</span>
      {badge && (
        <span style={{ fontSize: 9, fontWeight: 700, color: '#fff', background: '#dc2626', borderRadius: 99, padding: '1px 6px' }}>Mới</span>
      )}
    </button>
  )

  return (
    <>
      <div ref={ref} style={{ position: 'relative' }}>
        <button
          onClick={() => setOpen((v) => !v)}
          title="Trợ giúp"
          aria-label="Trợ giúp"
          style={{
            position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center',
            width: 32, height: 32, borderRadius: 8, border: '1px solid #dde3ef',
            background: open ? '#f8fafc' : '#fff', cursor: 'pointer', flexShrink: 0,
          }}
        >
          <IconHelpCircle size={17} stroke={1.9} color="#64748b" />
          {!seen && (
            <span style={{ position: 'absolute', top: -3, right: -3, width: 9, height: 9, borderRadius: '50%', background: '#dc2626', border: '1.5px solid #fff' }} />
          )}
        </button>

        {open && (
          <div style={{
            position: 'absolute', top: 38, right: 0, zIndex: 300, width: 240,
            background: '#fff', borderRadius: 12, border: '1px solid #dde3ef',
            boxShadow: '0 8px 32px rgba(0,0,0,.12)', overflow: 'hidden', padding: '5px 0',
          }}>
            <Item icon={<IconBook2 size={17} stroke={1.8} color="#6d28d9" />} label="Hướng dẫn sử dụng" onClick={() => { setView('guide'); setOpen(false) }} />
            <Item icon={<IconKeyboard size={17} stroke={1.8} color="#0369a1" />} label="Phím tắt" onClick={() => { setView('shortcuts'); setOpen(false) }} />
            <Item icon={<IconSparkles size={17} stroke={1.8} color="#d97706" />} label="Có gì mới" onClick={openChangelog} badge={!seen} />
            <div style={{ height: 1, background: '#f1f5f9', margin: '4px 0' }} />
            <Item icon={<IconBug size={17} stroke={1.8} color="#dc2626" />} label="Báo cáo sự cố" onClick={() => { setView('issue'); setOpen(false) }} />
          </div>
        )}
      </div>

      {view === 'guide'     && <HelpPanel onClose={() => setView(null)} />}
      {view === 'shortcuts' && <ShortcutModal onClose={() => setView(null)} />}
      {view === 'changelog' && <ChangelogModal onClose={() => setView(null)} />}
      {view === 'issue'     && <IssueReportModal onClose={() => setView(null)} />}
    </>
  )
}

/* ───────────────────────── Khung modal dùng chung ───────────────────────── */
function Overlay({ children, onClose }) {
  useEffect(() => {
    const h = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [onClose])
  return (
    <div onMouseDown={onClose} style={{
      position: 'fixed', inset: 0, zIndex: 9000, background: 'rgba(15,23,42,.45)',
      display: 'flex', alignItems: 'center', justifyContent: 'center', padding: 16,
    }}>
      <div onMouseDown={(e) => e.stopPropagation()}>{children}</div>
    </div>
  )
}

function ModalHead({ title, onClose }) {
  return (
    <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '14px 18px', borderBottom: '1px solid #f1f5f9' }}>
      <div style={{ fontSize: 15, fontWeight: 700, color: '#0f2044' }}>{title}</div>
      <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', color: '#94a3b8', display: 'flex' }}><IconX size={18} /></button>
    </div>
  )
}

/* ───────────────────────── Hướng dẫn (panel trượt phải) ───────────────────────── */
function HelpPanel({ onClose }) {
  useEffect(() => {
    const h = (e) => { if (e.key === 'Escape') onClose() }
    window.addEventListener('keydown', h)
    return () => window.removeEventListener('keydown', h)
  }, [onClose])
  return (
    <div onMouseDown={onClose} style={{ position: 'fixed', inset: 0, zIndex: 9000, background: 'rgba(15,23,42,.35)' }}>
      <div onMouseDown={(e) => e.stopPropagation()} style={{
        position: 'absolute', top: 0, right: 0, height: '100%', width: 'min(420px,92vw)',
        background: '#fff', boxShadow: '-8px 0 32px rgba(0,0,0,.14)', display: 'flex', flexDirection: 'column',
      }}>
        <ModalHead title="Hướng dẫn sử dụng" onClose={onClose} />
        <div style={{ padding: 18, overflowY: 'auto' }}>
          {HELP_ARTICLES.map((a, i) => (
            <div key={i} style={{ marginBottom: 16 }}>
              <div style={{ fontSize: 13.5, fontWeight: 700, color: '#0f2044', marginBottom: 4 }}>{a.t}</div>
              <div style={{ fontSize: 12.5, color: '#475569', lineHeight: 1.6 }}>{a.b}</div>
            </div>
          ))}
          <div style={{ marginTop: 8, padding: 12, background: '#f8fafc', borderRadius: 8, fontSize: 11.5, color: '#64748b' }}>
            Cần hỗ trợ thêm? Mở <b>Trợ giúp → Báo cáo sự cố</b> để gửi yêu cầu tới người phụ trách.
          </div>
        </div>
      </div>
    </div>
  )
}

/* ───────────────────────── Phím tắt ───────────────────────── */
function ShortcutModal({ onClose }) {
  return (
    <Overlay onClose={onClose}>
      <div style={{ width: 'min(400px,92vw)', background: '#fff', borderRadius: 14, overflow: 'hidden' }}>
        <ModalHead title="Phím tắt" onClose={onClose} />
        <div style={{ padding: 18 }}>
          {SHORTCUTS.map((s, i) => (
            <div key={i} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', padding: '8px 0', borderBottom: i < SHORTCUTS.length - 1 ? '1px solid #f1f5f9' : 'none' }}>
              <span style={{ fontSize: 13, color: '#334155' }}>{s.label}</span>
              <span style={{ display: 'flex', gap: 4 }}>
                {s.keys.map((k, j) => (
                  <kbd key={j} style={{ fontSize: 11, fontWeight: 600, color: '#0f2044', background: '#f1f5f9', border: '1px solid #dde3ef', borderRadius: 5, padding: '2px 7px' }}>{k}</kbd>
                ))}
              </span>
            </div>
          ))}
        </div>
      </div>
    </Overlay>
  )
}

/* ───────────────────────── Có gì mới (changelog) ───────────────────────── */
function ChangelogModal({ onClose }) {
  return (
    <Overlay onClose={onClose}>
      <div style={{ width: 'min(460px,92vw)', maxHeight: '82vh', background: '#fff', borderRadius: 14, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        <ModalHead title="🎉 Có gì mới" onClose={onClose} />
        <div style={{ padding: 18, overflowY: 'auto' }}>
          {CHANGELOG.map((c, i) => (
            <div key={i} style={{ marginBottom: 18 }}>
              <div style={{ display: 'flex', alignItems: 'center', gap: 8, marginBottom: 8 }}>
                <span style={{ fontSize: 13, fontWeight: 700, color: '#6d28d9' }}>v{c.v}</span>
                <span style={{ fontSize: 10, fontWeight: 600, color: '#6d28d9', background: '#f3e8ff', borderRadius: 99, padding: '1px 8px' }}>{c.tag}</span>
                <span style={{ fontSize: 11, color: '#94a3b8' }}>{c.date}</span>
              </div>
              <ul style={{ margin: 0, paddingLeft: 18 }}>
                {c.items.map((it, j) => (
                  <li key={j} style={{ fontSize: 12.5, color: '#475569', lineHeight: 1.7 }}>{it}</li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </div>
    </Overlay>
  )
}

/* ───────────────────────── Báo cáo sự cố ───────────────────────── */
const ISSUE_TYPES = [
  { v: 'bug', label: 'Lỗi phần mềm' },
  { v: 'support', label: 'Cần hỗ trợ' },
  { v: 'idea', label: 'Góp ý / đề xuất' },
]
const SEVERITIES = [
  { v: 'low', label: 'Nhẹ', color: '#16a34a' },
  { v: 'medium', label: 'Vừa', color: '#d97706' },
  { v: 'high', label: 'Nghiêm trọng', color: '#dc2626' },
]

function IssueReportModal({ onClose }) {
  const user = useAuthStore((s) => s.user)
  const role = getUserRole(user)
  const [type, setType] = useState('bug')
  const [severity, setSeverity] = useState('medium')
  const [desc, setDesc] = useState('')
  const [busy, setBusy] = useState(false)
  const ctx = useRef(safeContext()).current

  const submit = async () => {
    if (desc.trim().length < 5) { toast.error('Mô tả ngắn quá, bạn thêm vài dòng nhé.'); return }
    setBusy(true)
    try {
      await createIssue({ type, severity, description: desc.trim(), context: ctx })
      toast.success('Đã gửi báo cáo. Cảm ơn bạn!')
      onClose()
    } catch (e) {
      const msg = e?.response?.status === 404
        ? 'Chức năng đang được bật ở máy chủ, thử lại sau ít phút.'
        : 'Không gửi được, vui lòng thử lại.'
      toast.error(msg)
    } finally { setBusy(false) }
  }

  return (
    <Overlay onClose={onClose}>
      <div style={{ width: 'min(480px,94vw)', maxHeight: '88vh', background: '#fff', borderRadius: 14, overflow: 'hidden', display: 'flex', flexDirection: 'column' }}>
        <ModalHead title="Báo cáo sự cố" onClose={onClose} />
        <div style={{ padding: 18, overflowY: 'auto' }}>
          {/* Loại */}
          <div style={{ fontSize: 12, fontWeight: 600, color: '#475569', marginBottom: 6 }}>Loại</div>
          <div style={{ display: 'flex', gap: 8, marginBottom: 14 }}>
            {ISSUE_TYPES.map((t) => (
              <button key={t.v} onClick={() => setType(t.v)} style={{
                flex: 1, padding: '7px 4px', fontSize: 12, fontWeight: 600, cursor: 'pointer',
                borderRadius: 8, border: `1px solid ${type === t.v ? '#6d28d9' : '#dde3ef'}`,
                background: type === t.v ? '#f3e8ff' : '#fff', color: type === t.v ? '#6d28d9' : '#64748b',
              }}>{t.label}</button>
            ))}
          </div>

          {/* Mức độ */}
          <div style={{ fontSize: 12, fontWeight: 600, color: '#475569', marginBottom: 6 }}>Mức độ</div>
          <div style={{ display: 'flex', gap: 8, marginBottom: 14 }}>
            {SEVERITIES.map((s) => (
              <button key={s.v} onClick={() => setSeverity(s.v)} style={{
                flex: 1, padding: '7px 4px', fontSize: 12, fontWeight: 600, cursor: 'pointer',
                borderRadius: 8, border: `1px solid ${severity === s.v ? s.color : '#dde3ef'}`,
                background: severity === s.v ? `${s.color}14` : '#fff', color: severity === s.v ? s.color : '#64748b',
              }}>{s.label}</button>
            ))}
          </div>

          {/* Mô tả */}
          <div style={{ fontSize: 12, fontWeight: 600, color: '#475569', marginBottom: 6 }}>Mô tả</div>
          <textarea
            value={desc} onChange={(e) => setDesc(e.target.value)} rows={4}
            placeholder="Bạn đang làm gì thì gặp sự cố? Mô tả càng rõ càng xử lý nhanh."
            style={{ width: '100%', border: '1px solid #dde3ef', borderRadius: 8, padding: '10px 12px', fontSize: 13, resize: 'vertical', outline: 'none', fontFamily: 'inherit' }}
          />

          {/* Ngữ cảnh tự đính kèm */}
          <div style={{ marginTop: 14, padding: 12, background: '#f8fafc', borderRadius: 8, border: '1px solid #f1f5f9' }}>
            <div style={{ fontSize: 11, fontWeight: 600, color: '#64748b', marginBottom: 6 }}>Tự đính kèm (an toàn)</div>
            <div style={{ fontSize: 11, color: '#64748b', lineHeight: 1.7 }}>
              Màn hình: <b>{ctx.route}</b> · Phiên bản: <b>{ctx.app_version}</b><br />
              {ctx.browser} · {ctx.os} · {ctx.screen} · {getRoleLabel(role)}
            </div>
            <div style={{ fontSize: 10.5, color: '#94a3b8', marginTop: 6 }}>
              Không gửi kèm mật khẩu, cookie hay dữ liệu khách hàng.
            </div>
          </div>
        </div>
        <div style={{ padding: '12px 18px', borderTop: '1px solid #f1f5f9', display: 'flex', justifyContent: 'flex-end', gap: 8 }}>
          <button onClick={onClose} className="btn-secondary">Hủy</button>
          <button onClick={submit} disabled={busy} className="btn-primary">{busy ? 'Đang gửi...' : 'Gửi báo cáo'}</button>
        </div>
      </div>
    </Overlay>
  )
}
