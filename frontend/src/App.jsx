import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom'
import { Toaster } from 'react-hot-toast'
import useAuthStore from './store/authStore'
import { getUserRole, getHomeRoute, getNavItems, SETTINGS_PERMS } from './utils/rolesV2'

import useConfigStore, { useCan } from './store/configStore'
import RequirePerm      from './components/common/RequirePerm'
import LoginPage        from './pages/auth/LoginPage'
import ForgotPage       from './pages/auth/ForgotPage'
import InvitePage       from './pages/auth/InvitePage'
import LayoutDemoPage   from './pages/demo/LayoutDemoPage'
import TelePage         from './pages/tele/TelePage'
import TrucPage from './pages/trucpage/TrucPage'
import CustomersPage    from './pages/customers/CustomersPage'
import AppointmentsPage from './pages/appointments/AppointmentsPage'
import RoomsPage        from './pages/rooms/RoomsPage'
import ContractsPage    from './pages/contracts/ContractsPage'
import SalaryPage       from './pages/salary/SalaryPage'
import LetanPage        from './pages/letan/LetanPage'
import BacSiPage        from './pages/bacsi/BacSiPage'
import TongQuanPage     from './pages/baocao/TongQuanPage'
import BaoCaoPage       from './pages/baocao/BaoCaoPage'
import ChatPage         from './pages/chat/ChatPage'
import CustomerDetailPage from './pages/customer-detail/CustomerDetailPage'
import SalePage          from './pages/sale/SalePage'
import KetoanPage        from './pages/ketoan/KetoanPage'
import KhoPage           from './pages/kho/KhoPage'
import MarketingPage     from './pages/marketing/MarketingPage'
import SeedingPage       from './pages/seeding/SeedingPage'
import CskhPage          from './pages/cskh/CskhPage'
import SchedulePage      from './pages/schedule/SchedulePage'
import HcnsPage          from './pages/hcns/HcnsPage'
import MeProfilePage     from './pages/me/MeProfilePage'
import PlaceholderPage   from './components/common/PlaceholderPage'
import CaiDatPage       from './pages/cai-dat/CaiDatPage'
import LockProvider      from './components/layout/LockProvider'
import IntakePage        from './pages/intake/IntakePage'
import ChupPage          from './pages/anh/ChupPage'
import KhoAnhPage        from './pages/anh/KhoAnhPage'
import KhamDetailPage   from './pages/kham/KhamDetailPage'

function PrivateRoute({ children, perm }) {
  const user = useAuthStore(s => s.user)
  if (!user) return <Navigate to="/login" replace />
  return perm ? <RequirePerm perm={perm}>{children}</RequirePerm> : children
}

// Redirect `/` to each role's home screen instead of the old v1 Dashboard
function HomeRedirect() {
  const user = useAuthStore(s => s.user)
  if (!user) return <Navigate to="/login" replace />
  return <HomeOf role={getUserRole(user)} />
}

// Màn chính của vai; màn đó bị tắt quyền thì về Tổng quan
function HomeOf({ role }) {
  const can = useCan()
  const ready = useConfigStore(s => s.perms || s.failed)
  if (!ready) return null
  const home = getHomeRoute(role)
  return <Navigate to={getNavItems(can).some(i => i.path === home) ? home : can('reports.read') ? '/kpi' : '/me'} replace />
}

// Shortcut: shell page bọc PrivateRoute
const Shell = (title, subtitle, icon, perm = 'screen.new') => (
  <PrivateRoute perm={perm}><PlaceholderPage title={title} subtitle={subtitle} icon={icon} /></PrivateRoute>
)

