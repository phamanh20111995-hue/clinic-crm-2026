import AppLayout from '../layout/AppLayout'
import useConfigStore, { useCan } from '../../store/configStore'

/** Chặn cả màn khi không có quyền nào trong `perm` (chuỗi hoặc mảng). */
export default function RequirePerm({ perm, children }) {
  const can = useCan()
  const { perms, failed, reload } = useConfigStore()
  if (perms && can(...[perm].flat())) return children
  return (
    <AppLayout title="">
      <div role="status" style={{ padding: '20vh 20px', textAlign: 'center', color: '#64748b', fontSize: 13 }}>
        {perms ? <>
          <div style={{ fontSize: 15, fontWeight: 700, color: '#0f2044', marginBottom: 4 }}>Bạn không có quyền vào màn này</div>
          Cần dùng thì nhờ Quản lý bật quyền trong Cài đặt, mục Phân quyền.
        </> : failed ? <>
          Không tải được quyền của bạn.<br />
          <button onClick={() => reload().catch(() => {})} style={{ marginTop: 10, padding: '7px 14px', borderRadius: 8, border: '1px solid #cfd7e5', background: '#fff', cursor: 'pointer', fontFamily: 'inherit' }}>Tải lại</button>
        </> : 'Đang tải…'}
      </div>
    </AppLayout>
  )
}
