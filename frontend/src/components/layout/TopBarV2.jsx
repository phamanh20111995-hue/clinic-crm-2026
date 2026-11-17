import TopbarTools from './TopbarTools'

export default function TopBarV2({ title, actions, meta }) {
  return (
    <header className="topbar-v2">
      {/* Left */}
      <div className="flex items-center gap-3 flex-1 min-w-0">
        <h1 className="font-semibold text-sm truncate" style={{ color: '#0f2044' }}>
          {title}
        </h1>
        {meta && meta !== 'undefined' && (
          <span className="text-xs text-gray-400 hidden sm:inline">{meta}</span>
        )}
      </div>

      {/* Right — cụm công cụ (tìm kiếm · khóa · trợ giúp · chuông).
          Thẻ avatar/tên đã gỡ vì trùng với sidebar. */}
      <div className="flex items-center gap-2 ml-3">
        {actions}
        <TopbarTools />
      </div>
    </header>
  )
}
