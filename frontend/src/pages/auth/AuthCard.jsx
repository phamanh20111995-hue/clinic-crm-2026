/** Khung chung của các trang chưa đăng nhập: đăng nhập, quên mật khẩu, đặt mật khẩu. */
export default function AuthCard({ title, children }) {
  return (
    <div className="min-h-screen bg-gradient-to-br from-primary-900 via-primary-800 to-primary-600 flex items-center justify-center p-4">
      <div className="w-full max-w-md">
        <div className="text-center mb-8">
          <div className="w-16 h-16 bg-white rounded-2xl flex items-center justify-center text-primary-700 font-bold text-3xl mx-auto mb-4 shadow-lg">C</div>
          <p className="text-2xl font-bold text-white">CRM Phòng Khám</p>
          <p className="text-sm mt-1 opacity-80 text-white">Da liễu + Nha khoa Hà Nội</p>
        </div>
        <div className="bg-white rounded-2xl shadow-2xl p-8">
          <h1 className="text-xl font-semibold text-gray-800 mb-4">{title}</h1>
          {children}
        </div>
      </div>
    </div>
  )
}

export const Lbl = ({ label, help, children }) => (
  <label className="block"><span className="block text-sm font-medium text-gray-700 mb-1">{label}</span>{children}{help && <span className="block text-xs text-gray-500 mt-1">{help}</span>}</label>
)
export const Err = ({ children }) => (children ? <div role="alert" className="text-sm rounded-lg px-3 py-2" style={{ background: '#fde8e8', color: '#b91c1c' }}>{children}</div> : null)
export const errOf = (e) => [e.response?.data?.detail].flat()[0] || (e.response ? 'Có lỗi, thử lại sau.' : 'Mất kết nối máy chủ, thử lại sau.')
