/* Màn Kế toán: 7 nhóm, mỗi nhóm vài mục. Mục nào không có quyền thì không hiện. */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { IconPlus, IconSettings } from '@tabler/icons-react'
import { getAdjustments, getRefunds } from '../../api/contracts'
import { getDeposits } from '../../api/deposits'
import { getExpenses } from '../../api/expenses'
import { getContracts } from '../../api/ketoan'
import { getPendingPayments } from '../../api/payments'
import { Btn, Empty, Page } from '../../components/khung'
import { useCan } from '../../store/configStore'
import ChotHDModal from '../sale/modals/ChotHDModal'
import Lich from '../schedule/don/Lich'
import { useClinics } from '../schedule/don/Forms'
import CanXuLy from './duyet/CanXuLy'
import DonHang from './doanhthu/DonHang'
import SoThu from './doanhthu/SoThu'
import DoanhThu from './doanhthu/DoanhThu'
import TheoNguoi from './doanhthu/TheoNguoi'
import KhachNo from './congno/KhachNo'
import TraGop from './congno/TraGop'
import NoNCC from './congno/NoNCC'
import SoQuy from './quy/SoQuy'
import ChotKet from './quy/ChotKet'
import NganHang from './quy/NganHang'
import Chi from './quy/Chi'
import Coc from './quy/Coc'
import Hoan from './quy/Hoan'
import BangLuong from './nhansu/BangLuong'
import BangTua from './nhansu/BangTua'
import MucLuong from './nhansu/MucLuong'
import ChamCongTab from './tabs/ChamCongTab'
import SoDoanhThu from './thue/SoDoanhThu'
import HoaDon from './thue/HoaDon'
import HoSoBenhLy from './thue/HoSoBenhLy'
import { NHOM_KHO } from '../kho/KhoPage'
import { getKhoCuaToi } from '../../api/inventory'
import { homNay, mang } from './chung'
import './ketoan.css'

/* [mã, tên, quyền (có một là thấy), màn, trang Cài đặt] */
const NHOM = [
  ['duyet', 'Duyệt', [['can', 'Cần xử lý', ['contracts.approve', 'payments.verify', 'deposits.confirm'], CanXuLy, 'luong-duyet']]],
  ['dt', 'Doanh thu', [['don', 'Đơn hàng', ['contracts.read'], DonHang, 'ke-toan'], ['thu', 'Sổ thu tiền', ['reports.revenue'], SoThu, 'hinh-thuc'], ['tong', 'Doanh thu', ['reports.revenue'], DoanhThu, 'ke-toan'], ['quy', 'Theo người, cơ sở', ['reports.revenue'], TheoNguoi, 'hoa-hong']]],
  ['cn', 'Công nợ', [['khach', 'Khách nợ', ['customers.view_debt'], KhachNo, 'ke-toan'], ['tg', 'Trả góp chờ về', ['cashbook.manage', 'reports.revenue'], TraGop, 'tra-gop'], ['ncc', 'Nợ nhà cung cấp', ['inventory.manage'], NoNCC, 'loai-chi']]],
  ['q', 'Quỹ', [['so', 'Sổ quỹ tiền mặt', ['cashbook.manage'], SoQuy, 'ke-toan'], ['chot', 'Chốt két', ['cashbook.manage'], ChotKet, 'ke-toan'], ['bank', 'Tiền về ngân hàng', ['cashbook.manage'], NganHang, 'hinh-thuc'], ['chi', 'Đề xuất chi', ['cashbook.manage', 'expense.read_all', 'expense.pay'], Chi, 'loai-chi'], ['coc', 'Tiền khách trả trước', ['deposits.confirm', 'cashbook.manage'], Coc, 'huy-hoan'], ['hoan', 'Hoàn tiền', ['refunds.pay', 'contracts.approve'], Hoan, 'huy-hoan']]],
  ['ns', 'Nhân sự', [['luong', 'Bảng lương', ['salary.manage'], BangLuong, 'thue-bao-hiem'], ['tua', 'Bảng tua', ['tua.view_money'], BangTua, 'hoa-hong'], ['muc', 'Mức lương, hoa hồng', ['salary.manage'], MucLuong, 'hoa-hong'], ['cong', 'Chấm công', ['attendance.manage'], () => <div className="kh-body"><ChamCongTab /></div>, 'ca-cong'], ['ca', 'Lịch và ca', ['attendance.manage'], () => <Lich all />, 'ca-cong']]],
  NHOM_KHO,
  ['t', 'Thuế', [['sothue', 'Sổ doanh thu', ['tax.manage'], SoDoanhThu, 'thue-gtgt'], ['hd', 'Hoá đơn', ['tax.manage'], HoaDon, 'thue-gtgt'], ['hs', 'Hồ sơ bệnh lý', ['tax.manage'], HoSoBenhLy, 'thue-gtgt']]],
]
/** Địa chỉ cũ còn nằm trong thông báo đã gửi. */
const CU = { duyet: 'can', dt: 'tong', dtct: 'quy', no: 'khach', hoantien: 'hoan', doisoat: 'bank', kho: 'ton', nhap: 'phieu', thue: 'sothue', chamcong: 'cong', tao_hd: 'don' }
/** Màn đã có nút chính riêng thì Tạo hoá đơn thành nút phụ. */
const RIENG = ['chi', 'coc']

