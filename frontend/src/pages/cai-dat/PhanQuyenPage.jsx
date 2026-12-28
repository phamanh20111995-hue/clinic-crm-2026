import { Head } from './ui'
import VaiTroTab from './VaiTroTab'

/** Vai trò, quyền, cột. Người và cơ sở nằm ở trang Nhân viên, tài khoản. */
export default function PhanQuyenPage({ onDirty }) {
  return <><Head title="Phân quyền" /><VaiTroTab onDirty={onDirty} /></>
}