export default function App() {
  return (
    <BrowserRouter>
      <Toaster
        position="bottom-center"
        containerStyle={{ bottom: 58 }}
        toastOptions={{
          duration: 3000,
          style: { fontSize: '14px', maxWidth: '380px' },
          success: { iconTheme: { primary: '#16a34a', secondary: '#fff' } },
          error:   { iconTheme: { primary: '#dc2626', secondary: '#fff' } },
        }}
      />
      <LockProvider>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/quen-mat-khau" element={<ForgotPage />} />
        <Route path="/moi/:token" element={<InvitePage />} />

        {/* Trang khách tự khai — CÔNG KHAI, không cần đăng nhập */}
        <Route path="/intake" element={<IntakePage />} />
        {/* Máy chụp ảnh trên điện thoại, mở bằng mã QR của một buổi */}
        <Route path="/chup" element={<ChupPage />} />

        {/* Root → role-based redirect */}
        <Route path="/" element={<HomeRedirect />} />

        {/* ── v2 screens ── */}
        <Route path="/tele"         element={<PrivateRoute perm={['screen.tele', 'screen.truc']}><TelePage /></PrivateRoute>} />
        <Route path="/truc-page"    element={<PrivateRoute perm="screen.truc"><TrucPage /></PrivateRoute>} />
        <Route path="/letan"        element={<PrivateRoute perm="screen.letan"><LetanPage /></PrivateRoute>} />
        <Route path="/sale"         element={<PrivateRoute perm="screen.sale"><SalePage /></PrivateRoute>} />
        <Route path="/kho"          element={<PrivateRoute perm="screen.ketoan"><KhoPage /></PrivateRoute>} />
        <Route path="/ketoan"       element={<PrivateRoute perm="screen.ketoan"><KetoanPage /></PrivateRoute>} />
        <Route path="/seeding"      element={<PrivateRoute perm="screen.seeding"><SeedingPage /></PrivateRoute>} />
        <Route path="/marketing"    element={<PrivateRoute perm="screen.marketing"><MarketingPage /></PrivateRoute>} />
        <Route path="/cskh"         element={<PrivateRoute perm="screen.cskh"><CskhPage /></PrivateRoute>} />
        <Route path="/kpi"          element={<PrivateRoute perm="reports.read"><TongQuanPage /></PrivateRoute>} />
        <Route path="/customers"    element={<PrivateRoute perm="screen.customers"><CustomersPage /></PrivateRoute>} />
        <Route path="/anh-khach"    element={<PrivateRoute perm={['photos.all', 'photos.library', 'photos.approve']}><KhoAnhPage /></PrivateRoute>} />
        <Route path="/customers/:id"element={<PrivateRoute><CustomerDetailPage /></PrivateRoute>} />
        <Route path="/kham/:id"     element={<PrivateRoute><KhamDetailPage /></PrivateRoute>} />
        <Route path="/chat"         element={<PrivateRoute><ChatPage /></PrivateRoute>} />
        <Route path="/lich-lam-viec" element={<PrivateRoute><SchedulePage /></PrivateRoute>} />

        {/* ── HCNS workspace (mới) ── */}
        <Route path="/hcns"         element={<PrivateRoute perm="screen.hcns"><HcnsPage /></PrivateRoute>} />

        {/* ── Thông tin của tôi (self-service cá nhân) ── */}
        <Route path="/me"           element={<PrivateRoute><MeProfilePage /></PrivateRoute>} />

        {/* ── Module shell mới (Phase A — chưa nối backend) ── */}
        <Route path="/data"        element={Shell('Data', 'Quản lý data thô theo nguồn — tách từ Tele (cùng nguồn dữ liệu, khác view).', '🔀', 'screen.data')} />
        <Route path="/bac-si-ktv"  element={<PrivateRoute perm="screen.bskt"><BacSiPage /></PrivateRoute>} />
        <Route path="/quan-ly"     element={Shell('Quản lý', 'Khu điều hành của Quản lý cơ sở.', '🛡️', 'screen.quanly')} />
        <Route path="/live-chat"   element={<Navigate to="/truc-page" replace />} />
        <Route path="/rio-rewards" element={Shell('RIO Rewards', 'Loyalty khách hàng: tích điểm, ví điểm, hạng, đổi quà, voucher, referral.', '🎁')} />
        <Route path="/rnd"         element={Shell('R&D', 'Nghiên cứu & phát triển dịch vụ/phác đồ: đề tài, SOP, pilot, safety.', '🧪')} />
        <Route path="/ai-hub"      element={Shell('AI Hub', 'Trung tâm công cụ AI dùng chung toàn CRM.', '🤖')} />
        <Route path="/bao-cao"     element={<PrivateRoute perm="reports.more"><BaoCaoPage /></PrivateRoute>} />
        <Route path="/ket-noi"     element={Shell('Kết nối kênh', 'Kết nối Facebook, Zalo, Website, payment gateway...', '🔌')} />
        <Route path="/du-lieu"     element={Shell('Dữ liệu & Danh mục', 'Quản lý danh mục dùng chung: nguồn, tỉnh/thành, nhóm KH, dịch vụ...', '🗂️')} />
        <Route path="/cai-dat"     element={<PrivateRoute perm={SETTINGS_PERMS}><CaiDatPage /></PrivateRoute>} />

        {/* ── v1 screens kept alive (not linked from sidebar) ── */}
        <Route path="/tele-queue"   element={<Navigate to="/tele?tab=viec" replace />} />
        <Route path="/appointments" element={<PrivateRoute perm="screen.letan"><AppointmentsPage /></PrivateRoute>} />
        <Route path="/rooms"        element={<PrivateRoute perm="screen.letan"><RoomsPage /></PrivateRoute>} />
        <Route path="/contracts"    element={<PrivateRoute perm="contracts.read"><ContractsPage /></PrivateRoute>} />
        <Route path="/attendance"   element={<Navigate to="/lich-lam-viec" replace />} />
        <Route path="/salary"       element={<PrivateRoute><SalaryPage /></PrivateRoute>} />
        <Route path="/dashboard"    element={<Navigate to="/kpi" replace />} />
        <Route path="/layout-demo"  element={<PrivateRoute><LayoutDemoPage /></PrivateRoute>} />

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
      </LockProvider>
    </BrowserRouter>
  )
}