export default function KetoanPage() {
  const [du, setDu] = useState(null), [khoHong, setKhoHong] = useState(false)
  const can = useCan(), nav = useNavigate(), clinics = useClinics(), [params, setParams] = useSearchParams(), [dem, setDem] = useState(0), [tao, setTao] = useState(false), [lai, setLai] = useState(0), [mo, setMo] = useState(() => (params.get('ngay') ? { ngay: params.get('ngay') } : {})), luot = useRef(0)
  const groups = NHOM.map(([key, label, tabs]) => ({ key, label, tabs: tabs.filter(t => can(...t[2])).map(t => ({ key: t[0], label: t[1], node: t[3], cai: t[4], ...(t[0] === 'can' && { badge: dem }), ...(t[5] && { badge: du?.wait[t[5]] }) })) })).filter(g => g.tabs.length), all = groups.flatMap(g => g.tabs)
  const xin = params.get('tab'), cur = all.find(t => t.key === (CU[xin] ?? xin)) ?? all[0]
  const hd = can('contracts.approve'), tt = can('payments.verify'), kc = can('deposits.confirm')
  const taiDem = useCallback(async () => {
    const n = ++luot.current, hn = homNay(), o = (ok, f) => (ok ? f().then(mang).catch(() => []) : [])
    const [a, b, c, d, e, f] = await Promise.all([o(hd, () => getContracts({ approval_status: 'pending_kt' })), o(tt, getPendingPayments), o(kc, () => getDeposits({ verify_status: 'cho_xac_nhan' })), o(true, () => getExpenses({ from: hn, to: hn })), o(true, () => getRefunds({ to_approve: 1 })), o(true, () => getAdjustments({ to_approve: 1 }))])
    if (n === luot.current) setDem(a.length + b.filter(p => p.verify_status === 'cho_xac_nhan').length + c.length + d.filter(x => x.can_i_approve).length + e.length + f.length)
  }, [hd, tt, kc])
  useEffect(() => { taiDem() }, [taiDem])
  const coKho = can('inventory.read'), taiKho = useCallback(() => getKhoCuaToi().then(r => { setDu(r.data); setKhoHong(false) }).catch(() => setKhoHong(true)), [])
  useEffect(() => { if (coKho) taiKho() }, [coKho, taiKho])
  const ctx = useMemo(() => du && { ...du, tai: taiKho }, [du, taiKho]), laKho = NHOM_KHO[2].some(t => t[0] === cur?.key)
  const di = (k, a, b) => { setMo(k === 'chot' ? { ngay: a, coSo: b } : {}); setParams({ tab: k }) }
  if (!cur) return <Page title="Kế toán" groups={[]}><Empty title="Bạn chưa có quyền xem mục nào của Kế toán" /></Page>
  const Man = cur.node
  return <Page title="Kế toán" groups={groups} tab={cur.key} onTab={k => di(k)} actions={<>
    {can('settings.update') && cur.cai && <Btn title="Mở đúng trang trong Cài đặt" onClick={() => nav(`/cai-dat?trang=${cur.cai}`)}><IconSettings size={16} />Cài đặt</Btn>}
    {!laKho && can('contracts.create') && <Btn p={!RIENG.includes(cur.key)} onClick={() => setTao(true)}><IconPlus size={16} />Tạo hoá đơn</Btn>}</>}>
    <Man key={`${cur.key}${lai}`} clinics={clinics} onDoi={taiDem} onTab={di} {...mo} {...(laKho && { kho: { du, ctx, hong: khoHong, tai: taiKho }, onKho: (tab, them) => setParams({ tab, ...them }) })} />
    {tao && <ChotHDModal onClose={() => setTao(false)} onDone={() => { setTao(false); setLai(n => n + 1); taiDem() }} />}
  </Page>
}
