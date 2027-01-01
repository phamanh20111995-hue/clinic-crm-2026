/* Nhóm Kho trong màn Kế toán: bọc các mục kho, nạp sẵn kho mình được xem. Địa chỉ /kho cũ chuyển về đây. */
import { Navigate, useSearchParams } from 'react-router-dom'
import { Body, Empty, Failed, Loading } from '../../components/khung'
import { KhoCtx } from './chung'
import Ton from './Ton'
import Phieu from './Phieu'
import Kiem from './Kiem'
import SoKho from './SoKho'
import Hang from './Hang'
import NhaCungCap from './NhaCungCap'
import DinhMuc from './DinhMuc'

/** Mục kho -> khoá tab ở Kế toán (so, ncc đã có mục khác dùng). */
const KHOA = { ton: 'ton', phieu: 'phieu', kiem: 'kiem', so: 'sokho', hang: 'hang', ncc: 'nhacc', dm: 'dinhmuc' }
const boc = Man => function Muc({ kho, onKho }) {
  if (kho.hong && !kho.du) return <Body><Failed onRetry={kho.tai} /></Body>
  if (!kho.du) return <Body><Loading /></Body>
  if (!kho.du.clinics.length) return <Body><Empty title="Tài khoản chưa được gán cơ sở nào">Nhờ Quản lý gán cơ sở ở Cài đặt, Nhân viên, tài khoản.</Empty></Body>
  const di = (k, them = {}) => onKho(KHOA[k], them)
  return <KhoCtx.Provider value={kho.ctx}><Man onTab={di} moPhieu={id => di('phieu', { phieu: String(id) })} /></KhoCtx.Provider>
}
const X = ['inventory.read'], S = ['inventory.manage']
export const NHOM_KHO = ['k', 'Kho', [['ton', 'Tồn kho', X, boc(Ton), 'kho'], ['phieu', 'Nhập, xuất, chuyển', X, boc(Phieu), 'kho', 'docs'], ['kiem', 'Kiểm kho', X, boc(Kiem), 'kho', 'counts'], ['sokho', 'Sổ kho', X, boc(SoKho), 'kho'], ['hang', 'Hàng hoá', X, boc(Hang), 'kho'], ['nhacc', 'Nhà cung cấp', S, boc(NhaCungCap), 'kho'], ['dinhmuc', 'Định mức dịch vụ', S, boc(DinhMuc), 'kho']]]

export default function KhoPage() {
  const [p] = useSearchParams(), q = new URLSearchParams(p)
  q.set('tab', KHOA[p.get('tab')] ?? 'ton')
  return <Navigate to={`/ketoan?${q}`} replace />
}
